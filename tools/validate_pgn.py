"""Cross-check the PGNomaton lexer against python-chess on real PGN files.

For every game the lexer's token stream is turned back into chess:

  * TAG tokens        -> (name, value) pairs, compared with game.headers
  * move tokens       -> SAN strings (move + PROMOTION/CHECK/MATE suffix tokens), replayed
                         on a board, entering and leaving variations with a stack exactly
                         like the PDA does
  * the resulting (position, move) sequence is compared, in order, with the one
    python-chess produces when it walks its parsed game tree in PGN order.

So a game only "matches" if the DFA split the text into the right lexemes, every SAN
token is a legal move in its position, and the nesting of variations agrees.

Usage:
    python tools/validate_pgn.py data/external/*.pgn data/samples/*.pgn
    python tools/validate_pgn.py --markdown report.md data/external/*.pgn
"""
from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import chess
import chess.pgn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "lib"))

from regex_to_NFA import NFA_Builder, combine_NFAs  # noqa: E402
from NFA_to_DFA import NFA_to_DFA, minimize_DFA, tokenize  # noqa: E402
from presets import PGN_TOKENS, MOVE_TOKENS, MOVE_SUFFIX_TOKENS  # noqa: E402


def build_pgn_dfa():
    nfas = [NFA_Builder(regex, name) for name, regex, _ in PGN_TOKENS]
    return minimize_DFA(NFA_to_DFA(combine_NFAs(nfas), [name for name, _, _ in PGN_TOKENS]))


# ---------------------------------------------------------------------------
# Lexer side
# ---------------------------------------------------------------------------

@dataclass
class LexedGame:
    tags: list[tuple[str, str]] = field(default_factory=list)
    tokens: list[tuple[str, str, int, int]] = field(default_factory=list)


def parse_tag(lexeme: str) -> tuple[str, str]:
    inner = lexeme[1:lexeme.rindex('"')]
    name, _, rest = inner.partition('"')
    value = rest.replace('\\\\', '\x00').replace('\\"', '"').replace('\x00', '\\')
    return name.strip(), value


def split_games(tokens) -> list[LexedGame]:
    games: list[LexedGame] = []
    current = LexedGame()
    depth = 0
    has_movetext = False
    for tok in tokens:
        lexeme, name = tok[0], tok[1]
        if name == "TAG":
            if has_movetext:
                games.append(current)
                current, has_movetext, depth = LexedGame(), False, 0
            current.tags.append(parse_tag(lexeme))
            continue
        if name not in ("COMMENT", "LINE_COMMENT", "ESCAPE_LINE"):
            has_movetext = True
        current.tokens.append(tok)
        depth += (name == "VAR_OPEN") - (name == "VAR_CLOSE")
        if name == "RESULT" and depth == 0:
            games.append(current)
            current, has_movetext, depth = LexedGame(), False, 0
    if current.tags or has_movetext:
        games.append(current)
    return games


def lexed_moves(game: LexedGame, start: chess.Board):
    """Replay SAN tokens; returns ([(fen, uci)], error or None)."""
    out = []
    cur, prev = start.copy(stack=False), None
    stack = []
    tokens = game.tokens
    i = 0
    while i < len(tokens):
        lexeme, name, line, col = tokens[i]
        if name in MOVE_TOKENS:
            san = lexeme
            while i + 1 < len(tokens) and tokens[i + 1][1] in MOVE_SUFFIX_TOKENS:
                i += 1
                san += tokens[i][0]
            try:
                move = cur.parse_san(san)
            except ValueError as e:
                return out, f"line {line}, col {col}: {san!r} is not legal here ({e})"
            out.append((cur.fen(), move.uci()))
            prev = cur.copy(stack=False)
            cur.push(move)
        elif name == "VAR_OPEN":
            if prev is None:
                return out, f"line {line}, col {col}: variation with no preceding move"
            stack.append((cur, prev))
            cur, prev = prev.copy(stack=False), None
        elif name == "VAR_CLOSE":
            if not stack:
                return out, f"line {line}, col {col}: unmatched ')'"
            cur, prev = stack.pop()
        i += 1
    return out, None


# ---------------------------------------------------------------------------
# python-chess side
# ---------------------------------------------------------------------------

class _MoveCollector(chess.pgn.BaseVisitor):
    """Collects (fen, uci) for every move in PGN order, variations included."""

    def begin_game(self):
        self.moves = []

    def visit_move(self, board, move):
        self.moves.append((board.fen(), move.uci()))

    def result(self):
        return self.moves


