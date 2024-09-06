# Theory and Algorithms

## 1. Formal model

Finite automata follow the standard five-tuple model:

```text
(Q, Σ, δ, q0, F)
```

- `Q` is the set of states.
- `Σ` is the input alphabet.
- `δ` is the transition function.
- `q0` is the initial state.
- `F` is the set of accepting states.

For an NFA, `δ` returns a set of states and may follow ε-transitions. For a DFA, `δ` returns exactly one state for each state and symbol. The implementation adds an explicit trap state so that this holds.

Accepting states carry a token name. That is what connects the language of the automaton to the token the scanner emits.

## 2. Regex parsing

The project parses its regex language itself. It does not use Python's `re` module.

### Tokenizing the regex

The parser first splits the regex into operands and operators. Every operand is a **set of characters**:

| Input | Operand |
| --- | --- |
| `a` | `{a}` |
| `\+`, `\[`, `\.` | the escaped character itself |
| `\n`, `\t`, `\r` | newline, tab, carriage return |
| `\d`, `\w`, `\s` | digits, word characters, whitespace |
| `[a-h]`, `[KQRBN]`, `[a-c\]\-x]` | the listed characters and ranges |
| `[^}]` | the universe minus `}` |
| `.` | the universe minus newline |

The universe is printable ASCII, tab, newline, carriage return, and one extra symbol, *other*. *Other* stands for every character outside that set. The scanner maps such characters to it, which keeps the alphabet finite and small while still letting `[^}]` accept `é`.

### Validation

Before any NFA is built, a single pass rejects malformed regexes with a position: unclosed or unmatched parentheses, `()`, empty alternatives (`a|`, `a||b`, `(a|)`), nothing to repeat (`*a`), unterminated or empty classes, reversed ranges (`[z-a]`), and a trailing backslash. These used to surface as Python `IndexError`s.

### Explicit concatenation and postfix

Concatenation is implicit, so the parser inserts an internal concatenation operator between anything that ends an operand (an operand, `)`, or a unary operator) and anything that starts one (an operand or `(`):

```text
ab(c|d)*  ->  a · b · (c|d)*
```

The shunting-yard algorithm then converts to postfix:

| Operators | Precedence |
| --- | ---: |
| `*`, `+`, `?` | 3 |
| concatenation | 2 |
| union `\|` | 1 |

## 3. Thompson's construction

Each operand becomes a two-state NFA with one labelled edge per character in its set. `[a-h]` is therefore one fragment with eight edges, not seven nested unions. Operators combine fragments with fixed local rules.

![Thompson construction animation](../assets/thompson-construction.gif)

| Operation | Construction |
| --- | --- |
| Concatenation `AB` | ε from the accept state of `A` to the start of `B`. |
| Union `A\|B` | New start and accept states; branch and merge with ε. |
| Kleene star `A*` | New start and accept; ε to skip, ε to enter, ε to repeat. |
| Positive closure `A+` | New start and accept; ε to enter, ε from `A`'s accept back to `A`'s start, ε to leave. |
| Optional `A?` | New start and accept; ε to enter `A`, ε to skip it. |

### A bug this fixes

An earlier version built `A?` by adding a skip edge from **`A`'s own start state** to a new accept state, and built `A+` by looping into `A`'s start without fresh states. That is only safe when `A`'s start cannot be re-entered. In `(.*c)?` the start of `.*` is revisited after every character, so the skip edge let `(.*c)?b?` accept `"a"`. Using fresh start states, as in the table above, is the textbook construction. A fuzz test against `re.fullmatch` (1,000 random regexes) found the bug, and regression tests pin it down.

### Combining token NFAs

After each token has its NFA, a new global start state gets an ε-edge to every token's start. The result recognizes the union of all token languages while keeping their accepting labels distinct.

## 4. Subset construction

A DFA state is the ε-closure of a set of NFA states. The initial DFA state is the closure of the combined start state.

![Subset construction animation](../assets/subset-construction.gif)

For each unprocessed DFA state:

1. Collect the symbols that actually leave its NFA states, rather than every symbol in the alphabet.
2. For each such symbol, follow it from every NFA state in the set and take the ε-closure. Closures are cached per NFA state.
3. Reuse the resulting set if it has been seen, or create a new DFA state.

Finally, every missing (state, symbol) pair is pointed at one shared trap state, so `δ` is total.

### Resolving accepting-state conflicts

One DFA state may contain accept states for several tokens. The token listed first in the spec wins. This settles equal-length ambiguity before scanning starts.

## 5. Minimization

