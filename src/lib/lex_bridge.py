"""
Bridge module exposed to the JS frontend via Pyodide.

  - presets() -> json                         built-in token specs and samples
  - build(token_specs_json) -> summary_json   NFAs, DFA and minimized DFA
  - scan_text(source) -> tokens_json          full maximal-munch scan
  - nfa_dot(token_name, max_states) -> dot    one token's NFA, or the combined NFA
  - dfa_dot(max_states, hide_trap, highlight, which) -> dot   'min' or 'raw' DFA
  - step_*(...)                               step-by-step scanner
  - pda_check(source, open, close) -> json    variation nesting with a stack
  - depth_experiment(max_depth) -> json       bounded-depth DFAs vs the PDA
  - bounded_dfa_dot(depth) -> dot

The automata code lives in regex_to_NFA.py, NFA_to_DFA.py and pda.py; this module only
translates to and from JSON so the JS side never sees raw Python objects.
"""
import json
import time

from regex_to_NFA import (
    State, accept_State, NFA_Builder, combine_NFAs, RegexError,
    EPSILON, OTHER, UNIVERSE,
)
from NFA_to_DFA import (
    DFA_State, DFA_Accept_State, DFA_Trap_State,
    NFA_to_DFA, minimize_DFA, tokenize, lex_error, advance_position, WHITESPACE,
)
from presets import PRESETS
import pda as pda_mod


_state: dict = {
    "dfa": None,          # subset-construction DFA
    "min_dfa": None,      # minimized DFA, used for scanning
    "token_nfas": {},
    "combined_nfa": None,
    "token_order": [],
    "labels": {},         # which -> {id(state): "S0"}
}

_stepper = None


# ---------------------------------------------------------------------------
# Presets
# ---------------------------------------------------------------------------

def presets() -> str:
    return json.dumps({
        key: {
            "label": p["label"],
            "tokens": [{"name": n, "regex": r, "description": d} for n, r, d in p["tokens"]],
            "sample": p["sample"],
            "step_sample": p["step_sample"],
        }
        for key, p in PRESETS.items()
    })


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def _validate_specs(specs) -> dict[str, str]:
    token_dict: dict[str, str] = {}
    rows: dict[str, int] = {}
    for row, entry in enumerate(specs, start=1):
        name = (entry.get("name") or "").strip()
        regex = entry.get("regex") or ""
        if not name and not regex:
            continue
        if not name:
            raise ValueError(f"Row {row}: the regex has no token name.")
        if not regex:
            raise ValueError(f"Row {row}: token {name} has no regex.")
        if name in token_dict:
            raise ValueError(f"Duplicate token name {name} (rows {rows[name]} and {row}).")
        token_dict[name] = regex
        rows[name] = row
    if not token_dict:
        raise ValueError("No valid token specs.")
    return token_dict


def _count_nfa_states(initial) -> int:
    return len(_collect_nfa_states(initial))


def build(token_specs_json: str) -> str:
    """Build NFAs, the DFA and the minimized DFA from a JSON list of {name, regex}."""
    try:
        token_dict = _validate_specs(json.loads(token_specs_json))

        t0 = time.perf_counter()
        token_nfas = {}
        for name, regex in token_dict.items():
            try:
                token_nfas[name] = NFA_Builder(regex, name)
            except RegexError as e:
                raise ValueError(f"Token {name}: {e}") from None
        # combine_NFAs only adds a new start state with ε-edges into each token NFA,
        # so the per-token NFAs stay valid for display.
        combined = combine_NFAs(list(token_nfas.values()))
        order = list(token_dict.keys())
        dfa = NFA_to_DFA(combined, order)
        t1 = time.perf_counter()
        min_dfa = minimize_DFA(dfa)
        t2 = time.perf_counter()

        _state.update({
            "dfa": dfa, "min_dfa": min_dfa, "token_nfas": token_nfas,
            "combined_nfa": combined, "token_order": order,
            "labels": {"raw": _bfs_labels(dfa), "min": _bfs_labels(min_dfa)},
        })

        return json.dumps({
            "ok": True,
            "error": None,
            "token_count": len(token_dict),
            "nfa_states": _count_nfa_states(combined.initial_State),
            "dfa_states": len(dfa.Q),
            "accept_states": len(dfa.accept_States),
            "min_dfa_states": len(min_dfa.Q),
            "min_accept_states": len(min_dfa.accept_States),
            "alphabet_size": len(dfa.alphabet),
            "build_ms": round((t1 - t0) * 1000, 1),
            "minimize_ms": round((t2 - t1) * 1000, 1),
        })
    except Exception as e:  # noqa: BLE001
        msg = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
        return json.dumps({"ok": False, "error": msg})


