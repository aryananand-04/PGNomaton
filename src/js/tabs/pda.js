/**
 * PDA tab — nested variations break a DFA; a stack fixes it.
 *
 * Part 1 runs the pushdown automaton (src/lib/pda.py) over the token stream the DFA
 * scanner produces. Part 2 builds, with the same regex -> NFA -> DFA pipeline, the
 * best DFA for "nested at most d deep" and shows it always fails at depth d + 1.
 */
import { toast, escapeHtml, colorFor, isDark } from '../util.js';
import { renderDot } from '../graph.js';

const EXAMPLES = {
  nested: `[Event "Nested variations"]

1. e4 e5 2. Nf3 (2. f4 exf4 (2... d5 3. exd5 (3. Nf3 dxe4) 3... e4) 3. Nf3) 2... Nc6
3. Bb5 (3. Bc4 Bc5 (3... Nf6 4. Ng5 (4. d4 exd4 (4... Nxe4)) 4... d5)) 3... a6 *`,
  unclosed: `1. e4 e5 2. Nf3 (2. f4 exf4 (2... d5 3. exd5) 3. Nf3 Nc6 *`,
  extra: `1. e4 e5 2. Nf3 (2. f4 exf4) 2... Nc6) 3. Bb5 *`,
};

export class PdaTab {
  constructor({ container, getLexer, isBuilt, getScanSource }) {
    this.container = container;
    this.getLexer = getLexer;
    this.isBuilt = isBuilt;
    this.getScanSource = getScanSource;
    this.source = EXAMPLES.nested;
    this.boundedDepth = 3;
    this.experiment = null;
    this.graphRendered = false;
    this.render();
  }

  setBuilt(built) {
    this.isBuilt = built;
    const btn = this.container.querySelector('#pda-run');
    if (btn) btn.disabled = !built;
  }

  onShow() {
    if (!this.experiment) this._runExperiment();
    if (!this.graphRendered) this._renderBoundedGraph();
  }

