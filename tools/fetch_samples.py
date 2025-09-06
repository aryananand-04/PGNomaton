"""Download real PGN files for tools/validate_pgn.py into data/external/ (git-ignored).

Sources
  - python-chess test corpus (standard-chess files only): edge cases such as a UTF-8 BOM,
    nested variations, empty lines and engine output.
  - Lichess game export for one public account, with clock and eval comments
    (Lichess game data is CC0).
  - Two Lichess annotated-games studies: real commentary with nested variations,
    which is what exercises the pushdown automaton.
  - PGN Mentor player database (one zipped player file): thousands of OTB games.

Usage:  python tools/fetch_samples.py
"""
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "external"
UA = {"User-Agent": "PGNomaton-validation/1.0"}

PYTHON_CHESS = "https://raw.githubusercontent.com/niklasf/python-chess/v1.11.2/data/pgn/"
PYTHON_CHESS_FILES = [
    "anastasian-lewis.pgn", "chessbase-empty-line.pgn", "kasparov-deep-blue-1997.pgn",
    "molinari-bordais-1979.pgn", "nepomniachtchi-liren-game1.pgn", "stockfish-learning.pgn",
    "utf8-bom.pgn",
]
LICHESS = ("lichess-DrNykterstein-200.pgn",
           "https://lichess.org/api/games/user/DrNykterstein?max=200&clocks=true&evals=true&opening=true")
LICHESS_STUDIES = [
    ("lichess-study-wch2024-annotated.pgn", "https://lichess.org/api/study/LF4x850G.pgn"),
    ("lichess-study-candidates2026-annotated.pgn", "https://lichess.org/api/study/Y1yXP80U.pgn"),
]
PGNMENTOR = ("pgnmentor-Fischer.pgn", "https://www.pgnmentor.com/players/Fischer.zip")


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={**UA, "Accept": "application/x-chess-pgn"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(name, PYTHON_CHESS + name, False) for name in PYTHON_CHESS_FILES]
    jobs += [(LICHESS[0], LICHESS[1], False), (PGNMENTOR[0], PGNMENTOR[1], True)]
    jobs += [(name, url, False) for name, url in LICHESS_STUDIES]
    if len(sys.argv) > 1:  # optional filter: only files whose name contains an argument
        jobs = [j for j in jobs if any(a in j[0] for a in sys.argv[1:])]
    failed = 0
    for name, url, zipped in jobs:
        try:
            data = get(url)
            if zipped:
                with zipfile.ZipFile(io.BytesIO(data)) as zf:
                    member = next(n for n in zf.namelist() if n.lower().endswith(".pgn"))
                    data = zf.read(member)
            (OUT / name).write_bytes(data)
            print(f"ok    {name:40} {len(data):>9,} bytes")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {name:40} {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
