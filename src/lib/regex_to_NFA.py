"""Regular expressions -> epsilon-NFA (Thompson's construction).

Pipeline for one token:
    regex string --tokenize_regex--> items (literal sets + operators)
                 --insert concat / validate / shunting-yard--> postfix
                 --Thompson's construction--> NFA

Supported syntax
    ab        concatenation          a|b     union
    a*  a+  a?                       ( )     grouping
    [a-h] [KQRBN] [^}]               character classes (ranges, lists, negation)
    .                                any character except newline
    \\d \\w \\s                          digit, word character, whitespace
    \\n \\t \\r                          newline, tab, carriage return
    \\X                               any other escaped character is literal X

A character class becomes ONE NFA fragment with one labelled edge per character,
not a chain of unions, which keeps both the NFA and the subset construction small.
"""

EPSILON = 'Ɛ'
# Stands for "any character that no regex mentions explicitly" (e.g. non-ASCII text
# inside a PGN comment). Negated classes and '.' include it; the scanner maps
# unknown input characters to it.
OTHER = ''

# The finite universe used to complement negated classes and '.'.
PRINTABLE = frozenset(chr(c) for c in range(32, 127))
UNIVERSE = PRINTABLE | {'\t', '\n', '\r', OTHER}

DIGITS = frozenset('0123456789')
WORD = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')
SPACE = frozenset(' \t\n\r')

META_CHARS = {'|', '(', ')', '*', '+', '?', '.'}   # operators inside postfix output
UNARY = {'*', '+', '?'}
PRECEDENCE = {'*': 3, '+': 3, '?': 3, '.': 2, '|': 1}

_SIMPLE_ESCAPES = {'n': '\n', 't': '\t', 'r': '\r'}
_CLASS_ESCAPES = {'d': DIGITS, 'w': WORD, 's': SPACE}


class RegexError(ValueError):
    """A malformed regular expression, with the 0-based position of the problem."""

    def __init__(self, message: str, position: int | None = None):
        self.position = position
        where = f" at position {position}" if position is not None else ""
        super().__init__(f"{message}{where}")


class State:
    """Represents a single state in an NFA with a transition table."""
    def __init__(self):
        self.transitions: dict[str, set[State]] = {}

    def add_transition(self, char, target_state):
        """Adds a transition on the given character to the target state."""
        if char not in self.transitions:
            self.transitions[char] = set()
        self.transitions[char].add(target_state)


class accept_State(State):
    """An accepting state that carries the matched token name."""
    def __init__(self, token: str):
        super().__init__()
        self.token = token


class NFA:
    """Represents an NFA with Formal description."""
    def __init__(self, initial_State: State, accept_states: set[accept_State], alphabet: set, Q: set[State | accept_State]):
        self.alphabet = alphabet
        self.initial_State = initial_State
        self.accept_States = accept_states
        self.Q = Q

    def δ(self, state: State, char: str) -> set[State]:
        return state.transitions.get(char, set())


# ---------------------------------------------------------------------------
# Regex front end
# ---------------------------------------------------------------------------

def _read_escape(regex: str, i: int, in_class: bool):
    """Parse the escape starting at regex[i] == '\\'. Returns (charset, next_index)."""
    if i + 1 >= len(regex):
        raise RegexError("Trailing backslash", i)
    c = regex[i + 1]
    if c in _SIMPLE_ESCAPES:
        return frozenset(_SIMPLE_ESCAPES[c]), i + 2
    if c in _CLASS_ESCAPES:
        return _CLASS_ESCAPES[c], i + 2
    return frozenset(c), i + 2