# ---------------------------------------------------------------------------
# Scan
# ---------------------------------------------------------------------------

def _tokens_json(tokens):
    return [{"lexeme": l, "token": t, "line": ln, "col": c} for (l, t, ln, c) in tokens]


def scan_text(source: str) -> str:
    """Full maximal-munch scan with the minimized DFA."""
    if _state["min_dfa"] is None:
        return json.dumps({"ok": False, "error": "DFA not built yet.", "tokens": []})
    tokens, error = tokenize(source, _state["min_dfa"])
    return json.dumps({"ok": error is None, "error": error, "tokens": _tokens_json(tokens)})


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------

def _char_label(c: str) -> str:
    return {EPSILON: "ε", OTHER: "other", " ": "␠", "\n": "\\n", "\t": "\\t", "\r": "\\r"}.get(c, c)


def _ranges(chars) -> str:
    """'abcdefgh123' -> 'a-h 1-3'. OTHER is listed last as 'other'."""
    codes = sorted(ord(c) for c in chars if c != OTHER)
    parts = []
    i = 0
    while i < len(codes):
        j = i
        while j + 1 < len(codes) and codes[j + 1] == codes[j] + 1:
            j += 1
        if j - i >= 2:
            parts.append(f"{_char_label(chr(codes[i]))}-{_char_label(chr(codes[j]))}")
        else:
            parts.extend(_char_label(chr(c)) for c in codes[i:j + 1])
        i = j + 1
    if OTHER in chars:
        parts.append("other")
    return " ".join(parts)


def char_set_label(chars) -> str:
    chars = set(chars)
    if len(chars) > len(UNIVERSE) // 2 and chars <= UNIVERSE:
        missing = UNIVERSE - chars
        return "any" if not missing else f"[^{_ranges(missing)}]"
    return _ranges(chars)


def _dot_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


# ---------------------------------------------------------------------------
# Graph DOT generation
# ---------------------------------------------------------------------------

def _collect_nfa_states(initial: State) -> dict[int, State]:
    visited: dict[int, State] = {}
    queue: list[State] = [initial]
    while queue:
        s = queue.pop()
        if id(s) in visited:
            continue
        visited[id(s)] = s
        for targets in s.transitions.values():
            for t in targets:
                if id(t) not in visited:
                    queue.append(t)
    return visited


def _bfs(initial, successors, limit=None, skip=lambda s: False) -> list:
    order, seen, queue, head = [], {id(initial)}, [initial], 0
    while head < len(queue) and (limit is None or len(order) < limit):
        s = queue[head]
        head += 1
        if skip(s):
            continue
        order.append(s)
        for t in successors(s):
            if id(t) not in seen:
                seen.add(id(t))
                queue.append(t)
    return order


def _nfa_successors(s):
    for targets in s.transitions.values():
        yield from targets


def _dfa_successors(s):
    return s.transitions.values()


def _bfs_labels(dfa) -> dict[int, str]:
    order = _bfs(dfa.initial_State, _dfa_successors, skip=lambda s: isinstance(s, DFA_Trap_State))
    labels = {id(s): f"S{i}" for i, s in enumerate(order)}
    labels[id(dfa.trap)] = "trap"
    return labels