  render() {
    const code = s => `<code class="font-mono text-xs px-1 py-0.5 bg-stone-100 dark:bg-stone-900 rounded">${s}</code>`;
    this.container.innerHTML = `
      <div class="space-y-8">
        <div>
          <h2 class="text-lg font-semibold">Nested Variations Need a Stack</h2>
          <p class="text-sm text-stone-500 dark:text-stone-400 mt-1 max-w-3xl">
            PGN lets a variation contain variations: ${code('1. e4 (1. d4 (1. c4) d5) e5')}.
            The DFA scanner only cuts the text into tokens. Checking that every ${code('(')} has a
            matching ${code(')')} at any depth needs memory that grows with the depth, which no
            finite automaton has. A pushdown automaton adds a stack and handles it.
          </p>
        </div>

        <!-- Part 1: run the PDA -->
        <section class="space-y-4">
          <h3 class="text-sm font-semibold uppercase tracking-wide text-stone-500 dark:text-stone-400">1 · Run the pushdown automaton</h3>
          <div class="grid lg:grid-cols-2 gap-4">
            <div class="flex flex-col">
              <div class="flex flex-wrap items-center gap-2 mb-2 text-xs">
                <span class="text-stone-500">Examples:</span>
                <button data-example="nested" class="btn btn-secondary !py-1 !px-2 text-xs">Nested (depth 4)</button>
                <button data-example="unclosed" class="btn btn-secondary !py-1 !px-2 text-xs">Unclosed</button>
                <button data-example="extra" class="btn btn-secondary !py-1 !px-2 text-xs">Extra ")"</button>
                <button id="pda-use-scan" class="btn btn-secondary !py-1 !px-2 text-xs">Use Scan tab text</button>
              </div>
              <textarea id="pda-source" class="source-area w-full min-h-[200px] p-3 rounded-md border border-stone-200 dark:border-stone-800 bg-stone-50/50 dark:bg-stone-900/50 focus:outline-none focus:border-accent-600 subtle-scroll resize-y" spellcheck="false"></textarea>
              <div class="mt-3 flex items-center gap-3">
                <button id="pda-run" class="btn btn-primary" ${this.isBuilt ? '' : 'disabled'}>Run PDA</button>
                <span class="text-xs text-stone-500 dark:text-stone-400">Uses the current token spec's ${code('VAR_OPEN')} and ${code('VAR_CLOSE')} tokens.</span>
              </div>
            </div>
            <div id="pda-result" class="min-h-[200px] border border-stone-200 dark:border-stone-800 rounded-md p-4 text-sm text-stone-400 dark:text-stone-500 flex items-center justify-center text-center">
              Run the PDA to see the stack at work.
            </div>
          </div>
          <div id="pda-chart"></div>
          <div id="pda-trace"></div>
          <details class="border border-stone-200 dark:border-stone-800 rounded-md text-sm">
            <summary class="px-3 py-2 cursor-pointer select-none font-medium text-stone-700 dark:text-stone-300 hover:bg-stone-50 dark:hover:bg-stone-900 rounded-md">Formal definition</summary>
            <div id="pda-definition" class="px-3 pb-3 pt-1 font-mono text-xs text-stone-600 dark:text-stone-400 whitespace-pre-wrap">Run the PDA once to load it.</div>
          </details>
        </section>

        <!-- Part 2: why a DFA cannot -->
        <section class="space-y-4">
          <h3 class="text-sm font-semibold uppercase tracking-wide text-stone-500 dark:text-stone-400">2 · Why no DFA can do it</h3>
          <p class="text-sm text-stone-600 dark:text-stone-400 max-w-3xl">
            Each row builds the regex for "balanced, at most <em>d</em> deep" over ${code('x ( )')} and runs it
            through this project's own pipeline: Thompson, subset construction, minimization. The minimal DFA
            needs one state per depth it can count, plus the trap state, and it rejects a string nested
            <em>d</em>&nbsp;+&nbsp;1 deep. Covering every depth would take infinitely many states. In
            Myhill–Nerode terms, the prefixes ${code('(')}, ${code('((')}, ${code('(((')}, … are pairwise
            distinguishable. The PDA accepts all of them with one stack.
          </p>
          <div id="pda-experiment" class="overflow-x-auto subtle-scroll border border-stone-200 dark:border-stone-800 rounded-md text-sm text-stone-400 p-4">Building bounded-depth DFAs…</div>
          <div>
            <div class="flex items-center gap-3 mb-2">
              <label for="pda-depth" class="text-sm font-medium">Minimal DFA for depth ≤</label>
              <select id="pda-depth" class="px-2 py-1 rounded border border-stone-200 dark:border-stone-800 bg-white dark:bg-stone-950 text-sm">
                ${[1, 2, 3, 4, 5].map(d => `<option value="${d}"${d === this.boundedDepth ? ' selected' : ''}>${d}</option>`).join('')}
              </select>
              <span class="text-xs text-stone-500">Each "(" moves one state right, each ")" one state left. One more "(" than it can count goes to the trap.</span>
            </div>
            <div id="pda-bounded-graph" class="relative w-full bg-stone-50/50 dark:bg-stone-900/30 border border-stone-200 dark:border-stone-800 rounded-md overflow-hidden" style="height:260px;"></div>
          </div>
        </section>
      </div>`;

    const q = sel => this.container.querySelector(sel);
    q('#pda-source').value = this.source;
    q('#pda-source').addEventListener('input', e => { this.source = e.target.value; });
    this.container.querySelectorAll('[data-example]').forEach(btn => {
      btn.addEventListener('click', () => {
        this.source = EXAMPLES[btn.dataset.example];
        q('#pda-source').value = this.source;
        this.run();
      });
    });
    q('#pda-use-scan').addEventListener('click', () => {
      this.source = this.getScanSource() || '';
      q('#pda-source').value = this.source;
      this.run();
    });
    q('#pda-run').addEventListener('click', () => this.run());
    q('#pda-depth').addEventListener('change', e => {
      this.boundedDepth = Number(e.target.value);
      this._renderBoundedGraph();
    });
  }

