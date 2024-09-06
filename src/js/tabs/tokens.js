/**
 * Tokens tab — editable list of (name, regex) pairs.
 *
 * Order matters: tokens earlier in the list win when multiple regexes match
 * the same longest prefix.
 */
import {
  toast, escapeHtml, getPresets, currentPresetId, setCurrentPresetId, presetTokens,
} from '../util.js';

const STORAGE_KEY = 'pgnomaton:token-specs';
const code = s => `<code class="font-mono text-xs px-1 py-0.5 bg-stone-100 dark:bg-stone-900 rounded">${s}</code>`;

export class TokensTab {
  constructor({ container, onBuild }) {
    this.container = container;
    this.onBuild = onBuild;
    this.tokens = this._loadTokens();
    this.render();
  }

  getTokens() {
    return this.tokens.map(t => ({ ...t }));
  }

  setTokens(arr) {
    this.tokens = arr.map(t => ({ ...t }));
    this._persist();
    this.renderRows();
  }

  _loadTokens() {
    try {
      const stored = JSON.parse(localStorage.getItem(STORAGE_KEY));
      if (Array.isArray(stored) && stored.length && stored.every(t =>
        typeof t?.name === 'string' && typeof t?.regex === 'string'
      )) return stored;
    } catch (_) { /* Ignore corrupt local state and use the preset. */ }
    return presetTokens();
  }

