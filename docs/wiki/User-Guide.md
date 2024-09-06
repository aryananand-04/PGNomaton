# User Guide

## Start the application

From the project folder:

```bash
python3 -m http.server 8000 --directory src
```

Open <http://localhost:8000>. Opening `index.html` as a `file://` URL does not work, because the browser must fetch the Python modules over HTTP.

The first load downloads Pyodide and the graph libraries. The header pill shows `DFA: 71 → 59 states` once the default PGN spec is built.

## Tokens tab

Each row is a token name and a regular expression. Hover a name in a preset to see what it matches.

- **Preset**: switch between *PGN (chess)* and *C-like language*. Switching replaces the rows and rebuilds.
- Drag the handle or use the arrows to change priority. Earlier rows win ties of equal length.
- **Build Automata** after editing. Errors name the token and position, for example `Token NAG: Unterminated character class at position 2`.
- **Reset** restores the current preset.

Open **Supported regex features** for the syntax: classes like `[a-h]`, `[KQRBN]`, `[^}]`, the `.` wildcard, and the escapes `\n \t \d \w \s`.

## Scan tab

Paste PGN, or use **Open .pgn file**, then select **Tokenize**. The table lists lexeme, token, line, and column. The highlighted view colors every token class.

Very large inputs list only the first 2,000 tokens and skip inline highlighting. The full token count is still shown.

If scanning fails, the error shows the text that matched no token and where it starts, for example `No token matches 'e9' at line 1, col 4`.

## NFA tab

Choose one token to see its Thompson NFA, or the combined NFA. Edges carrying many characters are labelled by ranges (`a-h`) or by complement (`[^}]`). Dashed edges are ε-transitions.

## DFA tab

The stat cards compare the subset-construction DFA with the minimized DFA. Use **Show** to switch between them. Hover a minimized state to see how many states it merges. The scanner always uses the minimized DFA.

The trap state can be hidden. That changes only the drawing.

## Step-by-Step tab

Enter a short input and select **Start Debugger**. The graph unrolls the path through the minimized DFA, one node per character, with the same state labels as the DFA tab.

| Control | Behavior |
| --- | --- |
| Play or Pause | Advance automatically. |
| Step | One transition or one token emission. |
| Run Token | Continue until the next token is emitted. |
| Run All | Finish immediately. |
| Playback speed | 0.5×, 1×, 2×, 4×. |
| Stop / Reset | End the trace and return to the editor. |

A good first example is `12. O-O-O Rd8 13. Rxd7+`. Watch `R` reach an accepting `PROMOTION` state before maximal munch carries on to `Rd8`.

## PDA tab

**1 · Run the pushdown automaton.** Pick an example (*Nested*, *Unclosed*, *Extra ")"*), use the Scan tab's text, or type your own, then select **Run PDA**. You get:

- accepted or rejected, with the exact position of an unclosed or unmatched parenthesis,
- the number of variations and the maximum depth,
- a chart of stack depth over the token stream,
- a trace of every push and pop with the stack contents,
- the formal definition of the PDA.

**2 · Why no DFA can do it.** A table builds the minimal DFA for "nested at most *d* deep" for *d* = 1 to 6. Each needs *d* + 2 states and rejects depth *d* + 1, while the PDA accepts it. Below the table, draw the minimal DFA for a chosen depth.

## Keyboard shortcuts

| Shortcut | Context | Action |
| --- | --- | --- |
| `Alt + 1` … `Alt + 6` | Anywhere | Tokens, Scan, NFA, DFA, Step-by-Step, PDA |
| `Ctrl/Cmd + Enter` | Tokens | Build automata |
| `Ctrl/Cmd + Enter` | Scan | Tokenize |
| `Ctrl/Cmd + Enter` | Step-by-Step | Start or play |
| `Ctrl/Cmd + Enter` | PDA | Run the PDA |
| `Space` | Initialized step trace | Play or pause |

## Troubleshooting

### The page stays on the loading screen

Pyodide and the graph libraries come from public CDNs, so the first load needs the network. Check the browser console for network or Content Security Policy errors.

### A build fails

The error names the token and the position in its regex. Common causes: an unescaped `[`, `]`, `(` or `)` meant literally (write `\[`, `\(`), an empty alternative such as `a|`, or a reversed range such as `[z-a]`.

### The graph is incomplete

Graph views are capped. Raise **Max states rendered** carefully, or look at a single token's NFA.

### Old token rules come back after a refresh

Rules are saved in local storage on purpose. Use **Reset**, or pick the preset again.