  async run() {
    if (!this.isBuilt) return toast('Build the automata first', 'error');
    const res = await this.getLexer().pdaCheck(this.source);
    if (!res.ok) return toast(res.error, 'error');
    this._renderResult(res);
  }

  _renderResult(res) {
    const q = sel => this.container.querySelector(sel);
    const good = res.accepted && !res.lex_error;
    const stat = (label, value) => `
      <div><div class="text-[11px] uppercase tracking-wide text-stone-500">${label}</div>
      <div class="text-xl font-semibold font-mono">${value}</div></div>`;
    q('#pda-result').className = 'min-h-[200px] border border-stone-200 dark:border-stone-800 rounded-md p-4 text-sm space-y-4';
    q('#pda-result').innerHTML = `
      <div class="flex items-center gap-2 text-base font-semibold ${res.accepted ? 'text-emerald-700 dark:text-emerald-400' : 'text-red-700 dark:text-red-400'}">
        ${res.accepted ? '✓ Accepted: every variation is closed' : '✗ Rejected'}
      </div>
      ${res.error ? `<p class="text-red-700 dark:text-red-400">${escapeHtml(res.error)}</p>` : ''}
      ${res.lex_error ? `<p class="text-amber-700 dark:text-amber-400">The scanner stopped early: ${escapeHtml(res.lex_error)}. The PDA checked the tokens before that point.</p>` : ''}
      <div class="grid grid-cols-3 gap-3">
        ${stat('Variations', res.variations)}
        ${stat('Max depth', res.max_depth)}
        ${stat('Tokens read', res.tokens_read.toLocaleString())}
      </div>
      ${good ? `<p class="text-xs text-stone-500">A DFA built for depth ≤ ${Math.max(res.max_depth - 1, 0)} would reject this text. The PDA has no limit.</p>` : ''}`;

    q('#pda-chart').innerHTML = this._depthChart(res.depth_profile, res.max_depth);
    q('#pda-trace').innerHTML = this._traceTable(res.trace);
    q('#pda-definition').textContent = [
      `States: ${res.definition.states.join(', ')}`,
      `Stack alphabet: ${res.definition.stack_alphabet.join(', ')} (Z0 marks the bottom)`,
      '', ...res.definition.transitions,
    ].join('\n');
  }

  _depthChart(profile, maxDepth) {
    if (!profile.length) return '';
    const w = Math.max(profile.length, 2);
    const h = Math.max(maxDepth, 1);
    let d = `M0 ${h}`;
    profile.forEach((v, i) => { d += ` L${i} ${h - v} L${i + 1} ${h - v}`; });
    d += ` L${w} ${h} Z`;
    return `
      <div>
        <div class="flex items-center justify-between mb-1">
          <span class="text-sm font-medium">Stack depth while reading tokens</span>
          <span class="text-xs text-stone-500">height = open variations (V frames on the stack)</span>
        </div>
        <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="Stack depth over the token stream, peaking at ${maxDepth}"
          class="w-full h-24 border border-stone-200 dark:border-stone-800 rounded-md bg-stone-50/50 dark:bg-stone-900/30 text-accent-600 dark:text-accent-400">
          <path d="${d}" fill="currentColor" fill-opacity="0.25" stroke="currentColor" stroke-width="1" vector-effect="non-scaling-stroke"/>
        </svg>
      </div>`;
  }

