"""PGN token spec, the variation PDA, and the validation / Verilog tools."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "lib"))
sys.path.insert(0, str(ROOT / "tools"))

import lex_bridge  # noqa: E402
import pda  # noqa: E402
from presets import PGN_TOKENS, PGN_SAMPLE  # noqa: E402

HAS_CHESS = importlib.util.find_spec("chess") is not None


def build_pgn():
    specs = [{"name": n, "regex": r} for n, r, _ in PGN_TOKENS]
    summary = json.loads(lex_bridge.build(json.dumps(specs)))
    assert summary["ok"], summary["error"]
    return summary


def lex(text):
    result = json.loads(lex_bridge.scan_text(text))
    return [(t["lexeme"], t["token"]) for t in result["tokens"]], result["error"]


class PgnTokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = build_pgn()

    def assertTokens(self, text, expected):
        tokens, error = lex(text)
        self.assertIsNone(error, text)
        self.assertEqual(tokens, expected)

    def test_moves(self):
        self.assertTokens("e4 exd5 Nf3 Nbd7 R1e2 Qh4xe1 Kxe8", [
            ("e4", "PAWN_MOVE"), ("exd5", "PAWN_MOVE"), ("Nf3", "PIECE_MOVE"), ("Nbd7", "PIECE_MOVE"),
            ("R1e2", "PIECE_MOVE"), ("Qh4xe1", "PIECE_MOVE"), ("Kxe8", "PIECE_MOVE")])

    def test_castling_promotion_check_and_mate(self):
        self.assertTokens("O-O O-O-O 0-0 bxa8=Q+ e8Q Rd8#", [
            ("O-O", "CASTLE"), ("O-O-O", "CASTLE"), ("0-0", "CASTLE"),
            ("bxa8", "PAWN_MOVE"), ("=Q", "PROMOTION"), ("+", "CHECK"),
            ("e8", "PAWN_MOVE"), ("Q", "PROMOTION"), ("Rd8", "PIECE_MOVE"), ("#", "MATE")])

    def test_move_numbers_and_results(self):
        self.assertTokens("12. 12... 1-0 0-1 1/2-1/2 *", [
            ("12.", "MOVE_NUMBER"), ("12...", "CONTINUATION"), ("1-0", "RESULT"),
            ("0-1", "RESULT"), ("1/2-1/2", "RESULT"), ("*", "RESULT")])

    def test_annotations(self):
        self.assertTokens("Nf3!? $1 $146 e5?? Qh5!!", [
            ("Nf3", "PIECE_MOVE"), ("!?", "ANNOTATION"), ("$1", "NAG"), ("$146", "NAG"),
            ("e5", "PAWN_MOVE"), ("??", "ANNOTATION"), ("Qh5", "PIECE_MOVE"), ("!!", "ANNOTATION")])

    def test_tags_with_escapes_and_unicode(self):
        self.assertTokens('[White "Réti, Richard"] [Event "The \\"Immortal\\" Game"]', [
            ('[White "Réti, Richard"]', "TAG"), ('[Event "The \\"Immortal\\" Game"]', "TAG")])

    def test_comments(self):
        self.assertTokens("{ multi\nline 😀 } ; rest of line\n% escape\ne4", [
            ("{ multi\nline 😀 }", "COMMENT"), ("; rest of line", "LINE_COMMENT"),
            ("% escape", "ESCAPE_LINE"), ("e4", "PAWN_MOVE")])

    def test_variations_and_null_moves(self):
        self.assertTokens("(1... -- Z0)", [
            ("(", "VAR_OPEN"), ("1...", "CONTINUATION"), ("--", "NULL_MOVE"), ("Z0", "NULL_MOVE"), (")", "VAR_CLOSE")])

    def test_invalid_squares_are_reported(self):
        tokens, error = lex("e4 e9")
        self.assertEqual(tokens, [("e4", "PAWN_MOVE")])
        self.assertIn("'e9' at line 1, col 4", error)

    def test_sample_lexes_completely(self):
        tokens, error = lex(PGN_SAMPLE)
        self.assertIsNone(error)
        self.assertEqual(sum(t == "TAG" for _, t in tokens), 8)

    def test_minimization_shrinks_the_pgn_dfa(self):
        self.assertLess(self.summary["min_dfa_states"], self.summary["dfa_states"])


class PdaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build_pgn()

    def check(self, text):
        return json.loads(lex_bridge.pda_check(text))

    def test_nested_variations_are_accepted(self):
        r = self.check("1. e4 (1. d4 (1. c4 (1. Nf3) e5) d5) e5 *")
        self.assertTrue(r["accepted"])
        self.assertEqual((r["max_depth"], r["variations"]), (3, 3))

    def test_unclosed_and_extra_parentheses_are_rejected(self):
        self.assertIn("never closed", self.check("1. e4 (1. d4 (1. c4) *")["error"])
        self.assertIn("closes no open variation", self.check("1. e4 (1. d4) ) *")["error"])

    def test_bounded_dfas_fail_one_level_deeper(self):
        for row in pda.depth_experiment(6):
            self.assertEqual(row["min_states"], row["depth"] + 2)
            self.assertTrue(row["accepts_depth_d"])
            self.assertFalse(row["accepts_depth_d_plus_1"])
            self.assertTrue(row["pda_accepts_depth_d_plus_1"])

    def test_pda_handles_depth_beyond_any_fixed_bound(self):
        self.assertTrue(pda.pda_accepts_parens(pda.nested(500)))
        self.assertFalse(pda.pda_accepts_parens(pda.nested(500) + ")"))


@unittest.skipUnless(HAS_CHESS, "python-chess not installed (pip install -r requirements-dev.txt)")
class ValidatorTests(unittest.TestCase):
    def test_sample_matches_python_chess(self):
        import validate_pgn
        rep = validate_pgn.validate_file(ROOT / "data" / "samples" / "opera-and-promotion.pgn",
                                         validate_pgn.build_pgn_dfa())
        self.assertEqual((rep.matched, rep.games_chess, rep.mismatches), (2, 2, []))

    def test_validator_detects_a_broken_lexer(self):
        """Negative control: drop SAN disambiguation from PIECE_MOVE so 'Nbd7' mis-lexes."""
        import validate_pgn
        from regex_to_NFA import NFA_Builder, combine_NFAs
        from NFA_to_DFA import NFA_to_DFA, minimize_DFA
        specs = [(n, "[KQRBN]x?[a-h][1-8]" if n == "PIECE_MOVE" else r) for n, r, _ in PGN_TOKENS]
        broken = minimize_DFA(NFA_to_DFA(combine_NFAs([NFA_Builder(r, n) for n, r in specs]),
                                         [n for n, _ in specs]))
        rep = validate_pgn.validate_file(ROOT / "data" / "samples" / "opera-and-promotion.pgn", broken)
        self.assertIsNotNone(rep.lex_error)
        self.assertIn("'bd' at line 11", rep.lex_error)
        self.assertLess(rep.matched, rep.games_chess)
        self.assertTrue(rep.mismatches)


class VerilogGeneratorTests(unittest.TestCase):
    def test_generator_writes_modules_matching_the_dfa(self):
        import dfa_to_verilog as gen
        model = gen.Model(gen.build_san_dfa())
        fsm = gen.generate_fsm(model)
        self.assertIn("module san_fsm_next", fsm)
        self.assertIn("module san_fsm (", fsm)
        # Every live state's transitions on all bytes are reproduced by the reference table.
        ref = gen.generate_reference(model)
        live_pairs = sum(1 for s in model.states for b in range(256) if model.next_code(s, b))
        self.assertEqual(ref.count(": next = "), live_pairs)


if __name__ == "__main__":
    unittest.main()
