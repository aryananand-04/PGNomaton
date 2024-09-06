"""Regex front end, character classes, minimization, and scanner robustness."""

from __future__ import annotations

import itertools
import json
import random
import re
import sys
import unittest
from pathlib import Path

LIB_DIR = Path(__file__).resolve().parents[1] / "src" / "lib"
sys.path.insert(0, str(LIB_DIR))

import lex_bridge  # noqa: E402
from regex_to_NFA import NFA_Builder, combine_NFAs, regex_to_postfix, RegexError, OTHER  # noqa: E402
from NFA_to_DFA import NFA_to_DFA, minimize_DFA, dfa_accepts, tokenize  # noqa: E402


def dfa_for(regex: str, token: str = "T"):
    dfa = NFA_to_DFA(NFA_Builder(regex, token), [token])
    return dfa, minimize_DFA(dfa)


def accepts(dfa, text: str) -> bool:
    if text == "":
        return dfa_accepts(dfa, text) is not None
    return dfa_accepts(dfa, text) is not None


class CharacterClassTests(unittest.TestCase):
    def assertLanguage(self, regex, yes, no):
        dfa, mdfa = dfa_for(regex)
        for text in yes:
            self.assertTrue(accepts(dfa, text) and accepts(mdfa, text), f"{regex} should accept {text!r}")
        for text in no:
            self.assertFalse(accepts(dfa, text) or accepts(mdfa, text), f"{regex} should reject {text!r}")

    def test_arbitrary_ranges(self):
        self.assertLanguage("[a-h][1-8]", ["a1", "h8", "e4"], ["i1", "a9", "a0", "A1"])

    def test_lists(self):
        self.assertLanguage("[KQRBN]", list("KQRBN"), ["P", "k", "KQ"])

    def test_mixed_ranges_lists_and_escapes(self):
        self.assertLanguage(r"[a-c\]\-x]+", ["abc", "]", "-", "x-]"], ["d", "[", "y"])

    def test_negated_class_includes_newlines_and_unknown_characters(self):
        self.assertLanguage(r"\{[^}]*\}", ["{}", "{ a }", "{multi\nline}", "{Réti 😀}"], ["{}}", "{"])

    def test_dot_is_any_character_except_newline(self):
        self.assertLanguage("a.c", ["abc", "a.c", "a c", "aéc"], ["a\nc", "ac"])

    def test_escape_shorthands(self):
        self.assertLanguage(r"\d+", ["0", "123"], ["a", ""])
        self.assertLanguage(r"\w+", ["a_1"], ["-"])
        self.assertLanguage(r"a\tb", ["a\tb"], ["a b"])

    def test_literal_metacharacters(self):
        self.assertLanguage(r"\$\.\*\(\)\[\]\|\?\+", ["$.*()[]|?+"], ["$"])

    def test_class_operand_in_postfix(self):
        postfix = regex_to_postfix("[ab]c")
        self.assertEqual(postfix[0], frozenset("ab"))
        self.assertEqual(postfix[1:], ["c", "."])

    def test_unknown_characters_share_the_other_symbol(self):
        dfa, _ = dfa_for("[^a]")
        self.assertIn(OTHER, dfa.alphabet)
        self.assertNotIn("é", dfa.alphabet)


class RegexErrorTests(unittest.TestCase):
    CASES = {
        "a|": "Empty alternative",
        "|a": "Empty alternative",
        "a||b": "Empty alternative",
        "(a|)": "Empty alternative",
        "(a": "Unclosed",
        "a)": "Unmatched ')'",
        "*a": "Nothing to repeat",
        "(*a)": "Nothing to repeat",
        "()": "Empty group",
        "[a-": "Unterminated character class",
        "[z-a]": "Invalid range",
        "a\\": "Trailing backslash",
        "]": "Unmatched ']'",
        "[^\x20-\x7e\t\n\r]": "Empty character class",
        "": "Empty regular expression",
    }

    def test_malformed_regexes_raise_readable_errors(self):
        for regex, message in self.CASES.items():
            with self.subTest(regex=regex):
                with self.assertRaises(RegexError) as ctx:
                    NFA_Builder(regex, "T")
                self.assertIn(message, str(ctx.exception))

    def test_build_reports_token_name_and_position(self):
        result = json.loads(lex_bridge.build(json.dumps([{"name": "NAG", "regex": r"\$[0-9+"}])))
        self.assertFalse(result["ok"])
        self.assertIn("Token NAG", result["error"])
        self.assertIn("position 2", result["error"])

    def test_duplicate_token_names_are_rejected(self):
        specs = [{"name": "X", "regex": "a"}, {"name": "Y", "regex": "b"}, {"name": "X", "regex": "c"}]
        result = json.loads(lex_bridge.build(json.dumps(specs)))
        self.assertFalse(result["ok"])
        self.assertIn("Duplicate token name X (rows 1 and 3)", result["error"])

    def test_half_filled_rows_are_rejected(self):
        result = json.loads(lex_bridge.build(json.dumps([{"name": "X", "regex": ""}])))
        self.assertIn("has no regex", result["error"])