  _traceTable(trace) {
    if (!trace.length) return '';
    const rows = trace.map(t => {
      const c = colorFor(t.token);
      const bg = isDark() ? c.dark : c.bg;
      const fg = isDark() ? c.darkText : c.text;
      const tone = t.action.startsWith('push') ? 'text-emerald-700 dark:text-emerald-400'
        : t.action.startsWith('pop') ? 'text-sky-700 dark:text-sky-400'
        : t.action.startsWith('reject') ? 'text-red-700 dark:text-red-400' : 'text-stone-400';
      return `<tr>
        <td class="px-3 py-1 text-right font-mono text-xs text-stone-500">${t.index + 1}</td>
        <td class="px-3 py-1 font-mono text-xs">${escapeHtml(t.lexeme.length > 30 ? t.lexeme.slice(0, 30) + '…' : t.lexeme)}</td>
        <td class="px-3 py-1"><span class="px-1.5 py-0.5 rounded font-mono text-[11px]" style="background:${bg};color:${fg};">${escapeHtml(t.token)}</span></td>
        <td class="px-3 py-1 font-mono text-xs ${tone}">${escapeHtml(t.action)}</td>
        <td class="px-3 py-1 font-mono text-xs">${escapeHtml(t.stack)}</td>
      </tr>`;
    }).join('');
    return `
      <div>
        <div class="text-sm font-medium mb-1">Trace <span class="text-xs font-normal text-stone-500">(every push and pop, plus the first tokens)</span></div>
        <div class="max-h-72 overflow-auto subtle-scroll border border-stone-200 dark:border-stone-800 rounded-md">
          <table class="w-full text-left">
            <thead class="bg-stone-50 dark:bg-stone-900 text-stone-500 text-xs sticky top-0">
              <tr><th class="px-3 py-1.5 text-right font-medium">#</th><th class="px-3 py-1.5 font-medium">Lexeme</th><th class="px-3 py-1.5 font-medium">Token</th><th class="px-3 py-1.5 font-medium">Action</th><th class="px-3 py-1.5 font-medium">Stack (top right)</th></tr>
            </thead>
            <tbody class="divide-y divide-stone-100 dark:divide-stone-800">${rows}</tbody>
          </table>
        </div>
      </div>`;
  }

  async _runExperiment() {
    const el = this.container.querySelector('#pda-experiment');
    try {
      this.experiment = await this.getLexer().depthExperiment(6);
    } catch (err) {
      el.textContent = 'Experiment failed: ' + err.message;
      return;
    }
    const yes = '<span class="text-emerald-700 dark:text-emerald-400">accepts</span>';
    const no = '<span class="text-red-700 dark:text-red-400 font-medium">rejects</span>';
    el.className = 'overflow-x-auto subtle-scroll border border-stone-200 dark:border-stone-800 rounded-md';
    el.innerHTML = `
      <table class="w-full text-sm">
        <thead class="bg-stone-50 dark:bg-stone-900/50 text-stone-500 text-xs">
          <tr>
            <th class="px-3 py-2 text-right font-medium">Depth d</th>
            <th class="px-3 py-2 text-left font-medium">Regex</th>
            <th class="px-3 py-2 text-right font-medium">Subset DFA</th>
            <th class="px-3 py-2 text-right font-medium">Minimal DFA</th>
            <th class="px-3 py-2 text-left font-medium">DFA on depth d</th>
            <th class="px-3 py-2 text-left font-medium">DFA on depth d+1</th>
            <th class="px-3 py-2 text-left font-medium">PDA on depth d+1</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-stone-100 dark:divide-stone-900">
          ${this.experiment.map(r => `<tr>
            <td class="px-3 py-1.5 text-right font-mono">${r.depth}</td>
            <td class="px-3 py-1.5 font-mono text-xs max-w-[22rem] truncate" title="${escapeHtml(r.regex)}">${escapeHtml(r.regex)}</td>
            <td class="px-3 py-1.5 text-right font-mono">${r.dfa_states}</td>
            <td class="px-3 py-1.5 text-right font-mono font-semibold">${r.min_states}</td>
            <td class="px-3 py-1.5">${r.accepts_depth_d ? yes : no}</td>
            <td class="px-3 py-1.5">${r.accepts_depth_d_plus_1 ? yes : no}</td>
            <td class="px-3 py-1.5">${r.pda_accepts_depth_d_plus_1 ? yes : no}</td>
          </tr>`).join('')}
        </tbody>
      </table>`;
  }

  async _renderBoundedGraph() {
    const el = this.container.querySelector('#pda-bounded-graph');
    if (!el || el.offsetParent === null) return;
    try {
      const dot = await this.getLexer().boundedDfaDot(this.boundedDepth);
      await renderDot(el, dot, { panZoom: true });
      this.graphRendered = true;
    } catch (err) {
      toast('Graph failed: ' + err.message, 'error');
    }
  }
}
