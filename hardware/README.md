# SAN recognizer in Verilog

`san_fsm.v` is generated from the minimized DFA for the PGN move tokens. Do not edit it by hand:

```bash
.venv/bin/python tools/dfa_to_verilog.py --check
```

## Interface

| Port | Dir | Meaning |
| --- | --- | --- |
| `clk`, `rst` | in | clock, synchronous reset to the start state |
| `start` | in | this byte begins a new lexeme |
| `valid`, `ch[7:0]` | in | one input byte per cycle |
| `state[4:0]` | out | current DFA state (`0` = trap) |
| `token[2:0]` | out | token for the bytes so far: 1 `CASTLE`, 2 `PIECE_MOVE`, 3 `PAWN_MOVE`, 4 `PROMOTION`, 5 `CHECK`, 6 `MATE`, 0 none |
| `dead` | out | trap reached: no continuation can become a token |

`san_fsm_next` is the combinational next-state function. `san_fsm` registers it. Maximal munch (remember the last cycle where `token != 0`, stop when `dead` goes high, back up) belongs in the surrounding datapath, as in the Python scanner.

## What is verified

| Check | How | Result |
| --- | --- | --- |
| Next-state logic equals the DFA | Yosys `miter -equiv` + `sat -prove` against an exhaustive (state, byte) table generated from the DFA | proved for all 26 live states × 256 bytes |
| The proof can fail | change one byte range in the generated file and rerun | proof fails, as it should |
| Synthesizes | Yosys `synth_ice40` | 117 LUT4, 8 flip-flops, 35 carry cells |
| Clocked behaviour | `san_fsm_tb.v`, 25 inputs with expected tokens from the Python DFA | **not run here** (no simulator was available) |

To run the testbench with Icarus Verilog:

```bash
iverilog -o san_fsm_tb hardware/san_fsm_tb.v hardware/san_fsm.v && vvp san_fsm_tb
```