def _read_class(regex: str, i: int):
    """Parse a bracket class starting at regex[i] == '['. Returns (charset, next_index)."""
    start = i
    i += 1
    negate = i < len(regex) and regex[i] == '^'
    if negate:
        i += 1
    chars: set[str] = set()
    first = True
    while True:
        if i >= len(regex):
            raise RegexError("Unterminated character class", start)
        c = regex[i]
        if c == ']' and not first:
            i += 1
            break
        first = False
        if c == '\\':
            item, i = _read_escape(regex, i, in_class=True)
        else:
            item, i = frozenset(c), i + 1
        # Range a-z: only when both ends are single characters and '-' is not last.
        if (len(item) == 1 and i + 1 < len(regex) and regex[i] == '-' and regex[i + 1] != ']'):
            lo = next(iter(item))
            if regex[i + 1] == '\\':
                hi_set, j = _read_escape(regex, i + 1, in_class=True)
            else:
                hi_set, j = frozenset(regex[i + 1]), i + 2
            if len(hi_set) != 1:
                raise RegexError("Invalid range end in character class", i + 1)
            hi = next(iter(hi_set))
            if ord(lo) > ord(hi):
                raise RegexError(f"Invalid range {lo}-{hi} in character class", i - 1)
            chars.update(chr(x) for x in range(ord(lo), ord(hi) + 1))
            i = j
        else:
            chars.update(item)
    if negate:
        chars = UNIVERSE - chars
    if not chars:
        raise RegexError("Empty character class", start)
    return frozenset(chars), i


def tokenize_regex(regex: str) -> list[tuple[str, object, int]]:
    """Split a regex into ('set', frozenset, pos) operands and ('op', char, pos) operators."""
    items: list[tuple[str, object, int]] = []
    i = 0
    while i < len(regex):
        c = regex[i]
        if c == EPSILON or c == OTHER:
            raise RegexError(f"Reserved character {c!r}", i)
        if c == '\\':
            chars, j = _read_escape(regex, i, in_class=False)
            items.append(('set', chars, i))
            i = j
        elif c == '[':
            chars, j = _read_class(regex, i)
            items.append(('set', chars, i))
            i = j
        elif c == '.':
            items.append(('set', UNIVERSE - {'\n'}, i))
            i += 1
        elif c in '|()*+?':
            items.append(('op', c, i))
            i += 1
        elif c == ']':
            raise RegexError("Unmatched ']' (escape it as \\])", i)
        else:
            items.append(('set', frozenset(c), i))
            i += 1
    return items


def _validate(items, regex: str):
    """Reject the malformed shapes that would otherwise crash Thompson's construction."""
    if not items:
        raise RegexError("Empty regular expression")
    depth = 0
    prev = None  # kind of the previous item: 'operand', '(', '|', or None at start
    for kind, val, pos in items:
        if kind == 'set':
            prev = 'operand'
        elif val == '(':
            depth += 1
            prev = '('
        elif val == ')':
            if depth == 0:
                raise RegexError("Unmatched ')'", pos)
            if prev == '(':
                raise RegexError("Empty group '()'", pos)
            if prev == '|':
                raise RegexError("Empty alternative before ')'", pos)
            depth -= 1
            prev = 'operand'
        elif val == '|':
            if prev in (None, '(', '|'):
                raise RegexError("Empty alternative before '|'", pos)
            prev = '|'
        else:  # unary operator
            if prev != 'operand':
                raise RegexError(f"Nothing to repeat before '{val}'", pos)
            prev = 'operand'
    if depth:
        raise RegexError("Unclosed '('", regex.rfind('('))
    if prev == '|':
        raise RegexError("Empty alternative at end of expression", len(regex))


def _operand_symbol(chars: frozenset):
    """Postfix representation of an operand: 'a', '\\+' for metacharacters, or a frozenset."""
    if len(chars) == 1:
        c = next(iter(chars))
        return '\\' + c if (c in META_CHARS or c == '\\') else c
    return chars


