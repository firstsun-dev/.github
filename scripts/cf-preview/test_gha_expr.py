"""Unit tests of the expression subset evaluator (gha_expr.py) against GitHub's documented expression semantics."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gha_expr import ExprError, Unsupported, condition, evaluate, references, render  # noqa: E402

CTX = {
    "github": {"event_name": "pull_request", "repository": "o/r", "event": {"pull_request": {"head": {"repo": {"full_name": "fork/r"}}}}},
    "inputs": {"runner": "linux", "flag": True, "empty": ""},
    "needs": {"app-smoke": {"result": "success", "outputs": {"json": '{"a":"1"}'}}},
}


class Semantics(unittest.TestCase):
    def test_literals_and_access(self):
        self.assertEqual(evaluate("'it''s'", {}), "it's")
        self.assertEqual(evaluate("inputs.runner", CTX), "linux")
        self.assertEqual(evaluate("inputs['runner']", CTX), "linux")
        self.assertEqual(evaluate("needs.app-smoke.result", CTX), "success", "hyphenated names")
        self.assertIsNone(evaluate("needs.missing.result", CTX), "a missing property is null, not an error")

    def test_loose_equality(self):
        self.assertTrue(evaluate("'ABC' == 'abc'", {}), "strings compare case-insensitively")
        self.assertTrue(evaluate("inputs.flag == true", CTX))
        self.assertTrue(evaluate("'1' == 1", {}), "mixed types coerce to numbers")
        self.assertTrue(evaluate("null == ''", {}), "both coerce to 0")
        self.assertTrue(evaluate("null == 0", {}))
        self.assertFalse(evaluate("'a' == 0", {}), "NaN never equals")

    def test_and_or_return_operands(self):
        e = "github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name != github.repository && 'ubuntu-24.04' || inputs.runner"
        self.assertEqual(evaluate(e, CTX), "ubuntu-24.04")
        same = {**CTX, "github": {**CTX["github"], "event": {"pull_request": {"head": {"repo": {"full_name": "o/r"}}}}}}
        self.assertEqual(evaluate(e, same), "linux")
        self.assertEqual(evaluate("inputs.empty || 'x'", CTX), "x")
        self.assertEqual(evaluate("inputs.empty && 'x'", CTX), "")

    def test_functions(self):
        self.assertEqual(evaluate("fromJSON(needs.app-smoke.outputs.json).a", CTX), "1")
        self.assertEqual(evaluate("fromJSON(inputs.missing || '{}').x", CTX), None)
        self.assertEqual(evaluate("format('{0}-{1}', 'a', 2)", {}), "a-2")
        self.assertTrue(evaluate("contains('Hello', 'ell')", {}))
        self.assertTrue(evaluate("contains(fromJSON('[\"a\",\"b\"]'), 'B')", {}))
        self.assertTrue(evaluate("startsWith('refs/heads/main', 'refs/heads/')", {}))
        with self.assertRaises(ExprError):
            evaluate("fromJSON('{nope')", {})

    def test_status_functions_and_implicit_success(self):
        self.assertFalse(condition("inputs.flag", {**CTX, "_status": "failure"}), "implicit success() &&")
        self.assertTrue(condition("always() && inputs.flag", {**CTX, "_status": "failure"}))
        self.assertTrue(condition("failure()", {"_status": "failure"}))
        self.assertTrue(condition("!cancelled()", {"_status": "failure"}))
        self.assertFalse(condition("success()", {"_status": "cancelled"}))
        self.assertFalse(condition("failure()", {"_status": "cancelled"}))
        self.assertTrue(condition("cancelled()", {"_status": "cancelled"}))
        self.assertFalse(condition("inputs.flag", {**CTX, "_status": "skipped"}))
        self.assertFalse(condition("success()", {"_status": "skipped"}))
        self.assertFalse(condition("failure()", {"_status": "skipped"}))
        self.assertFalse(condition("cancelled()", {"_status": "skipped"}))
        self.assertTrue(condition("always()", {"_status": "skipped"}))
        self.assertTrue(condition("!cancelled()", {"_status": "skipped"}))
        self.assertFalse(condition(None, {"_status": "skipped"}))
        self.assertTrue(condition("failure() && cancelled()", {"_status": {"failure", "cancelled"}}))
        self.assertFalse(condition("success()", {"_status": {"failure", "cancelled"}}))
        self.assertTrue(condition("${{ inputs.flag }}", CTX), "an `if` may be wrapped in ${{ }}")
        self.assertTrue(condition(None, {}), "a missing `if` runs on success")

    def test_braces_inside_a_string_literal(self):
        e = "${{ format('{{\"a\":{0}}}', inputs.runner) }}"
        self.assertEqual(render(e, CTX), '{"a":linux}')
        self.assertEqual(references(e), {"inputs.runner"})
        for bad in ("${{ inputs.runner", "x-${{ 'a }}"):
            with self.assertRaises(Unsupported, msg=bad):
                references(bad)

    def test_two_expressions_are_interpolated(self):
        self.assertEqual(render("${{ inputs.runner }}${{ inputs.flag }}", CTX), "linuxtrue")

    def test_render(self):
        self.assertEqual(render("${{ inputs.flag }}", CTX), True, "a lone expression keeps its type")
        self.assertEqual(render("x-${{ inputs.runner }}-${{ inputs.flag }}", CTX), "x-linux-true")
        self.assertEqual(render("plain", CTX), "plain")

    def test_references(self):
        self.assertEqual(references("${{ secrets.A }} and ${{ github.token }}"), {"secrets.A", "github.token"})
        self.assertEqual(references("${{ x != 'p' && secrets['B'] || '' }}"), {"x", "secrets.B"})
        self.assertEqual(references("build"), set(), "plain text reads nothing")
        self.assertEqual(references("inputs.a == 'x'", bare=True), {"inputs.a"})

    def test_unsupported_fails_loudly(self):
        for e in ("hashFiles('x')", "github.*.name", "a ? b : c", "inputs.runner ==", "(inputs.runner"):
            with self.assertRaises(Unsupported, msg=e):
                evaluate(e, CTX)


if __name__ == "__main__":
    unittest.main()