class FuzzAgainstPythonRe(unittest.TestCase):
    """Random regexes over {a, b, c}: our DFA and minimized DFA must agree with re.fullmatch."""

    ATOMS = ["a", "b", "c", "[ab]", "[^a]", "[a-b]", "(a|b)", "(ab)", "."]
    OPS = ["", "*", "+", "?"]

    def gen(self, rng, depth=0):
        if depth > 2 or rng.random() < 0.3:
            return rng.choice(self.ATOMS) + rng.choice(self.OPS)
        k = rng.random()
        if k < 0.5:
            return self.gen(rng, depth + 1) + self.gen(rng, depth + 1)
        if k < 0.8:
            return "(" + self.gen(rng, depth + 1) + "|" + self.gen(rng, depth + 1) + ")" + rng.choice(self.OPS)
        return "(" + self.gen(rng, depth + 1) + ")" + rng.choice(self.OPS)

    def test_random_regexes(self):
        rng = random.Random(339)
        words = ["".join(p) for n in range(5) for p in itertools.product("abc", repeat=n)]
        for _ in range(1000):
            regex = self.gen(rng)
            dfa, mdfa = dfa_for(regex)
            self.assertLessEqual(len(mdfa.Q), len(dfa.Q))
            for w in words:
                expected = re.fullmatch(regex, w) is not None
                self.assertEqual(accepts(dfa, w), expected, f"{regex!r} on {w!r}")
                self.assertEqual(accepts(mdfa, w), expected, f"minimized {regex!r} on {w!r}")


class ThompsonRegressionTests(unittest.TestCase):
    """'?' and '+' must not reuse the operand's start state, because that state
    can be re-entered: (.*c)?b? must reject "a"."""

    def test_optional_around_a_star(self):
        dfa, _ = dfa_for("(.*c)?b?")
        self.assertFalse(accepts(dfa, "a"))
        self.assertTrue(accepts(dfa, "xxcb"))
        self.assertTrue(accepts(dfa, ""))

    def test_optional_and_plus_around_stars(self):
        cases = {"(a*b)?": ["", "b", "aab"], "(a*b)+": ["b", "abab"], "(b?a*)?c": ["c", "bac", "aac"]}
        rejects = {"(a*b)?": ["a", "aa"], "(a*b)+": ["", "a", "aba"], "(b?a*)?c": ["bbc", "b"]}
        for regex, words in cases.items():
            dfa, _ = dfa_for(regex)
            for w in words:
                self.assertTrue(accepts(dfa, w), f"{regex} {w!r}")
            for w in rejects[regex]:
                self.assertFalse(accepts(dfa, w), f"{regex} {w!r}")


class MinimizationTests(unittest.TestCase):
    def build(self, specs):
        nfas = [NFA_Builder(r, n) for n, r in specs]
        dfa = NFA_to_DFA(combine_NFAs(nfas), [n for n, _ in specs])
        return dfa, minimize_DFA(dfa)

    def test_minimized_scanner_emits_identical_tokens(self):
        specs = [("KW_IF", "if"), ("ID", "[a-z][a-z0-9]*"), ("NUM", "[0-9]+(\\.[0-9]+)?"),
                 ("EQ", "=="), ("ASSIGN", "="), ("DOT", "\\.")]
        dfa, mdfa = self.build(specs)
        self.assertLess(len(mdfa.Q), len(dfa.Q))
        rng = random.Random(7)
        alphabet = "if x1=.9 "
        for _ in range(300):
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 25)))
            self.assertEqual(tokenize(text, dfa), tokenize(text, mdfa), text)

    def test_minimization_is_idempotent(self):
        _, mdfa = self.build([("A", "(a|b)*abb"), ("B", "b+")])
        self.assertEqual(len(minimize_DFA(mdfa).Q), len(mdfa.Q))

    def test_textbook_example(self):
        # (a|b)*abb has a 4-state minimal DFA, plus nothing else: every state is live.
        dfa, mdfa = dfa_for("(a|b)*abb")
        self.assertEqual(len(mdfa.Q), 4)
        self.assertGreater(len(dfa.Q), 4)

    def test_build_summary_reports_both_counts(self):
        specs = [{"name": "A", "regex": "(a|b)*abb"}]
        summary = json.loads(lex_bridge.build(json.dumps(specs)))
        self.assertEqual(summary["min_dfa_states"], 4)
        self.assertGreater(summary["dfa_states"], summary["min_dfa_states"])


class ScannerRobustnessTests(unittest.TestCase):
    def setUp(self):
        specs = [{"name": "ID", "regex": "[a-z]+"}, {"name": "NUM", "regex": "[0-9]+"}]
        self.assertTrue(json.loads(lex_bridge.build(json.dumps(specs)))["ok"])

    def test_large_inputs_are_not_truncated(self):
        source = " ".join(["abc"] * 60000)
        result = json.loads(lex_bridge.scan_text(source))
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["tokens"]), 60000)

    def test_stepper_runs_to_the_end_of_large_inputs(self):
        source = " ".join(["abc"] * 20000)
        json.loads(lex_bridge.step_init(source))
        state = json.loads(lex_bridge.step_run_to_end())
        self.assertEqual(len(state["tokens"]), 20000)
        self.assertIsNone(state["error"])

    def test_multiline_lexeme_updates_line_and_column(self):
        lex_bridge.build(json.dumps([{"name": "C", "regex": r"\{[^}]*\}"}, {"name": "ID", "regex": "[a-z]+"}]))
        tokens = json.loads(lex_bridge.scan_text("{a\nbc} x"))["tokens"]
        self.assertEqual((tokens[1]["line"], tokens[1]["col"]), (2, 5))


if __name__ == "__main__":
    unittest.main()
