"""epsilon-NFA -> DFA (subset construction), DFA minimization, and the maximal-munch scanner."""
from collections import deque

from regex_to_NFA import NFA, State, accept_State, epsilonClosure, EPSILON, OTHER, UNIVERSE


class DFA_State():
    def __init__(self, nfa_states: frozenset):
        self.nfa_states = nfa_states
        self.transitions: dict[str, DFA_State] = {}

    def add_transition(self, char, target_state):
        self.transitions[char] = target_state


class DFA_Accept_State(DFA_State):
    def __init__(self, nfa_states, token: str):
        super().__init__(nfa_states)
        self.token = token


class DFA_Trap_State(DFA_State):
    def __init__(self, nfa_states=frozenset()):
        super().__init__(nfa_states)


class DFA:
    """Represents a DFA with Formal description (Q, Σ, δ, q0, F)."""

    def __init__(self, initial_State: DFA_State, accept_states: set[DFA_Accept_State], alphabet: set,
                 Q: set[DFA_State | DFA_Accept_State | DFA_Trap_State], trap: DFA_Trap_State | None = None):
        self.alphabet = alphabet
        self.initial_State = initial_State
        self.accept_States = accept_states
        self.Q = Q
        self.trap = trap if trap is not None else DFA_Trap_State()

    def δ(self, state: DFA_State, char: str) -> DFA_State:
        # Characters outside the finite universe (accents, emoji, control codes) all
        # behave like the single symbol OTHER. A character inside the universe that no
        # transition mentions simply has no transition: it goes to the trap.
        if char not in self.alphabet and char not in UNIVERSE:
            char = OTHER
        target = state.transitions.get(char)
        return target if target is not None else self.trap


def NFA_to_DFA(nfa: NFA, token_list: list[str]) -> DFA:
    """Subset construction.

    Each DFA state is the epsilon-closure of a set of NFA states. When a set contains
    accept states for several tokens, the one listed first in `token_list` wins.
    Only symbols that actually leave the current set are explored; every missing
    transition is then pointed at one explicit trap state so δ is total.
    """
    priority = {token: i for i, token in enumerate(token_list)}
    closure_cache: dict[State, frozenset] = {}

    def eclose(states) -> frozenset:
        result: set[State] = set()
        for s in states:
            c = closure_cache.get(s)
            if c is None:
                c = closure_cache[s] = frozenset(epsilonClosure(s))
            result |= c
        return frozenset(result)

    accept_states: set[DFA_Accept_State] = set()

    def make_state(subset: frozenset) -> DFA_State:
        tokens = [s.token for s in subset if type(s) is accept_State]
        if tokens:
            best = min(tokens, key=lambda t: priority.get(t, len(priority)))
            st = DFA_Accept_State(subset, best)
            accept_states.add(st)
            return st
        return DFA_State(subset)

    start = eclose([nfa.initial_State])
    initial_state = make_state(start)
    seen: dict[frozenset, DFA_State] = {start: initial_state}
    queue = deque([start])

    while queue:
        subset = queue.popleft()
        current = seen[subset]
        moves: dict[str, set[State]] = {}
        for s in subset:
            for symbol, targets in s.transitions.items():
                if symbol != EPSILON:
                    moves.setdefault(symbol, set()).update(targets)
        for symbol, targets in moves.items():
            target_set = eclose(targets)
            target = seen.get(target_set)
            if target is None:
                target = seen[target_set] = make_state(target_set)
                queue.append(target_set)
            current.add_transition(symbol, target)

    Q: set[DFA_State] = set(seen.values())
    trap = DFA_Trap_State()
    needs_trap = False
    for st in Q:
        for symbol in nfa.alphabet:
            if symbol not in st.transitions:
                st.transitions[symbol] = trap
                needs_trap = True
    for symbol in nfa.alphabet:
        trap.transitions[symbol] = trap
    if needs_trap:
        Q.add(trap)

    return DFA(initial_state, accept_states, set(nfa.alphabet), Q, trap)


