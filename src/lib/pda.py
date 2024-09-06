"""Why nested variations need a stack.

PGN lets a variation contain variations: 1. e4 (1. d4 (1. c4) d5) e5.
The set of well-nested strings is the Dyck language, which is context-free but not
regular. Two pieces here make that concrete:

1. `run_pda` is a deterministic pushdown automaton over the *token stream* produced by
   the DFA scanner. It pushes on VAR_OPEN, pops on VAR_CLOSE, and accepts when the
   stack is back to its bottom marker. It handles any depth.

2. `depth_experiment` builds, with this project's own regex -> NFA -> DFA pipeline,
   the best possible DFA for "parentheses nested at most d deep" and shows that it
   needs d + 2 states and still rejects depth d + 1. By Myhill-Nerode the prefixes
   "(", "((", "(((", ... are pairwise distinguishable, so no finite automaton covers
   every depth.
"""
from regex_to_NFA import NFA_Builder
from NFA_to_DFA import NFA_to_DFA, minimize_DFA, dfa_accepts

BOTTOM = "Z0"
FRAME = "V"

PDA_DEFINITION = {
    "states": ["q (reading)", "q_acc", "q_rej"],
    "stack_alphabet": [BOTTOM, FRAME],
    "transitions": [
        "δ(q, VAR_OPEN,  X)  = (q, V X)      push a frame",
        "δ(q, VAR_CLOSE, V)  = (q, ε)        pop a frame",
        "δ(q, VAR_CLOSE, Z0) = q_rej         ')' with nothing open",
        "δ(q, other,     X)  = (q, X)        stack untouched",
        "δ(q, end,       Z0) = q_acc         accept on empty stack",
        "δ(q, end,       V)  = q_rej         a variation never closed",
    ],
}


def run_pda(tokens, open_token="VAR_OPEN", close_token="VAR_CLOSE", trace_limit=500):
    """Run the variation-nesting PDA over scanner tokens (lexeme, token, line, col)."""
    stack = [BOTTOM]
    open_positions: list[tuple[int, int]] = []
    trace = []
    depth_profile = []
    max_depth = 0
    variations = 0
    error = None

    for idx, (lexeme, token, line, col) in enumerate(tokens):
        if token == open_token:
            stack.append(FRAME)
            open_positions.append((line, col))
            variations += 1
            action = "push V"
        elif token == close_token:
            if stack[-1] == BOTTOM:
                error = f"')' at line {line}, col {col} closes no open variation"
                action = "reject: pop on Z0"
            else:
                stack.pop()
                open_positions.pop()
                action = "pop V"
        else:
            action = ""
        depth = len(stack) - 1
        max_depth = max(max_depth, depth)
        depth_profile.append(depth)
        if len(trace) < trace_limit and (action or idx < 40):
            trace.append({
                "index": idx, "lexeme": lexeme, "token": token, "line": line, "col": col,
                "action": action or "no-op", "depth": depth,
                "stack": " ".join(stack[:1] + ([f"V×{depth}"] if depth > 6 else stack[1:])),
            })
        if error:
            break

    if error is None and len(stack) > 1:
        line, col = open_positions[-1]
        error = f"{len(stack) - 1} variation(s) never closed; innermost opened at line {line}, col {col}"

    return {
        "accepted": error is None,
        "error": error,
        "max_depth": max_depth,
        "variations": variations,
        "tokens_read": len(depth_profile),
        "depth_profile": depth_profile,
        "trace": trace,
        "definition": PDA_DEFINITION,
    }


def nested(depth: int) -> str:
    """'x' wrapped in `depth` pairs of parentheses."""
    return "(" * depth + "x" + ")" * depth


def bounded_paren_regex(depth: int) -> str:
    """Regex over {x, (, )} for balanced strings nested at most `depth` deep."""
    regex = "x*"
    for _ in range(depth):
        regex = f"(x|\\({regex}\\))*"
    return regex


def bounded_paren_dfa(depth: int):
    nfa = NFA_Builder(bounded_paren_regex(depth), "BALANCED")
    dfa = NFA_to_DFA(nfa, ["BALANCED"])
    return dfa, minimize_DFA(dfa)


def pda_accepts_parens(text: str) -> bool:
    tokens = [(c, {"(": "VAR_OPEN", ")": "VAR_CLOSE"}.get(c, "X"), 1, i + 1) for i, c in enumerate(text)]
    return run_pda(tokens, trace_limit=0)["accepted"]


def depth_experiment(max_depth: int = 6):
    rows = []
    for d in range(1, max_depth + 1):
        dfa, mdfa = bounded_paren_dfa(d)
        rows.append({
            "depth": d,
            "regex": bounded_paren_regex(d),
            "dfa_states": len(dfa.Q),
            "min_states": len(mdfa.Q),
            "accepts_depth_d": dfa_accepts(mdfa, nested(d)) is not None,
            "accepts_depth_d_plus_1": dfa_accepts(mdfa, nested(d + 1)) is not None,
            "pda_accepts_depth_d_plus_1": pda_accepts_parens(nested(d + 1)),
        })
    return rows
