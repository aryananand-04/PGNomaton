/**
 * Scan tab — source editor + tokenize + token table + highlighted source.
 */
import {
  toast, escapeHtml, currentPreset, getPresets,
  highlightSource, tokenLegend, colorFor, isDark,
} from '../util.js';

const SOURCE_STORAGE_KEY = 'pgnomaton:source';
// Highlighting builds one span per token; past this size only the table is shown.
const HIGHLIGHT_LIMIT = 4000;

function loadSource() {
  try { return localStorage.getItem(SOURCE_STORAGE_KEY); } catch (_) { return null; }
}
function saveSource(text) {
  try { localStorage.setItem(SOURCE_STORAGE_KEY, text); } catch (_) { /* too large or unavailable */ }
}

export class ScanTab {
  constructor({ container, getLexer, isBuilt }) {
    this.container = container;
    this.getLexer = getLexer;
    this.isBuilt = isBuilt;
    this.source = loadSource() ?? currentPreset().sample;
    this.lastResult = null;
    this.lastElapsed = 0;
    this.render();
    document.addEventListener('themechange', () => {
      if (this.lastResult) this._renderResult(this.lastResult, this.lastElapsed);
    });
    // Switching presets swaps in the new sample unless the user has edited the text.
    document.addEventListener('presetchange', () => {
      const samples = Object.values(getPresets()).map(p => p.sample);
      if (!this.source.trim() || samples.includes(this.source)) this._setSource(currentPreset().sample);
    });
  }

  /** The current source text (shared with the PDA tab). */
  getSource() {
    return this.source;
  }

  _setSource(text) {
    this.source = text;
    saveSource(text);
    const editor = this.container.querySelector('#source-editor');
    if (editor) editor.value = text;
  }

  setBuilt(built) {
    this.isBuilt = built;
    const btn = this.container.querySelector('#scan-btn');
    if (btn) btn.disabled = !built;
    const msg = this.container.querySelector('#scan-needs-build');
    if (msg) msg.classList.toggle('hidden', built);
  }

  render() {
    this.container.innerHTML = `
      <div class="space-y-6">
        <!-- Header -->
        <div>
          <h2 class="text-lg font-semibold">Tokenize a Program</h2>
          <p class="text-sm text-stone-500 dark:text-stone-400 mt-1">
            Scan source text left-to-right using maximal-munch. Each emitted token shows its
            lexeme, class, and source position.
          </p>
        </div>

        <div id="scan-needs-build" class="hidden p-3 rounded-md bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 text-sm text-amber-800 dark:text-amber-300">
          Build the automata first. Go to the <strong>Tokens</strong> tab and click <em>Build Automata</em>.
        </div>

        <!-- Editor + output grid -->
        <div class="grid lg:grid-cols-2 gap-4">
          <!-- Source editor -->
          <div class="flex flex-col">
            <div class="flex items-center justify-between mb-2">
              <label class="text-sm font-medium text-stone-700 dark:text-stone-300">Source</label>
              <div class="flex items-center gap-3">
                <label class="text-xs text-stone-500 hover:text-stone-900 dark:hover:text-stone-100 transition cursor-pointer">
                  Open .pgn file
                  <input id="source-file" type="file" accept=".pgn,.txt,text/plain" class="sr-only">
                </label>
                <button id="reset-source-btn" class="text-xs text-stone-500 hover:text-stone-900 dark:hover:text-stone-100 transition">
                  Reset to example
                </button>
              </div>
            </div>
            <textarea id="source-editor"
              class="source-area w-full flex-1 min-h-[280px] p-3 rounded-md border border-stone-200 dark:border-stone-800 bg-stone-50/50 dark:bg-stone-900/50 focus:outline-none focus:border-accent-600 focus:bg-white dark:focus:bg-stone-950 subtle-scroll resize-y"
              spellcheck="false" autocomplete="off" autocorrect="off"
            ></textarea>
            <div class="mt-3 flex items-center gap-2">
              <button id="scan-btn" class="btn btn-primary">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg>
                Tokenize
              </button>
              <span id="scan-stats" class="text-xs text-stone-500 dark:text-stone-400"></span>
            </div>
          </div>

          <!-- Output -->
          <div class="flex flex-col">
            <label class="text-sm font-medium text-stone-700 dark:text-stone-300 mb-2">Tokens</label>
            <div id="scan-output" class="flex-1 min-h-[280px] border border-stone-200 dark:border-stone-800 rounded-md overflow-hidden">
              <div class="h-full flex items-center justify-center text-sm text-stone-400 dark:text-stone-500 px-6 text-center">
                Click <span class="font-mono text-xs px-1.5 py-0.5 mx-1 bg-stone-100 dark:bg-stone-900 rounded">Tokenize</span> to scan the source.
              </div>
            </div>
          </div>
        </div>

        <!-- Highlighted source view -->
        <div>
          <h3 class="text-sm font-medium text-stone-700 dark:text-stone-300 mb-2">Highlighted source</h3>
          <div id="highlight-view" class="text-sm text-stone-400 dark:text-stone-500 italic">
            (Run a scan to see token highlights here.)
          </div>
        </div>
      </div>
    `;

    this.container.querySelector('#source-editor').value = this.source;
    this.container.querySelector('#source-editor').addEventListener('input', e => {
      this.source = e.target.value;
      saveSource(this.source);
    });

    this.container.querySelector('#reset-source-btn').addEventListener('click', () => {
      this._setSource(currentPreset().sample);
    });

    this.container.querySelector('#source-file').addEventListener('change', async e => {
      const file = e.target.files?.[0];
      if (!file) return;
      this._setSource((await file.text()).replace(/^\uFEFF/, ''));
      e.target.value = '';
      toast(`Loaded ${file.name} (${(file.size / 1024).toFixed(1)} KB)`);
      this.runScan();
    });

    this.container.querySelector('#scan-btn').addEventListener('click', () => this.runScan());
    this.setBuilt(this.isBuilt);
  }

