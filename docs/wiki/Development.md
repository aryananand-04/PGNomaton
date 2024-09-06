# Development and Testing

## Requirements

- Python 3.10 or later. The core and its tests use only the standard library.
- A current browser with WebAssembly support.
- Network access on first browser load (CDN-hosted Pyodide, Viz.js, Tailwind).
- For the tools: `pip install -r requirements-dev.txt` (python-chess, Yosys compiled to WebAssembly, Pillow).
- Manim only when regenerating the theory animations.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

## Run the application

```bash
python3 -m http.server 8000 --directory src
```

## Run the tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

48 tests in three files:

| File | Covers |
| --- | --- |
| `tests/test_lexer.py` | Core suite: precedence, unary operators, priority, maximal munch, positions, errors, DOT output, stepper versus full scan |
| `tests/test_regex_dfa.py` | Character classes, escapes, `.`, the *other* symbol, every regex error, duplicate names, 1,000 random regexes against `re.fullmatch` on both DFAs, Thompson regressions, minimization (identical scans, idempotence, the textbook example), no truncation on 60,000 tokens |
| `tests/test_pgn.py` | Every PGN token class, tags with escapes and Unicode, multi-line comments, the PDA (accept, unclosed, extra, depth 500), the bounded-depth law `d + 2`, the python-chess validator plus a broken-lexer negative control, the Verilog generator |

The python-chess tests skip when it is not installed. CI (`.github/workflows/tests.yml`) runs the suite twice, without and with the dev requirements, then reruns the Verilog proof and fails if the committed `hardware/` files are stale.

## Validate against real PGN

```bash
.venv/bin/python tools/fetch_samples.py      # ~2 MB into data/external/ (git-ignored)
.venv/bin/python tools/validate_pgn.py data/samples/*.pgn data/external/*.pgn --markdown data/validation-report.md
```

The exit code is non-zero if any game differs. See [The PGN Lexer](PGN-Lexer.md#validation-against-python-chess) for what is compared.

## Regenerate the Verilog

```bash
.venv/bin/python tools/dfa_to_verilog.py --check
```

This writes `hardware/san_fsm.v` and `hardware/san_fsm_tb.v`, proves the next-state logic equal to the DFA, and synthesizes for iCE40. Commit the regenerated files whenever the move tokens change.

## Change the Python core

1. Add or update a test.
2. Change `src/lib`.
3. Run the tests and the validator.
4. Serve `src` and smoke-test every tab, both presets, and light and dark themes.

Keep `lex_bridge.py` limited to serialization, visualization data, and stepper state. Automata behavior belongs in `regex_to_NFA.py`, `NFA_to_DFA.py`, or `pda.py`. Token specs belong in `presets.py`.

## Regenerate the demo GIF

```bash
python3 -m http.server 8765 --directory src &
npm i playwright@1.49.1
CHROME=/path/to/chrome node tools/record_demo.mjs
.venv/bin/python tools/frames_to_gif.py
```

## Regenerate the Manim animations

The source is `docs/animations/lexical_analyzer.py`:

```bash
python3 -m venv .manim-venv
.manim-venv/bin/pip install -r docs/animations/requirements.txt
.manim-venv/bin/python docs/animations/render.py
```

## GitHub Pages

`.github/workflows/pages.yml` uploads `src` as a static site when started manually from the Actions tab, after **Settings → Pages → Source** is set to *GitHub Actions*. There is no build step.

## Browser acceptance checklist

- Loading ends with `DFA: 71 → 59 states` for the PGN preset.
- The PGN sample tokenizes to 99 tokens, and the C-like sample to 76.
- Switching presets rebuilds and swaps the sample unless it was edited.
- A malformed regex shows the token name and position.
- NFA and DFA graphs render in light and dark themes, and the DFA toggle switches 59 and 71.
- Step playback can start, pause, change speed, finish, and reset.
- The PDA accepts *Nested* at depth 4 and rejects *Unclosed* and *Extra ")"* with positions.
- No console errors.