def chess_games(path: Path):
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        while True:
            game = chess.pgn.read_game(fh)
            if game is None:
                return
            yield game


# ---------------------------------------------------------------------------
# Compare
# ---------------------------------------------------------------------------

@dataclass
class FileReport:
    name: str
    size: int
    games_lexer: int = 0
    games_chess: int = 0
    matched: int = 0
    moves: int = 0
    variations: int = 0
    comments: int = 0
    tokens: int = 0
    lex_ms: float = 0.0
    lex_error: str | None = None
    mismatches: list[str] = field(default_factory=list)


def validate_file(path: Path, dfa) -> FileReport:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    rep = FileReport(path.name, len(text))
    t0 = time.perf_counter()
    tokens, err = tokenize(text, dfa)
    rep.lex_ms = (time.perf_counter() - t0) * 1000
    rep.lex_error = err
    rep.tokens = len(tokens)
    rep.variations = sum(t[1] == "VAR_OPEN" for t in tokens)
    rep.comments = sum(t[1] == "COMMENT" for t in tokens)

    ours = split_games(tokens)
    theirs = list(chess_games(path))
    rep.games_lexer, rep.games_chess = len(ours), len(theirs)

    for idx, (mine, game) in enumerate(zip(ours, theirs), start=1):
        problems = []
        if game.errors:
            problems.append(f"python-chess reported: {game.errors[0]}")
        for name, value in mine.tags:
            if game.headers.get(name) != value:
                problems.append(f"tag {name}: lexer {value!r} vs python-chess {game.headers.get(name)!r}")
        expected = game.accept(_MoveCollector())
        got, replay_err = lexed_moves(mine, game.board())
        if replay_err:
            problems.append(replay_err)
        elif got != expected:
            k = next((j for j, (a, b) in enumerate(zip(got, expected)) if a != b), min(len(got), len(expected)))
            problems.append(f"move sequence differs at move {k + 1} (lexer {len(got)} moves, python-chess {len(expected)})")
        rep.moves += len(got)
        if problems:
            rep.mismatches.append(f"game {idx}: " + "; ".join(problems))
        else:
            rep.matched += 1
    if rep.games_lexer != rep.games_chess:
        rep.mismatches.append(f"game count: lexer {rep.games_lexer} vs python-chess {rep.games_chess}")
    return rep


def to_markdown(reports: list[FileReport]) -> str:
    rows = ["| File | Size | Games (lexer / python-chess) | Games matched | Moves replayed | Variations | Comments | Tokens | Lex time |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in reports:
        rows.append(f"| `{r.name}` | {r.size / 1024:,.1f} KB | {r.games_lexer} / {r.games_chess} | "
                    f"{r.matched} | {r.moves:,} | {r.variations:,} | {r.comments:,} | {r.tokens:,} | {r.lex_ms:,.0f} ms |")
    t = reports
    rows.append(f"| **Total** | {sum(r.size for r in t) / 1024:,.1f} KB | {sum(r.games_lexer for r in t)} / "
                f"{sum(r.games_chess for r in t)} | {sum(r.matched for r in t)} | {sum(r.moves for r in t):,} | "
                f"{sum(r.variations for r in t):,} | {sum(r.comments for r in t):,} | {sum(r.tokens for r in t):,} | "
                f"{sum(r.lex_ms for r in t):,.0f} ms |")
    return "\n".join(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--markdown", type=Path, help="also write the summary table to this file")
    ap.add_argument("--show", type=int, default=5, help="mismatches to print per file")
    args = ap.parse_args(argv)

    dfa = build_pgn_dfa()
    reports = []
    for path in args.files:
        rep = validate_file(path, dfa)
        reports.append(rep)
        status = "OK  " if not rep.mismatches and not rep.lex_error else "DIFF"
        print(f"{status} {rep.name}: {rep.matched}/{rep.games_chess} games, {rep.moves} moves, "
              f"{rep.variations} variations, lexed in {rep.lex_ms:.0f} ms")
        if rep.lex_error:
            print(f"     lexer stopped: {rep.lex_error}")
        for m in rep.mismatches[:args.show]:
            print(f"     {m}")
        if len(rep.mismatches) > args.show:
            print(f"     ... {len(rep.mismatches) - args.show} more")

    table = to_markdown(reports)
    print()
    print(table)
    if args.markdown:
        args.markdown.write_text(table + "\n", encoding="utf-8")
    ok = all(not r.mismatches and not r.lex_error for r in reports)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
