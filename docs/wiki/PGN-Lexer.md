# The PGN Lexer

PGN (Portable Game Notation) is the plain-text format for chess games. A file is a sequence of games, and each game has two parts:

```text
[Event "Paris Opera"]                 <- tag pairs
[White "Morphy, Paul"]

1. e4 e5 2. Nf3 d6 3. d4 Bg4 $6        <- movetext: move numbers, SAN moves, NAGs,
{ This pin is already dubious. }          comments, variations, and a result
(3... exd4 4. Nxd4 (4. Qxd4) 4... Nf6)
4. dxe5 ... 17. Rd8# 1-0
```

Lexically, almost all of PGN is regular. The exception is variations, which nest.

## Token spec

The spec lives in `src/lib/presets.py`. Order is priority.

| # | Token | Regex | Notes |
| ---: | --- | --- | --- |
| 1 | `TAG` | `\[[A-Za-z0-9][A-Za-z0-9_+#=:\-]*[ \t]+"([^"\\\n]\|\\.)*"[ \t]*\]` | one token per tag pair; `\"` and `\\` escapes inside the value |
| 2 | `COMMENT` | `\{[^}]*\}` | may span lines and contain any Unicode |
| 3 | `LINE_COMMENT` | `;[^\n]*` | |
| 4 | `ESCAPE_LINE` | `%[^\n]*` | the spec's escape mechanism |
| 5 | `RESULT` | `1-0\|0-1\|1/2-1/2\|\*` | |
| 6 | `MOVE_NUMBER` | `[0-9]+\.` | `12.` |
| 7 | `CONTINUATION` | `[0-9]+\.\.\.` | `12...` before a Black move |
| 8 | `CASTLE` | `O-O(-O)?\|0-0(-0)?` | zeros are common in hand-typed files |
| 9 | `PIECE_MOVE` | `[KQRBN][a-h]?[1-8]?x?[a-h][1-8]` | disambiguation by file, rank, or both |
| 10 | `PAWN_MOVE` | `[a-h](x[a-h])?[1-8]` | |
| 11 | `PROMOTION` | `=?[QRBN]` | `=Q`, or `Q` in `e8Q` |
| 12 | `CHECK` | `\+` | |
| 13 | `MATE` | `#` | |
| 14 | `ANNOTATION` | `[!?][!?]?` | `!`, `?`, `!!`, `??`, `!?`, `?!` |
| 15 | `NAG` | `\$[0-9]+` | numeric annotation glyph |
| 16 | `NULL_MOVE` | `--\|Z0` | used in analysis |
| 17 | `VAR_OPEN` | `\(` | |
| 18 | `VAR_CLOSE` | `\)` | |

Check, mate, and promotion are separate tokens rather than part of the move token. That keeps the move regexes small and makes maximal munch visible: `Nf3+` is `PIECE_MOVE` then `CHECK`.

### The alphabet

The DFA's alphabet is every character some regex mentions, plus one symbol called *other*. Negated classes such as `[^}]` are complements within a finite universe (printable ASCII, tab, newline, carriage return, and *other*). Any input character outside that universe, such as `é` or `😀` in a comment, is mapped to *other*. The PGN DFA therefore has 99 symbols and still accepts comments and tag values in any script.

Whitespace between tokens is skipped by the scanner. Inside `TAG` it is part of the token.

### Sizes

| Machine | States |
| --- | ---: |
| Combined ε-NFA | 193 |
| Subset-construction DFA (incl. trap) | 71 |
| Minimized DFA (incl. trap) | 59 |

## Validation against python-chess

`tools/validate_pgn.py` turns the token stream back into chess and compares it with what python-chess parses from the same file:

1. `TAG` tokens are parsed into (name, value) pairs and compared with `game.headers`.
2. Move tokens plus their `PROMOTION`/`CHECK`/`MATE` suffixes become SAN strings and are replayed on a board. `VAR_OPEN` saves the position and rewinds one move, and `VAR_CLOSE` restores it, as the PDA's stack does.
3. The resulting list of (position, move) pairs must equal the one python-chess produces when it walks its game tree in PGN order.

A game passes only if the DFA cut the text into the right lexemes, every SAN token is legal in its position, and the variation structure agrees.

Latest run (see `data/validation-report.md`):

| Source | Games | Moves | Variations |
| --- | ---: | ---: | ---: |
| PGN Mentor, Fischer database | 827 / 827 | 67,340 | 0 |
| Lichess games export (200 games, clock and eval comments) | 200 / 200 | 16,619 | 0 |
| Lichess study, Candidates 2026 annotations | 56 / 56 | 10,119 | 959 |
| Lichess study, World Championship 2024 annotations | 14 / 14 | 5,834 | 697 |
| python-chess test files and the bundled sample | 15 / 15 | 1,046 | 2 |
| **Total** | **1,112 / 1,112** | **100,958** | **1,658** |

As a negative control, a test removes SAN disambiguation from `PIECE_MOVE`. The validator then reports the lexer stopping at `Nbd7` and the affected games failing.

## Nested variations

The annotated studies nest variations up to four levels deep. The PDA tab and `pda.py` explain why the scanner alone cannot check that nesting and how a stack does. See [Theory and Algorithms](Theory-and-Algorithms.md#8-beyond-regular-nested-variations).

## Hardware

`tools/dfa_to_verilog.py` emits the minimized DFA for the six move tokens as a Verilog FSM, formally proves the logic equal to the DFA with Yosys, and synthesizes it (117 LUT4, 8 flip-flops on iCE40). See `hardware/README.md`.