def regex_to_postfix(regex: str) -> list:
    """Validate the regex, insert explicit concatenation ('.'), and run the shunting-yard
    algorithm. Operands come out as single characters, escaped metacharacters ('\\*'),
    or frozensets for character classes."""
    items = tokenize_regex(regex)
    _validate(items, regex)

    # Explicit concatenation between "something that ends an operand" and
    # "something that starts one".
    with_concat: list[tuple[str, object, int]] = []
    for idx, item in enumerate(items):
        if idx:
            pk, pv, _ = items[idx - 1]
            k, v, pos = item
            left_ends = pk == 'set' or pv == ')' or pv in UNARY
            right_starts = k == 'set' or v == '('
            if left_ends and right_starts:
                with_concat.append(('op', '.', pos))
        with_concat.append(item)

    output: list = []
    stack: list[str] = []
    for kind, val, _ in with_concat:
        if kind == 'set':
            output.append(_operand_symbol(val))
        elif val == '(':
            stack.append(val)
        elif val == ')':
            while stack[-1] != '(':
                output.append(stack.pop())
            stack.pop()
        else:
            while stack and stack[-1] != '(' and PRECEDENCE[val] <= PRECEDENCE[stack[-1]]:
                output.append(stack.pop())
            stack.append(val)
    while stack:
        output.append(stack.pop())
    return output


# ---------------------------------------------------------------------------
# Thompson's construction
# ---------------------------------------------------------------------------

def simpleNFA(chars, token: str):
    """Builds a 2-state NFA that matches one character from `chars` (a str or a set)."""

    initial_State = State()
    accept_state = accept_State(token)
    chars = frozenset(chars)
    for c in chars:
        initial_State.transitions[c] = {accept_state}
    return NFA(initial_State, {accept_state}, set(chars), {initial_State, accept_state})


def concat_NFAs(NFA1: NFA, NFA2: NFA):
    """Implements concatenation — connects NFA1 and NFA2 in sequence via epsilon-transition."""

    initial_state = NFA1.initial_State
    accept_states = NFA2.accept_States

    nfa1_accept = NFA1.accept_States.pop()
    # demote accept_State for NFA1
    nfa1_accept.__class__ = State
    del nfa1_accept.token
    # epsilon transition from acceptState of NFA1 to InitialState NFA2
    nfa1_accept.add_transition(EPSILON, NFA2.initial_State)

    return NFA(initial_state, accept_states, NFA1.alphabet.union(NFA2.alphabet), NFA1.Q.union(NFA2.Q).union({initial_state}))


def union_NFAs(NFA1: NFA, NFA2: NFA):
    """Implements '|' — matches either nfa1's or nfa2's pattern."""

    initial_state = State()

    nfa1_acceptstate = NFA1.accept_States.pop()
    nfa2_acceptstate = NFA2.accept_States.pop()

    # create 1 accept with either the nfa1 or nfa2 accept state token
    accept_state = accept_State(nfa1_acceptstate.token)

    # demote both accept states
    nfa1_acceptstate.__class__ = State
    del nfa1_acceptstate.token
    nfa2_acceptstate.__class__ = State
    del nfa2_acceptstate.token

    nfa1_acceptstate.add_transition(EPSILON, accept_state)
    nfa2_acceptstate.add_transition(EPSILON, accept_state)

    initial_state.add_transition(EPSILON, NFA1.initial_State)
    initial_state.add_transition(EPSILON, NFA2.initial_State)
    return NFA(initial_state, {accept_state}, NFA1.alphabet.union(NFA2.alphabet), NFA1.Q.union(NFA2.Q).union({initial_state, accept_state}))


def kleene_NFA(nfa: NFA):
    """Implements '*' (Kleene star) — matches zero or more occurrences."""

    initial_state = State()

    old_acceptstate = nfa.accept_States.pop()
    new_accept_state = accept_State(old_acceptstate.token)

    old_acceptstate.__class__ = State
    del old_acceptstate.token

    initial_state.add_transition(EPSILON, nfa.initial_State)
    initial_state.add_transition(EPSILON, new_accept_state)
    new_accept_state.add_transition(EPSILON, initial_state)
    old_acceptstate.add_transition(EPSILON, new_accept_state)

    return NFA(initial_state, {new_accept_state}, nfa.alphabet, nfa.Q.union({initial_state, new_accept_state}))