_GRAPH_HEADER = [
    "  rankdir=LR;",
    "  bgcolor=\"transparent\";",
    "  node [shape=circle, style=filled, fillcolor=\"#fafaf9\", color=\"#78716c\","
    " fontname=\"Helvetica Neue, Arial, sans-serif\", fontsize=9, width=0.42, penwidth=1.2];",
    "  edge [fontname=\"Helvetica Neue, Arial, sans-serif\", fontsize=8,"
    " color=\"#a8a29e\", arrowsize=0.7, penwidth=1.0];",
    "  __start [shape=point, width=0.12, color=\"#b45309\"];",
]


def nfa_dot(token_name: str | None = None, max_states: int = 80) -> str:
    """DOT graph for a token's NFA, or the combined NFA if token_name is None."""
    if _state["dfa"] is None:
        return "digraph G { label=\"Build the DFA first.\" }"

    if token_name is None or token_name == "__combined__":
        nfa = _state["combined_nfa"]
    else:
        nfa = _state["token_nfas"].get(token_name)
        if nfa is None:
            return f"digraph G {{ label=\"Unknown token: {_dot_escape(token_name)}\" }}"

    total = _count_nfa_states(nfa.initial_State)
    order = _bfs(nfa.initial_State, _nfa_successors, limit=max_states)
    states = {id(s): s for s in order}
    short = {id(s): f"q{i}" for i, s in enumerate(order)}

    lines = ["digraph NFA {", *_GRAPH_HEADER,
             "  graph [pad=\"0.3\", ranksep=\"0.6\", nodesep=\"0.35\"];",
             f"  __start -> n{id(nfa.initial_State)} [color=\"#b45309\", penwidth=1.5];"]

    for sid, s in states.items():
        lbl = short[sid]
        if isinstance(s, accept_State):
            lines.append(
                f"  n{sid} [shape=doublecircle, label=\"{lbl}\\n{_dot_escape(s.token)}\","
                " fillcolor=\"#f0fdf4\", color=\"#16a34a\", fontcolor=\"#166534\", fontsize=8, penwidth=1.5];")
        else:
            lines.append(f"  n{sid} [label=\"{lbl}\", fontcolor=\"#57534e\"];")

    edge_chars: dict[tuple[int, int], set[str]] = {}
    for sid, s in states.items():
        for char, targets in s.transitions.items():
            for t in targets:
                if id(t) in states:
                    edge_chars.setdefault((sid, id(t)), set()).add(char)

    for (src, dst), chars in edge_chars.items():
        if EPSILON in chars:
            lines.append(f"  n{src} -> n{dst} [label=\"ε\", style=dashed, color=\"#d6d3d1\", fontcolor=\"#a8a29e\"];")
            chars = chars - {EPSILON}
        if chars:
            lines.append(f"  n{src} -> n{dst} [label=\"{_dot_escape(char_set_label(chars))}\","
                         " color=\"#44403c\", fontcolor=\"#44403c\"];")

    if total > len(order):
        lines.append(_truncation_note(len(order), total))
    lines.append("}")
    return "\n".join(lines)


def _truncation_note(shown: int, total: int) -> str:
    return (f"  __legend [shape=note, style=filled, fillcolor=\"#fef3c7\", color=\"#b45309\","
            f" fontcolor=\"#92400e\", fontsize=8, label=\"Showing first {shown} of {total} states (BFS)\"];")