Subset construction does not produce the smallest DFA. PGNomaton minimizes with **Moore's partition refinement**:

1. Initial partition: one block per token label, one block for non-accepting states, one for the trap.
2. Give each state the signature (its block, the block reached on each symbol).
3. States with different signatures go to different blocks. Repeat until the number of blocks stops changing.
4. Each block becomes one state.

Putting each token in its own initial block is what makes the result safe for a lexer. Two states merge only if they emit the same token and behave identically on every continuation, so maximal munch and priority give the same tokens. A test compares the scans of both DFAs on random inputs.

Moore's algorithm costs `O(n² · |Σ|)` in the worst case. Hopcroft's algorithm reaches `O(n log n · |Σ|)`, but for DFAs with tens of states the simpler algorithm is fast enough (3.5 ms for PGN) and much easier to follow.

| Spec | Subset DFA | Minimal DFA |
| --- | ---: | ---: |
| PGN (18 tokens) | 71 | 59 |
| C-like (30 tokens) | 69 | 68 |
| `(a\|b)*abb` | 5 (states A–E in the Dragon Book) | 4 (A and C merge, as in the textbook) |

## 6. Maximal-munch scanning

The scanner walks the minimized DFA from the current position. It does not stop at the first accepting state. It remembers the most recent one and keeps going until the next transition reaches the trap.

![Maximal-munch animation](../assets/maximal-munch.gif)

- If an accepting state was recorded, the text up to it is emitted and scanning restarts right after it.
- If none was recorded, no token starts here: scanning stops with an error naming the stuck text, line, and column.

For `Qd1`, the scanner reaches an accepting `PROMOTION` state after `Q`, keeps going, reaches `PIECE_MOVE` after `Qd1`, and emits the longer match.

## 7. Cost analysis

Let `R` be the total regex length, `|Q|` the NFA size, `|Σ|` the alphabet size, `n` the number of DFA states, and `|w|` the input length.

| Stage | Time |
| --- | --- |
| Regex parsing | `O(R)` |
| Thompson's construction | `O(R · |Σ|)` (class operands add one edge per character) |
| Subset construction | `O(2^|Q| · |Σ| · |Q|)` worst case; tiny in practice |
| Minimization (Moore) | `O(n² · |Σ|)` |
| Scanning | `O(|w|²)` worst case, close to `O(|w|)` for PGN |

The scanner can rescan lookahead after backing up to the last accepting position, hence the quadratic bound. Reps (1998) gives a linear-time method.

## 8. Beyond regular: nested variations

PGN variations nest: `1. e4 (1. d4 (1. c4) d5) e5`. The language of well-nested parentheses (the Dyck language) is context-free but not regular.

**Why no DFA works.** Consider the prefixes `(`, `((`, `(((`, …. For `i ≠ j`, appending `)` repeated `i` times completes `(`ⁱ to a balanced string but not `(`ʲ. So every pair of prefixes is distinguishable, and by the Myhill–Nerode theorem any DFA for the language needs infinitely many states.

**The experiment.** `pda.depth_experiment` makes this concrete with the project's own pipeline. For each `d` it builds the regex for "balanced, at most `d` deep" over `{x, (, )}`:

```text
R0 = x*        Rd = (x | \( R(d-1) \))*
```

It then constructs and minimizes its DFA. The minimal DFA always has `d + 2` states (depths 0 to `d`, plus the trap). It accepts depth `d` and rejects depth `d + 1`.

**The pushdown automaton.** `pda.run_pda` reads the scanner's token stream with one control state and the stack alphabet `{Z0, V}`:

```text
δ(q, VAR_OPEN,  X)  = (q, V X)      push a frame
δ(q, VAR_CLOSE, V)  = (q, ε)        pop a frame
δ(q, VAR_CLOSE, Z0) = reject        ')' with nothing open
δ(q, other,     X)  = (q, X)        stack untouched
δ(q, end,       Z0) = accept
δ(q, end,       V)  = reject        a variation never closed
```

The lexer and the PDA split the work the way compilers do: the DFA recognizes the regular tokens, and the stack handles the one non-regular structure.

## 9. Limitations and next steps

- The lexer checks the shape of moves, not legality. Legality needs board state.
- The PDA checks nesting only. A full PGN grammar would also require each variation to follow a move.
- Scanning stops at the first lexical error.
- Whitespace is skipped by the scanner instead of being a token rule.
- Graph views cap the number of drawn states.

Natural next steps: error recovery, Hopcroft's algorithm for comparison, a linear-time maximal-munch scanner, and a grammar-level parser for movetext.