def closure_NFA(nfa: NFA):
    """Implements '+' (positive closure) — matches one or more occurrences.

    Uses a fresh start and accept state. Looping straight back into the operand's
    own start state is only safe when nothing else can enter or skip from it; the
    fresh states make that true by construction.
    """
    initial_state = State()
    old_accept_state = nfa.accept_States.pop()
    new_accept_state = accept_State(old_accept_state.token)

    old_accept_state.__class__ = State
    del old_accept_state.token

    initial_state.add_transition(EPSILON, nfa.initial_State)
    old_accept_state.add_transition(EPSILON, nfa.initial_State)   # repeat
    old_accept_state.add_transition(EPSILON, new_accept_state)    # or stop

    return NFA(initial_state, {new_accept_state}, nfa.alphabet, nfa.Q.union({initial_state, new_accept_state}))


def optionalNFA(nfa: NFA):
    """Implements '?' — matches zero or one occurrence of the NFA's pattern.

    The skip edge must start at a FRESH state. Adding it to the operand's own start
    state is wrong when that state can be re-entered: in (.*c)? the start of .* is
    revisited after every character, so a skip from there would accept "a".
    """
    initial_state = State()
    old_accept_state = nfa.accept_States.pop()
    new_accept_state = accept_State(old_accept_state.token)

    initial_state.add_transition(EPSILON, nfa.initial_State)   # take the pattern once
    initial_state.add_transition(EPSILON, new_accept_state)    # or skip it
    old_accept_state.add_transition(EPSILON, new_accept_state)

    old_accept_state.__class__ = State
    del old_accept_state.token

    return NFA(initial_state, {new_accept_state}, nfa.alphabet, nfa.Q.union({initial_state, new_accept_state}))


def NFA_Builder(regex: str, token: str) -> NFA:
    """Builds an epsilon-NFA from a regex string using postfix conversion.

    Args:
        regex: The regular expression string (see module docstring for the syntax).
        token: The token name to assign to the accept state.
    Returns:
        An NFA object recognizing the given regex.
    Raises:
        RegexError: if the regex is malformed.
    """
    postfix_regex = regex_to_postfix(regex)
    buffer: list[NFA] = []
    unioperators = {"*": kleene_NFA, "+": closure_NFA, "?": optionalNFA}
    bioperators = {".": concat_NFAs, "|": union_NFAs}
    for c in postfix_regex:
        if isinstance(c, frozenset):
            buffer.append(simpleNFA(c, token))
        elif c.startswith('\\'):
            buffer.append(simpleNFA(c[1], token))
        elif c not in META_CHARS:
            buffer.append(simpleNFA(c, token))
        elif c in unioperators:
            buffer[-1] = unioperators[c](buffer[-1])
        else:
            right = buffer.pop()
            left = buffer.pop()
            buffer.append(bioperators[c](left, right))

    return buffer[0]


def epsilonClosure(state: State) -> set[State]:
    """Computes all states reachable from the given state via epsilon-transitions."""
    stack: list[State] = list(state.transitions.get(EPSILON, []))
    closure: set[State] = {state}
    while stack:
        state = stack.pop()
        for target_state in state.transitions.get(EPSILON, set()):
            if target_state not in closure:
                stack.append(target_state)
                closure.add(target_state)
        closure.add(state)

    return closure


def combine_NFAs(NFA_list: list[NFA]):
    """One new start state with an epsilon edge into every token NFA."""
    initial_state = State()
    accept_states: set[accept_State] = set()
    alphabet: set[str] = set()
    Q: set[State | accept_State] = set()
    for nfa in NFA_list:
        initial_state.add_transition(EPSILON, nfa.initial_State)
        accept_states.update(nfa.accept_States)
        alphabet.update(nfa.alphabet)
        Q.update(nfa.Q)
    Q.add(initial_state)
    return NFA(initial_state, accept_states, alphabet, Q)
