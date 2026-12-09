# PGNomaton

Chess notation, read by automata built from scratch.

**Live demo:** https://aryananand-04.github.io/PGNomaton/

PGNomaton turns ordered regular expressions into a lexer for **PGN** (Portable Game Notation), the text format chess games are stored in. Every stage is implemented in this repository and shown in the browser:

**regex → ε-NFA (Thompson) → DFA (subset construction) → minimal DFA (Moore) → maximal-munch scanner → pushdown automaton for nested variations**

## Video demo

[![Watch the PGNomaton video demo](docs/demo/overview.jpg)](docs/demo/overview.mp4)

Follow a chess game from token definitions to a minimized DFA. The video steps through longest-match scanning and shows how the stack tracks nested variations.

[Watch the 24-second demo](docs/demo/overview.mp4). [Annotated interface GIF](docs/assets/demo.gif).

<sub>Music by Sascha Ende, “Happy Beats / Business Moves”, Vol. 9 (edited excerpt). [Source](https://ende.app/en) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)</sub>

> The browser runs the real Python implementation through Pyodide. There is no backend and no regex library or chess library behind the lexer. python-chess is used only by the offline validation script.

## Results

| What | Measured |
| --- | --- |
| Agreement with python-chess on real PGN | **1,112 / 1,112 games**: 100,958 moves and 1,658 variations replayed in the same order, from the same positions |
| Real files checked | 12 files, 1.85 MB: Lichess games and annotated studies, a PGN Mentor database (Fischer, 827 games), python-chess edge cases (BOM, empty lines, engine output) |
| Deepest real variation nesting | 4 levels (Lichess *World Championship 2024: Annotated Games*), accepted by the PDA |
| PGN DFA | 193 NFA states → 71 DFA states → **59 after minimization** (−17%), alphabet of 99 symbols |
| Build time | 2.4 ms subset construction + 3.5 ms minimization (CPython 3.13) |
| Scan speed | 1.85 MB lexed in 0.34 s, 215,847 tokens (CPython 3.13) |
| Bounded-depth DFAs | depth ≤ *d* needs exactly *d* + 2 states and always rejects depth *d* + 1 |
| Hardware | SAN move recognizer as Verilog: 26 states + trap, **formally proven equal** to the DFA on all 256 byte values, 117 LUT4 + 8 flip-flops on iCE40 |
| Tests | 48 unit tests, including 1,000 random regexes checked against Python's `re` |

The validation table per file is in [data/validation-report.md](data/validation-report.md).

## The pipeline

```mermaid
flowchart LR
    S["Token spec<br/>(name, regex) in priority order"] --> P["Regex parser<br/>classes, escapes, errors<br/>shunting-yard to postfix"]
    P --> T["Thompson's construction<br/>one ε-NFA per token"]
    T --> C["Combined NFA<br/>new start state, ε to each token"]
    C --> D["Subset construction<br/>first token in the spec wins ties"]
    D --> M["Moore minimization<br/>merge equivalent states, keep labels"]
    M --> X["Maximal-munch scanner<br/>longest match, then priority"]
    X --> K["PDA<br/>stack checks nested ( … )"]
```

Two rules make overlapping token definitions deterministic:

1. Choose the longest prefix any token accepts (maximal munch).
2. If several tokens accept that same prefix, choose the one listed first.

In PGN this is what separates `Q` (a `PROMOTION` suffix, as in `e8Q`) from `Qd1` (a `PIECE_MOVE`), and `1.` (a `MOVE_NUMBER`) from `1-0` (a `RESULT`).

## The PGN token spec

The default preset, defined once in [`src/lib/presets.py`](src/lib/presets.py) and shared by the browser, the tests, and the tools:

| Token | Regex | Matches |
| --- | --- | --- |
| `TAG` | `\[[A-Za-z0-9][A-Za-z0-9_+#=:\-]*[ \t]+"([^"\\\n]\|\\.)*"[ \t]*\]` | `[Event "F/S Return Match"]` |
| `COMMENT` | `\{[^}]*\}` | `{ may span lines, any characters }` |
| `LINE_COMMENT` | `;[^\n]*` | `; rest of the line` |
| `ESCAPE_LINE` | `%[^\n]*` | `% escape line` |
| `RESULT` | `1-0\|0-1\|1/2-1/2\|\*` | `1-0`, `1/2-1/2`, `*` |
| `MOVE_NUMBER` | `[0-9]+\.` | `12.` |
| `CONTINUATION` | `[0-9]+\.\.\.` | `12...` |
| `CASTLE` | `O-O(-O)?\|0-0(-0)?` | `O-O`, `O-O-O` |
| `PIECE_MOVE` | `[KQRBN][a-h]?[1-8]?x?[a-h][1-8]` | `Nf3`, `Nbd7`, `R1e2`, `Qh4xe1` |
| `PAWN_MOVE` | `[a-h](x[a-h])?[1-8]` | `e4`, `exd5` |
| `PROMOTION` | `=?[QRBN]` | `=Q` |
| `CHECK` / `MATE` | `\+` / `#` | `+`, `#` |
| `ANNOTATION` | `[!?][!?]?` | `!`, `??`, `!?` |
| `NAG` | `\$[0-9]+` | `$1`, `$146` |
| `NULL_MOVE` | `--\|Z0` | `--` |
| `VAR_OPEN` / `VAR_CLOSE` | `\(` / `\)` | variation brackets |

A C-like preset is also included and can be selected from the Tokens tab.

## Why nested variations need a stack

PGN variations can contain variations: `1. e4 (1. d4 (1. c4) d5) e5`. The set of properly nested strings is not regular, so no DFA can check it. PGNomaton shows this in two ways:

- **The PDA tab** runs a deterministic pushdown automaton over the scanner's tokens. It pushes on `VAR_OPEN`, pops on `VAR_CLOSE`, accepts on an empty stack, and reports the exact position of an unclosed or extra parenthesis.
- **The bounded-depth experiment** uses this project's own pipeline to build the minimal DFA for "nested at most *d* deep":

| Depth *d* | Subset DFA | Minimal DFA | DFA on depth *d* | DFA on depth *d*+1 | PDA on depth *d*+1 |
| ---: | ---: | ---: | --- | --- | --- |
| 1 | 6 | 3 | accepts | rejects | accepts |
| 2 | 9 | 4 | accepts | rejects | accepts |
| 3 | 12 | 5 | accepts | rejects | accepts |
| 6 | 21 | 8 | accepts | rejects | accepts |

Each extra level costs one more state, so covering every depth would need infinitely many. In Myhill–Nerode terms, the prefixes `(`, `((`, `(((`, … are pairwise distinguishable.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> q
    q --> q: VAR_OPEN / push V
    q --> q: VAR_CLOSE, top V / pop
    q --> q: any other token / no change
    q --> reject: VAR_CLOSE, top Z0
    q --> accept: end of input, top Z0
    q --> reject: end of input, top V
```

## DFA minimization

Subset construction often produces states that behave identically. Minimization uses Moore's partition refinement:

1. Start with one block per accepted token, one for non-accepting states, and one for the trap state.
2. Split any block whose members disagree on which block some symbol leads to.
3. Repeat until nothing splits.

Keeping each token label in the initial partition makes the minimized DFA scan **identically**: same tokens, same priority. The tests check this on random inputs, and the DFA tab toggles between the two machines.

## Regex syntax

| Syntax | Meaning | Example |
| --- | --- | --- |
| `ab`, `a\|b` | concatenation, union | `O-O\|0-0` |
| `a*`, `a+`, `a?` | zero or more, one or more, optional | `(-O)?` |
| `( … )` | grouping | `(x[a-h])?` |
| `[a-h]`, `[KQRBN]`, `[^}]` | classes: ranges, lists, negation | `[a-h][1-8]` |
| `.` | any character except newline | `;.*` |
| `\d`, `\w`, `\s` | digit, word, whitespace | `\$\d+` |
| `\n`, `\t`, `\r` | newline, tab, carriage return | `;[^\n]*` |
| `\X` | any other escaped character is literal | `\[`, `\+`, `\$` |

A character class becomes one NFA fragment with one labelled edge per character, not a chain of unions. Characters outside printable ASCII and whitespace (accents, emoji, control codes) all act as one symbol, *other*, which `.` and negated classes include. That keeps the alphabet at 99 symbols while letting comments and tags contain any Unicode. Malformed regexes are reported with the token name and position, for example `Token NAG: Unterminated character class at position 2`.

## Hardware: the SAN recognizer in Verilog

`tools/dfa_to_verilog.py` turns the minimized DFA for the move tokens (`CASTLE`, `PIECE_MOVE`, `PAWN_MOVE`, `PROMOTION`, `CHECK`, `MATE`) into [`hardware/san_fsm.v`](hardware/san_fsm.v). Character classes become byte-range comparisons:

```verilog
S0: begin
    if (ch == 8'h23) next = S1;                               // #
    else if (ch == 8'h2b) next = S2;                          // +
    ...
    else if ((ch >= 8'h61 && ch <= 8'h68)) next = S8;         // a-h
end
```

`--check` runs Yosys (`pip install yowasp-yosys`) to prove the generated next-state logic equal to an exhaustive (state, byte) table taken from the DFA. As a negative control, changing one byte range makes the proof fail. It also synthesizes the design for an iCE40 FPGA. A self-checking Icarus Verilog testbench is generated next to it. See [hardware/README.md](hardware/README.md).

## Run locally

The app is static, but it must be served over HTTP so the browser can load Pyodide and the Python modules:

```bash
python3 -m http.server 8000 --directory src
```

Then open <http://localhost:8000>. The first visit downloads the Pyodide runtime (about 10 MB, cached afterwards).

Keyboard shortcuts: `Alt+1` to `Alt+6` switch tabs, `Ctrl/Cmd+Enter` builds, scans, starts the trace or runs the PDA in the current tab, and `Space` plays or pauses the trace.

## Tests and tools

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

.venv/bin/python -m unittest discover -s tests -v        # 48 tests (python-chess tests skip if not installed)
.venv/bin/python tools/fetch_samples.py                   # download real PGN into data/external/
.venv/bin/python tools/validate_pgn.py data/samples/*.pgn data/external/*.pgn --markdown data/validation-report.md
.venv/bin/python tools/dfa_to_verilog.py --check          # regenerate Verilog, prove, synthesize
```

The core and its tests need only the standard library. `requirements-dev.txt` adds python-chess (validation), Yosys (Verilog check), and Pillow (demo GIF).

## Project structure

```text
src/
  index.html, style.css          browser shell
  js/                            UI: tabs, graph rendering, Pyodide wrapper
  lib/
    regex_to_NFA.py              regex parser, Thompson's construction
    NFA_to_DFA.py                subset construction, minimization, scanner
    pda.py                       pushdown automaton, bounded-depth experiment
    presets.py                   PGN and C-like token specs and samples
    lex_bridge.py                JSON/DOT bridge used by Pyodide
tests/                           unit tests (standard library unittest)
tools/
  validate_pgn.py                compare against python-chess
  fetch_samples.py               download real PGN files
  dfa_to_verilog.py              DFA -> Verilog, Yosys proof and synthesis
  record_demo.mjs, frames_to_gif.py   regenerate docs/assets/demo.gif
hardware/                        generated Verilog FSM and testbench
data/samples/                    small committed PGN sample
data/validation-report.md        latest validation table
docs/wiki/                       theory, architecture, user guide, development
```

## Limitations

- The lexer checks the **shape** of moves, not legality: `Ka1` lexes even when no king can go there. Legality needs a board, which is the validation script's job.
- The PDA checks that variations nest. It does not check that each variation follows a move.
- Scanning stops at the first lexical error. There is no recovery.
- The scanner may rescan lookahead after a token, so the worst case is quadratic (see Reps, 1998, for the linear-time method).
- Graph views cap the number of drawn states.
- The browser needs the network on first load (Pyodide, Viz.js, Tailwind from CDNs).
- The Verilog testbench has not been run here because no simulator was available. The combinational logic is formally proven and the design synthesizes.

## Author

PGNomaton is designed, built and maintained by **Aryan Anand**.

## Documentation

- [Wiki home](docs/wiki/Home.md)
- [Theory and algorithms](docs/wiki/Theory-and-Algorithms.md)
- [The PGN lexer](docs/wiki/PGN-Lexer.md)
- [Architecture](docs/wiki/Architecture.md)
- [User guide](docs/wiki/User-Guide.md)
- [Development and testing](docs/wiki/Development.md)
