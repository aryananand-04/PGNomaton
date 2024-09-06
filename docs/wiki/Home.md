# PGNomaton Wiki

PGNomaton builds a lexer for chess PGN from ordered regular expressions, using only automata implemented in this repository. It covers the whole classic sequence: Thompson's construction, subset construction, minimization, maximal munch, and a pushdown automaton for the part of PGN that is not regular.

The project has two layers:

1. A Python core (`src/lib`) that implements the regex parser, the automata, the scanner, and the PDA.
2. A browser interface that runs the same Python files through Pyodide and visualizes every stage.

The browser is not a second implementation. Tests, validation tools, and the UI all import the same modules.

## Reading guide

- [Theory and Algorithms](Theory-and-Algorithms.md): each stage, its cost, minimization, and why nesting needs a stack.
- [The PGN Lexer](PGN-Lexer.md): the token spec, how it was validated against python-chess, and the Verilog FSM.
- [Architecture](Architecture.md): how the formal model maps to Python, JavaScript, and the browser.
- [User Guide](User-Guide.md): every tab and keyboard shortcut.
- [Development](Development.md): setup, tests, tools, and releases.

## Pipeline at a glance

```mermaid
flowchart LR
    S[Token spec] --> T[Thompson ε-NFAs] --> C[Combined NFA] --> D[Subset DFA] --> M[Minimal DFA] --> X[Maximal-munch scanner] --> K[PDA for variations]
```

The important idea is that token priority is part of the recognizer. When a DFA state contains accepting NFA states for several tokens, the token listed first is attached to that DFA state. During scanning, this rule applies only after the longest accepted prefix has been found.

## Example

With these PGN rules in this order:

```text
PIECE_MOVE = [KQRBN][a-h]?[1-8]?x?[a-h][1-8]
PAWN_MOVE  = [a-h](x[a-h])?[1-8]
PROMOTION  = =?[QRBN]
MATE       = #
```

- `e8Q` lexes as `e8` (`PAWN_MOVE`) then `Q` (`PROMOTION`): after `e8` no token can continue with `Q`.
- `Qd1` lexes as one `PIECE_MOVE`: `Q` alone is an accepting `PROMOTION` state, but maximal munch keeps reading and finds a longer match.
- `Rd8#` lexes as `Rd8` then `#`.

The separation between length and priority is central to the scanner's correctness.