def _dfa_graph(dfa, labels, max_states, hide_trap, highlight_state_id=None, name="DFA") -> str:
    skip = (lambda s: isinstance(s, DFA_Trap_State)) if hide_trap else (lambda s: False)
    all_states = _bfs(dfa.initial_State, _dfa_successors, skip=skip)
    order = all_states[:max_states]
    states = {id(s): s for s in order}

    lines = [f"digraph {name} {{", *_GRAPH_HEADER,
             "  graph [pad=\"0.3\", ranksep=\"0.7\", nodesep=\"0.4\"];",
             f"  __start -> n{id(dfa.initial_State)} [color=\"#b45309\", penwidth=1.5];"]

    for sid, s in states.items():
        lbl = labels.get(sid, "?")
        hi = highlight_state_id is not None and sid == highlight_state_id
        merged = getattr(s, "merged", 1)
        tooltip = f", tooltip=\"merges {merged} subset-construction states\"" if merged > 1 else ""
        if isinstance(s, DFA_Trap_State):
            lines.append(f"  n{sid} [label=\"trap\", fillcolor=\"#fee2e2\", color=\"#ef4444\", fontcolor=\"#991b1b\"{tooltip}];")
        elif isinstance(s, DFA_Accept_State):
            fill, color, fontc, pw = ("#fef3c7", "#b45309", "#92400e", "2.5") if hi else ("#f0fdf4", "#16a34a", "#166534", "1.5")
            lines.append(f"  n{sid} [shape=doublecircle, label=\"{lbl}\\n{_dot_escape(s.token)}\", fillcolor=\"{fill}\","
                         f" color=\"{color}\", fontcolor=\"{fontc}\", fontsize=8, penwidth={pw}{tooltip}];")
        else:
            fill, color, fontc, pw = ("#fef3c7", "#b45309", "#92400e", "2.5") if hi else ("#fafaf9", "#78716c", "#57534e", "1.2")
            lines.append(f"  n{sid} [label=\"{lbl}\", fillcolor=\"{fill}\", color=\"{color}\","
                         f" fontcolor=\"{fontc}\", penwidth={pw}{tooltip}];")

    edge_chars: dict[tuple[int, int], set[str]] = {}
    for sid, s in states.items():
        for char, target in s.transitions.items():
            if id(target) in states:
                edge_chars.setdefault((sid, id(target)), set()).add(char)

    for (src, dst), chars in edge_chars.items():
        label = _dot_escape(char_set_label(chars))
        if highlight_state_id is not None and src == highlight_state_id:
            lines.append(f"  n{src} -> n{dst} [label=\"{label}\", color=\"#b45309\", fontcolor=\"#92400e\", penwidth=1.5];")
        else:
            lines.append(f"  n{src} -> n{dst} [label=\"{label}\"];")

    if len(all_states) > len(order):
        lines.append(_truncation_note(len(order), len(all_states)))
    lines.append("}")
    return "\n".join(lines)


def dfa_dot(max_states: int = 100, hide_trap: bool = True, highlight_state_id: int | None = None,
            which: str = "min") -> str:
    """DOT graph for the minimized ('min') or subset-construction ('raw') DFA."""
    if _state["dfa"] is None:
        return "digraph G { label=\"Build the DFA first.\" }"
    key = "raw" if which == "raw" else "min"
    dfa = _state["dfa"] if key == "raw" else _state["min_dfa"]
    return _dfa_graph(dfa, _state["labels"][key], max_states, hide_trap, highlight_state_id)


# ---------------------------------------------------------------------------
# Step-by-step scanner
# ---------------------------------------------------------------------------