def minimize_DFA(dfa: DFA) -> DFA:
    """Moore's partition refinement.

    Start with one block per accepted token, one for non-accepting states and one for
    the trap, then keep splitting blocks whose members disagree on which block some
    symbol leads to. Merging states with the same token label preserves maximal munch
    *and* priority, so the minimized DFA scans identically.
    """
    states = list(dfa.Q)
    if dfa.trap not in dfa.Q:
        states.append(dfa.trap)
    symbols = sorted(dfa.alphabet)

    def initial_key(s):
        if isinstance(s, DFA_Trap_State):
            return ('trap',)
        if isinstance(s, DFA_Accept_State):
            return ('accept', s.token)
        return ('plain',)

    keys: dict[tuple, int] = {}
    block = {s: keys.setdefault(initial_key(s), len(keys)) for s in states}
    count = len(keys)
    while True:
        signatures: dict[tuple, int] = {}
        new_block = {}
        for s in states:
            sig = (block[s],) + tuple(block[dfa.δ(s, a)] for a in symbols)
            new_block[s] = signatures.setdefault(sig, len(signatures))
        block = new_block
        if len(signatures) == count:
            break
        count = len(signatures)

    members: dict[int, list[DFA_State]] = {}
    for s in states:
        members.setdefault(block[s], []).append(s)

    new_states: dict[int, DFA_State] = {}
    new_trap = None
    accept: set[DFA_Accept_State] = set()
    for b, group in members.items():
        nfa_union = frozenset().union(*(g.nfa_states for g in group))
        rep = group[0]
        if any(isinstance(g, DFA_Trap_State) for g in group):
            st = new_trap = DFA_Trap_State(nfa_union)
        elif isinstance(rep, DFA_Accept_State):
            st = DFA_Accept_State(nfa_union, rep.token)
            accept.add(st)
        else:
            st = DFA_State(nfa_union)
        st.merged = len(group)
        new_states[b] = st

    for b, group in members.items():
        rep = group[0]
        for a in symbols:
            new_states[b].transitions[a] = new_states[block[dfa.δ(rep, a)]]

    Q = set(new_states.values())
    # Keep the trap out of Q when the original DFA never needed one.
    if dfa.trap not in dfa.Q and new_trap is not None and new_trap.merged == 1:
        Q.discard(new_trap)
    return DFA(new_states[block[dfa.initial_State]], accept, set(dfa.alphabet), Q,
               new_trap if new_trap is not None else DFA_Trap_State())


def dfa_accepts(dfa: DFA, text: str) -> str | None:
    """Whole-string membership: the token name if `text` is accepted, else None."""
    state = dfa.initial_State
    for ch in text:
        state = dfa.δ(state, ch)
        if isinstance(state, DFA_Trap_State):
            return None
    return state.token if isinstance(state, DFA_Accept_State) else None


WHITESPACE = ' \t\n\r﻿'


def lex_error(source: str, pos: int, end: int, line: int, col: int, eof: bool) -> str:
    """Error message for a failed match that started at `pos` and got stuck at `end`."""
    snippet = source[pos:min(end + 1, pos + 24)]
    if eof:
        return f"Unexpected end of input after {snippet!r} at line {line}, col {col}"
    return f"No token matches {snippet!r} at line {line}, col {col}"


def advance_position(lexeme: str, line: int, col: int) -> tuple[int, int]:
    newlines = lexeme.count('\n')
    if newlines:
        return line + newlines, len(lexeme) - lexeme.rfind('\n')
    return line, col + len(lexeme)


def tokenize(source: str, dfa: DFA):
    """Maximal-munch scan of the whole input.

    Returns (tokens, error) where tokens is a list of (lexeme, token, line, col) and
    error is None or a message for the first position where no token matches.
    Whitespace between tokens is skipped.
    """
    tokens = []
    pos, line, col = 0, 1, 1
    n = len(source)
    initial, trap_type, accept_type = dfa.initial_State, DFA_Trap_State, DFA_Accept_State
    delta = dfa.δ
    while pos < n:
        ch = source[pos]
        if ch in WHITESPACE:
            if ch == '\n':
                line, col = line + 1, 1
            else:
                col += 1
            pos += 1
            continue

        state = initial
        last_accept_pos = -1
        last_token = None
        i = pos
        while i < n:
            state = delta(state, source[i])
            if type(state) is trap_type:
                break
            if type(state) is accept_type:
                last_accept_pos = i
                last_token = state.token
            i += 1

        if last_accept_pos < 0:
            return tokens, lex_error(source, pos, i, line, col, eof=i >= n)

        lexeme = source[pos:last_accept_pos + 1]
        tokens.append((lexeme, last_token, line, col))
        line, col = advance_position(lexeme, line, col)
        pos = last_accept_pos + 1
    return tokens, None
