# Architecture

## Design goal

The Python automata code is the single source of truth. The browser runs and explains that code, and does not reimplement it in JavaScript. The tests and the offline tools import the same files.

```mermaid
flowchart LR
    UI[HTML and JavaScript UI] -->|JSON requests| Bridge[lex_bridge.py]
    Bridge --> Regex[regex_to_NFA.py]
    Bridge --> DFA[NFA_to_DFA.py]
    Bridge --> PDA[pda.py]
    Bridge --> Presets[presets.py]
    Bridge -->|JSON results and DOT| UI
    UI --> Viz[Viz.js and SVG pan/zoom]
    Pyodide[Pyodide runtime] -. executes .-> Bridge
    Tests[tests/] --> Bridge
    Tools[tools/validate_pgn.py, dfa_to_verilog.py] --> Regex
    Tools --> DFA
```

## Browser startup

1. `index.html` loads the interface, Pyodide, Viz.js, and SVG pan and zoom.
2. `js/lexer.js` initializes Pyodide and fetches the five Python files from `src/lib`.
3. The files are written into Pyodide's in-memory filesystem and `lex_bridge` is imported.
4. `main.js` loads the presets (PGN and C-like) from Python and mounts the tabs.
5. The saved or default token list is built, so every tab has a working DFA immediately.

## Python modules

### `regex_to_NFA.py`

Regex parsing and Thompson's construction.

- `tokenize_regex` and `_read_class` turn the regex into character-set operands and operators. `RegexError` carries a position.
- `_validate` rejects malformed shapes and `regex_to_postfix` runs shunting-yard.
- `State`, `accept_State`, and `NFA` model the automaton. Construction functions build fragments, and `simpleNFA` takes a whole character set.
- `UNIVERSE` and `OTHER` define the finite alphabet used for negated classes and for characters no regex mentions.

### `NFA_to_DFA.py`

- `NFA_to_DFA`: subset construction with closure caching, priority-based labels, and an explicit trap state.
- `minimize_DFA`: Moore's partition refinement that preserves token labels. Each merged state records how many states it absorbed (`merged`).
- `tokenize`: the maximal-munch scanner, returning `(tokens, error)`.
- `dfa_accepts`: whole-string membership, used by the PDA experiment and the Verilog generator.

### `pda.py`

- `run_pda`: the variation-nesting pushdown automaton over scanner tokens, with a trace and a depth profile.
- `bounded_paren_regex`, `bounded_paren_dfa`, `depth_experiment`: build the best DFA for each bounded depth and show where it fails.

### `presets.py`

Token specs (name, regex, description) and sample inputs for PGN and a C-like language. `validate_pgn.py` and `dfa_to_verilog.py` import the PGN spec from here, so the browser, the tests, and the tools cannot drift apart.

### `lex_bridge.py`

A JSON and DOT surface for JavaScript:

| Function | Purpose |
| --- | --- |
| `presets` | Token specs and samples for the preset picker. |
| `build` | Validate specs, build token NFAs, combined NFA, DFA, and minimized DFA. Report sizes and timings. |
| `scan_text` | Full scan with the minimized DFA. |
| `nfa_dot`, `dfa_dot` | Graphviz DOT, with character sets compressed into ranges (`a-h`, `[^}]`). `dfa_dot` takes `which='min'` or `'raw'`. |
| `step_init`, `step_advance`, `step_run_to_next_token`, `step_run_to_end` | Character-by-character stepper. |
| `step_trace_dot` | The chronological path through the minimized DFA, with the same `S0, S1, …` labels as the DFA tab. |
| `pda_check` | Scan, then run the PDA. |
| `depth_experiment`, `bounded_dfa_dot` | The bounded-depth DFA table and graph. |

Module-level state holds the current build and the active stepper.

## JavaScript modules

| File | Responsibility |
| --- | --- |
| `js/main.js` | Bootstrap, presets, build coordination, tabs, and global shortcuts |
| `js/lexer.js` | Promise-based wrapper around the bridge |
| `js/graph.js` | DOT rendering, theme adjustment, pan and zoom |
| `js/util.js` | Theme, tabs, toasts, status, presets registry, token colors, escaping |
| `js/tabs/tokens.js` | Preset picker, token editing, priority order, persistence |
| `js/tabs/scan.js` | Source editor, `.pgn` file loading, token table, highlighted source |
| `js/tabs/nfa.js` | NFA controls and rendering |
| `js/tabs/dfa.js` | Minimized and subset DFAs, statistics |
| `js/tabs/step.js` | Stepper controls, playback, source cursor, event log |
| `js/tabs/pda.js` | PDA run, depth chart, trace, bounded-depth experiment |

## State and persistence

The built automata live in Pyodide memory. The chosen preset, token specs, source text, and theme are stored in browser local storage under `pgnomaton:*` keys. Nothing is sent to a server.

## Offline tools

| Tool | Purpose |
| --- | --- |
| `tools/validate_pgn.py` | Replay the lexer's moves against python-chess on real PGN files |
| `tools/fetch_samples.py` | Download the validation corpus into `data/external/` |
| `tools/dfa_to_verilog.py` | Emit `hardware/san_fsm.v`, prove it equal to the DFA, synthesize it |
| `tools/record_demo.mjs`, `tools/frames_to_gif.py` | Regenerate `docs/assets/demo.gif` |