  async runScan() {
    if (!this.isBuilt) return;
    const lexer = this.getLexer();
    if (!lexer) return;

    const btn = this.container.querySelector('#scan-btn');
    btn.disabled = true;
    btn.textContent = 'Scanning…';
    const t0 = performance.now();

    try {
      const result = await lexer.scan(this.source);
      const elapsed = performance.now() - t0;
      this.lastResult = result;
      this.lastElapsed = elapsed;
      this._renderResult(result, elapsed);
    } catch (err) {
      toast('Scan failed: ' + err.message, 'error');
      console.error(err);
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg> Tokenize`;
    }
  }

  _renderResult(result, elapsed) {
    const outputEl = this.container.querySelector('#scan-output');
    const statsEl = this.container.querySelector('#scan-stats');
    const highlightEl = this.container.querySelector('#highlight-view');

    if (result.error) {
      statsEl.innerHTML = `<span class="text-red-600 dark:text-red-400">Error</span>`;
      outputEl.innerHTML = `
        <div class="h-full p-6 flex flex-col items-center justify-center text-center">
          <svg class="text-red-500 mb-3" width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
          <p class="text-sm font-medium text-red-700 dark:text-red-400 mb-1">${escapeHtml(result.error)}</p>
          ${result.tokens.length > 0 ? `<p class="text-xs text-stone-500 mt-2">${result.tokens.length} token(s) emitted before the error.</p>` : ''}
        </div>
      `;
    } else {
      statsEl.innerHTML = `
        <span class="text-emerald-600 dark:text-emerald-400">✓</span>
        <span>${result.tokens.length} tokens · ${elapsed.toFixed(0)} ms</span>
      `;
    }

    // Token table (even on error, show what was emitted). Very long inputs only
    // render the first rows so the page stays responsive.
    const TABLE_LIMIT = 2000;
    const shownTokens = result.tokens.slice(0, TABLE_LIMIT);
    if (result.tokens.length > 0) {
      const tableHtml = `
        <div class="overflow-auto subtle-scroll max-h-[450px]">
          <table class="w-full text-sm">
            <thead class="bg-stone-50 dark:bg-stone-900/50 text-stone-500 dark:text-stone-400 text-xs sticky top-0 backdrop-blur-sm">
              <tr>
                <th class="px-3 py-2 text-left font-medium">Lexeme</th>
                <th class="px-3 py-2 text-left font-medium">Token</th>
                <th class="px-3 py-2 text-right font-medium">Line</th>
                <th class="px-3 py-2 text-right font-medium pr-4">Col</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-stone-100 dark:divide-stone-900">
              ${shownTokens.map(tk => {
                const c = colorFor(tk.token);
                const dark = isDark();
                const bg = dark ? c.dark : c.bg;
                const fg = dark ? c.darkText : c.text;
                return `
                  <tr class="hover:bg-stone-50 dark:hover:bg-stone-900/30">
                    <td class="px-3 py-1.5 font-mono text-[13px]">${escapeHtml(tk.lexeme)}</td>
                    <td class="px-3 py-1.5">
                      <span class="inline-block px-1.5 py-0.5 rounded text-[11px] font-mono" style="background:${bg};color:${fg};">${escapeHtml(tk.token)}</span>
                    </td>
                    <td class="px-3 py-1.5 text-right font-mono text-xs text-stone-500">${tk.line}</td>
                    <td class="px-3 py-1.5 text-right font-mono text-xs text-stone-500 pr-4">${tk.col}</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
          ${result.tokens.length > TABLE_LIMIT ? `<p class="px-3 py-2 text-xs text-stone-500">Showing the first ${TABLE_LIMIT.toLocaleString()} of ${result.tokens.length.toLocaleString()} tokens.</p>` : ''}
        </div>
      `;
      if (!result.error) {
        outputEl.innerHTML = tableHtml;
      } else {
        // append the table below the error
        outputEl.innerHTML += tableHtml;
      }
    }

    // Highlighted source
    if (result.tokens.length > HIGHLIGHT_LIMIT) {
      highlightEl.innerHTML = `<p class="text-sm text-stone-500">${result.tokens.length.toLocaleString()} tokens: too many to highlight inline. The table above lists them.</p>`;
    } else if (result.tokens.length > 0) {
      const html = highlightSource(this.source, result.tokens);
      const legend = tokenLegend(result.tokens);
      highlightEl.innerHTML = `
        <div class="p-4 rounded-md border border-stone-200 dark:border-stone-800 bg-stone-50/50 dark:bg-stone-900/30 source-area leading-relaxed">${html}</div>
        ${legend ? `<div class="mt-3 flex flex-wrap">${legend}</div>` : ''}
      `;
    }
  }
}