  _persist() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(this.tokens)); } catch (_) { /* storage unavailable */ }
  }

  _descriptions() {
    const map = {};
    for (const t of getPresets()[currentPresetId()]?.tokens || []) map[t.name] = t.description;
    return map;
  }

  render() {
    this.container.innerHTML = `
      <div class="space-y-6">
        <!-- Header -->
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 class="text-lg font-semibold">Token Specifications</h2>
            <p class="text-sm text-stone-500 dark:text-stone-400 mt-1 max-w-2xl">
              Each row defines a token class as a (name, regex) pair.
              <strong class="font-medium text-stone-700 dark:text-stone-300">Order matters:</strong>
              tokens listed earlier win when multiple regexes match the same longest prefix.
            </p>
          </div>
          <div class="flex flex-wrap items-center gap-2 shrink-0">
            <label class="text-xs text-stone-500 dark:text-stone-400" for="preset-select">Preset</label>
            <select id="preset-select" class="h-9 px-2 rounded-md border border-stone-200 dark:border-stone-800 bg-white dark:bg-stone-950 text-sm">
              ${Object.entries(getPresets()).map(([id, p]) =>
                `<option value="${escapeHtml(id)}"${id === currentPresetId() ? ' selected' : ''}>${escapeHtml(p.label)}</option>`).join('')}
            </select>
            <button id="reset-tokens-btn" class="btn btn-secondary">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>
              Reset
            </button>
            <button id="build-btn" class="btn btn-primary">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>
              Build Automata
            </button>
          </div>
        </div>

        <!-- Feature reference -->
        <details class="border border-stone-200 dark:border-stone-800 rounded-md text-sm">
          <summary class="px-3 py-2 cursor-pointer select-none font-medium text-stone-700 dark:text-stone-300 hover:bg-stone-50 dark:hover:bg-stone-900 rounded-md">
            Supported regex features
          </summary>
          <div class="px-3 pb-3 pt-1 text-stone-600 dark:text-stone-400 space-y-1">
            <p>${code('|')} union, ${code('*')} Kleene star, ${code('+')} one or more, ${code('?')} optional, ${code('( )')} grouping. Writing ${code('ab')} means "a then b".</p>
            <p>Character classes: ranges and lists like ${code('[a-h]')} ${code('[1-8]')} ${code('[KQRBN]')}, negation like ${code('[^}]')}, and ${code('.')} for any character except a newline.</p>
            <p>Escapes: ${code('\\+ \\* \\( \\[ \\. \\$')} for literal symbols, ${code('\\n \\t')} for newline and tab, ${code('\\d \\w \\s')} for digit, word and space characters.</p>
            <p>Characters no regex mentions (accents, emoji in comments) all act as one symbol, <em>other</em>, which negated classes and ${code('.')} include.</p>
          </div>
        </details>

        <!-- Table -->
        <div class="border border-stone-200 dark:border-stone-800 rounded-md overflow-x-auto subtle-scroll">
          <div class="min-w-[720px]">
            <div class="grid grid-cols-[52px_3fr_5fr_88px] gap-0 bg-stone-50 dark:bg-stone-900/50 border-b border-stone-200 dark:border-stone-800 text-xs font-medium text-stone-500 dark:text-stone-400 px-1">
              <div class="px-2 py-2">#</div>
              <div class="px-2 py-2">Token name</div>
              <div class="px-2 py-2">Regular expression</div>
              <div class="px-2 py-2 text-right">Actions</div>
            </div>
            <div id="token-rows" class="divide-y divide-stone-100 dark:divide-stone-900"></div>
          </div>
        </div>

        <!-- Add row -->
        <button id="add-token-btn" class="btn btn-secondary">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          Add token
        </button>
      </div>
    `;

    this.container.querySelector('#preset-select').addEventListener('change', e => {
      const id = e.target.value;
      setCurrentPresetId(id);
      this.tokens = presetTokens(id);
      this._persist();
      this.renderRows();
      this.onBuild(this.getTokens(), { silent: true });
      toast(`Switched to the ${getPresets()[id].label} preset`);
    });

    this.container.querySelector('#reset-tokens-btn').addEventListener('click', () => {
      if (confirm(`Reset all tokens to the ${getPresets()[currentPresetId()].label} preset?`)) {
        this.tokens = presetTokens();
        this._persist();
        this.renderRows();
        toast('Reset to the preset token set');
      }
    });

    this.container.querySelector('#add-token-btn').addEventListener('click', () => {
      this.tokens.push({ name: '', regex: '' });
      this._persist();
      this.renderRows();
      // Focus the new name input
      const lastNameInput = this.container.querySelector(`[data-row="${this.tokens.length - 1}"] [data-field="name"]`);
      if (lastNameInput) lastNameInput.focus();
    });

    this.container.querySelector('#build-btn').addEventListener('click', () => {
      this._persist();
      this.onBuild(this.getTokens());
    });

    this.renderRows();
  }

  renderRows() {
    const rowsEl = this.container.querySelector('#token-rows');
    const descriptions = this._descriptions();
    rowsEl.innerHTML = this.tokens.map((tk, i) => this._rowHtml(i, tk, descriptions[tk.name])).join('');

    // Wire up handlers
    rowsEl.querySelectorAll('input[data-field]').forEach(input => {
      input.addEventListener('input', e => {
        const row = parseInt(e.target.closest('[data-row]').dataset.row, 10);
        const field = e.target.dataset.field;
        this.tokens[row][field] = e.target.value;
        this._persist();
      });
    });
    rowsEl.querySelectorAll('[data-action]').forEach(btn => {
      btn.addEventListener('click', e => {
        const row = parseInt(e.target.closest('[data-row]').dataset.row, 10);
        const action = e.target.closest('[data-action]').dataset.action;
        this._handleAction(row, action);
      });
    });

    rowsEl.querySelectorAll('[data-drag-handle]').forEach(handle => {
      handle.addEventListener('dragstart', event => {
        const row = event.target.closest('[data-row]');
        this.draggedRow = Number(row.dataset.row);
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('text/plain', String(this.draggedRow));
        row.classList.add('token-row-dragging');
      });
      handle.addEventListener('dragend', () => {
        this.draggedRow = null;
        rowsEl.querySelectorAll('[data-row]').forEach(row => {
          row.classList.remove('token-row-dragging', 'token-row-drop-target');
        });
      });
    });

    rowsEl.querySelectorAll('[data-row]').forEach(row => {
      row.addEventListener('dragover', event => {
        if (this.draggedRow == null) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = 'move';
        rowsEl.querySelectorAll('[data-row]').forEach(el => el.classList.remove('token-row-drop-target'));
        row.classList.add('token-row-drop-target');
      });
      row.addEventListener('drop', event => {
        event.preventDefault();
        const targetRow = Number(row.dataset.row);
        if (this.draggedRow == null || targetRow === this.draggedRow) return;
        const [moved] = this.tokens.splice(this.draggedRow, 1);
        this.tokens.splice(targetRow, 0, moved);
        this.draggedRow = null;
        this._persist();
        this.renderRows();
      });
    });
  }

  _rowHtml(i, tk, description = '') {
    return `
      <div data-row="${i}" class="grid grid-cols-[52px_3fr_5fr_88px] items-center gap-0 hover:bg-stone-50/50 dark:hover:bg-stone-900/30 transition-colors">
        <div class="px-1 py-1.5 text-xs text-stone-400 dark:text-stone-500 font-mono flex items-center justify-center gap-1">
          <button data-drag-handle draggable="true" type="button" title="Drag to reorder" aria-label="Drag ${escapeHtml(tk.name || ('token ' + (i + 1)))} to reorder" class="token-drag-handle">⠿</button>
          <span>${i + 1}</span>
        </div>
        <div class="px-1 py-0.5">
          <input data-field="name" class="token-input" type="text" value="${escapeHtml(tk.name)}" title="${escapeHtml(description || '')}" placeholder="TOKEN_NAME" autocomplete="off" spellcheck="false">
        </div>
        <div class="px-1 py-0.5">
          <input data-field="regex" class="token-input" type="text" value="${escapeHtml(tk.regex)}" placeholder="regex" autocomplete="off" spellcheck="false">
        </div>
        <div class="px-2 py-0.5 flex items-center justify-end gap-0.5">
          <button data-action="up" title="Move up" class="w-7 h-7 flex items-center justify-center rounded text-stone-400 hover:text-stone-700 dark:hover:text-stone-200 hover:bg-stone-100 dark:hover:bg-stone-800 transition" ${i === 0 ? 'disabled' : ''}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="18 15 12 9 6 15"/></svg>
          </button>
          <button data-action="down" title="Move down" class="w-7 h-7 flex items-center justify-center rounded text-stone-400 hover:text-stone-700 dark:hover:text-stone-200 hover:bg-stone-100 dark:hover:bg-stone-800 transition" ${i === this.tokens.length - 1 ? 'disabled' : ''}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
          </button>
          <button data-action="delete" title="Delete row" class="w-7 h-7 flex items-center justify-center rounded text-stone-400 hover:text-red-600 dark:hover:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30 transition">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
          </button>
        </div>
      </div>
    `;
  }

  _handleAction(row, action) {
    if (action === 'up' && row > 0) {
      [this.tokens[row - 1], this.tokens[row]] = [this.tokens[row], this.tokens[row - 1]];
    } else if (action === 'down' && row < this.tokens.length - 1) {
      [this.tokens[row + 1], this.tokens[row]] = [this.tokens[row], this.tokens[row + 1]];
    } else if (action === 'delete') {
      this.tokens.splice(row, 1);
    }
    this._persist();
    this.renderRows();
  }
}