class _Stepper:
    def __init__(self, dfa, source):
        self.dfa = dfa
        self.source = source
        self.pos = 0
        self.inner_i = 0
        self.line = 1
        self.col = 1
        self.tokens = []

        self.current_state = dfa.initial_State
        self.last_accept_state = None
        self.last_accept_pos = None
        self.last_accept_token = None

        self.error_message = None
        self.last_event = "Scanner initialized."
        self.step_count = 0

        self._skip_whitespace()

    def _skip_whitespace(self):
        while self.pos < len(self.source) and self.source[self.pos] in WHITESPACE:
            if self.source[self.pos] == '\n':
                self.line += 1
                self.col = 1
            else:
                self.col += 1
            self.pos += 1

    def done(self):
        return self.error_message is not None or self.pos >= len(self.source)

    def state_json(self):
        labels = _state["labels"].get("min", {})
        return json.dumps({
            "pos": self.pos,
            "line": self.line,
            "col": self.col,
            "inner_i": self.inner_i,
            "last_accept_pos": self.last_accept_pos,
            "last_accept_token": self.last_accept_token,
            "current_state_id": id(self.current_state) if self.current_state else None,
            "current_state_label": labels.get(id(self.current_state)),
            "tokens": _tokens_json(self.tokens),
            "last_event": self.last_event,
            "error": self.error_message,
            "step_count": self.step_count,
            "source_len": len(self.source),
        })

    def step(self):
        if self.done():
            self.last_event = "Completed."
            return

        self.step_count += 1
        cursor = self.pos + self.inner_i

        if cursor >= len(self.source):
            self._handle_trap_or_eof(eof=True)
            return

        char = self.source[cursor]
        next_state = self.dfa.δ(self.current_state, char)
        shown = repr(char)

        if isinstance(next_state, DFA_Trap_State):
            self.current_state = next_state
            self._handle_trap_or_eof(eof=False)
        else:
            self.current_state = next_state
            if isinstance(next_state, DFA_Accept_State):
                self.last_accept_state = next_state
                self.last_accept_pos = cursor
                self.last_accept_token = next_state.token
                self.last_event = f"Read {shown} -> accepting ({self.last_accept_token})"
            else:
                self.last_event = f"Read {shown} -> keep going"
            self.inner_i += 1

    def _handle_trap_or_eof(self, eof):
        if self.last_accept_state is not None:
            lexeme = self.source[self.pos: self.last_accept_pos + 1]
            self.tokens.append((lexeme, self.last_accept_token, self.line, self.col))
            self.line, self.col = advance_position(lexeme, self.line, self.col)
            reason = "End of input" if eof else "Trap state"
            self.last_event = f"{reason}: emit {self.last_accept_token} {lexeme!r} (longest match)."

            self.pos = self.last_accept_pos + 1
            self.inner_i = 0
            self.current_state = self.dfa.initial_State
            self.last_accept_state = None
            self.last_accept_pos = None
            self.last_accept_token = None
            self._skip_whitespace()
        else:
            end = self.pos + self.inner_i
            self.error_message = lex_error(self.source, self.pos, end, self.line, self.col, eof)
            self.last_event = f"Error: {self.error_message}"

    def run_to_end(self):
        # Terminates: every step either consumes a character or emits a token of
        # length >= 1, or stops on an error.
        while not self.done():
            self.step()

    def run_to_next_token(self):
        start_tokens = len(self.tokens)
        while not self.done() and len(self.tokens) == start_tokens:
            self.step()


def step_init(source: str) -> str:
    global _stepper
    if _state["min_dfa"] is None:
        return json.dumps({"ok": False, "error": "DFA not built yet."})
    _stepper = _Stepper(_state["min_dfa"], source)
    return _stepper.state_json()


def step_advance() -> str:
    if _stepper is None:
        return json.dumps({"error": "Stepper not initialized."})
    _stepper.step()
    return _stepper.state_json()


def step_run_to_end() -> str:
    if _stepper is None:
        return json.dumps({"error": "Stepper not initialized."})
    _stepper.run_to_end()
    return _stepper.state_json()


def step_run_to_next_token() -> str:
    if _stepper is None:
        return json.dumps({"error": "Stepper not initialized."})
    _stepper.run_to_next_token()
    return _stepper.state_json()


def step_reset(source: str) -> str:
    return step_init(source)


def step_trace_dot(source: str) -> str:
    """The path the scanner takes through the minimized DFA, one node per step."""
    if _state["min_dfa"] is None:
        return ""
    try:
        labels = _state["labels"]["min"]
        initial = _state["min_dfa"].initial_State
        stepper = _Stepper(_state["min_dfa"], source)

        def node_attrs(st):
            if st is None or isinstance(st, DFA_Trap_State):
                return "trap", "#fee2e2", "#ef4444", "circle"
            lbl = labels.get(id(st), "?")
            if isinstance(st, DFA_Accept_State):
                return f"{lbl}\\n{_dot_escape(st.token)}", "#dcfce7", "#22c55e", "doublecircle"
            if st is initial:
                return f"{lbl}\\nstart", "#f5f5f4", "#78716c", "circle"
            return lbl, "#f5f5f4", "#78716c", "circle"

        nodes, edges = [], []
        step_idx = 0
        lbl, bg, fg, shape = node_attrs(stepper.current_state)
        nodes.append(f'  step_{step_idx} [label="{lbl}", shape="{shape}", fillcolor="{bg}", color="{fg}"];')

        MAX_STEPS = 120
        while step_idx < MAX_STEPS and not stepper.done():
            cursor = stepper.pos + stepper.inner_i
            char = source[cursor] if cursor < len(source) else "EOF"
            char_lbl = "EOF" if char == "EOF" else _dot_escape(_char_label(char))
            stepper.step()
            step_idx += 1
            lbl, bg, fg, shape = node_attrs(stepper.current_state)
            nodes.append(f'  step_{step_idx} [label="{lbl}", shape="{shape}", fillcolor="{bg}", color="{fg}"];')
            edges.append(f'  step_{step_idx - 1} -> step_{step_idx} [label=" {char_lbl} "];')

        if step_idx >= MAX_STEPS and not stepper.done():
            nodes.append('  step_limit [label="Graph truncated\\n(input too long)", shape="rect", fillcolor="#fef08a", color="#ca8a04"];')
            edges.append(f'  step_{step_idx} -> step_limit [style="dashed"];')

        return "\n".join([
            "digraph Trace {",
            "  rankdir=LR;",
            "  node [fontname=\"monospace\", fontsize=10, style=filled];",
            "  edge [fontname=\"monospace\", fontsize=10];",
            *nodes, *edges, "}",
        ])
    except Exception as e:  # noqa: BLE001
        err_msg = _dot_escape(str(e))
        return f'digraph Trace {{ node [shape=rect, fillcolor="#fee2e2", color="#ef4444", style=filled]; Error [label="Python error:\\n{err_msg}"]; }}'


# ---------------------------------------------------------------------------
# Pushdown automaton for nested variations
# ---------------------------------------------------------------------------

def pda_check(source: str, open_token: str = "VAR_OPEN", close_token: str = "VAR_CLOSE") -> str:
    if _state["min_dfa"] is None:
        return json.dumps({"ok": False, "error": "DFA not built yet."})
    missing = [t for t in (open_token, close_token) if t not in _state["token_order"]]
    if missing:
        return json.dumps({"ok": False, "error": f"The token spec has no {', '.join(missing)} token."})
    tokens, lex_err = tokenize(source, _state["min_dfa"])
    result = pda_mod.run_pda(tokens, open_token, close_token)
    profile = result["depth_profile"]
    if len(profile) > 2000:  # downsample for the chart, keeping peaks
        step = len(profile) / 2000
        result["depth_profile"] = [
            max(profile[int(i * step):max(int((i + 1) * step), int(i * step) + 1)]) for i in range(2000)
        ]
    result.update({"ok": True, "lex_error": lex_err})
    return json.dumps(result)


def depth_experiment(max_depth: int = 6) -> str:
    return json.dumps(pda_mod.depth_experiment(max_depth))


def bounded_dfa_dot(depth: int = 3) -> str:
    _, mdfa = pda_mod.bounded_paren_dfa(depth)
    return _dfa_graph(mdfa, _bfs_labels(mdfa), 50, hide_trap=False, name="Bounded")
