"""Unit tests of the minimal expression subset evaluator (gha_expr.py)."""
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
        self.assertEqual(evaluate("needs.app-smoke.result", CTX), "success")
        self.assertIsNone(evaluate("needs.missing.result", CTX))

    def test_equality(self):
        self.assertTrue(evaluate("'ABC' == 'abc'", {}))
        self.assertTrue(evaluate("inputs.flag == true", CTX))
        self.assertTrue(evaluate("null == ''", {}))
        self.assertFalse(evaluate("null == 'production'", {}))
        self.assertFalse(evaluate("null == 'true'", {}))

    def test_and_or_return_operands(self):
        e = "github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name != github.repository && 'ubuntu-24.04' || inputs.runner"
        self.assertEqual(evaluate(e, CTX), "ubuntu-24.04")
        same = {**CTX, "github": {**CTX["github"], "event": {"pull_request": {"head": {"repo": {"full_name": "o/r"}}}}}}
        self.assertEqual(evaluate(e, same), "linux")
        self.assertEqual(evaluate("inputs.empty || 'x'", CTX), "x")
        self.assertEqual(evaluate("inputs.empty && 'x'", CTX), "")

    def test_functions(self):
        self.assertEqual(evaluate("fromJSON(needs.app-smoke.outputs.json).a", CTX), "1")
        self.assertIsNone(evaluate("fromJSON(inputs.missing || '{}').x", CTX))
        self.assertEqual(evaluate("format('{0}-{1}', 'a', 2)", {}), "a-2")
        self.assertIn('"runner"', evaluate("toJSON(inputs)", CTX))
        with self.assertRaises(ExprError):
            evaluate("fromJSON('{nope')", {})

    def test_status_functions_and_implicit_success(self):
        self.assertFalse(condition("inputs.flag", {**CTX, "_status": "failure"}))
        self.assertTrue(condition("always() && inputs.flag", {**CTX, "_status": "failure"}))
        self.assertTrue(condition("failure()", {"_status": "failure"}))
        self.assertTrue(condition("!cancelled()", {"_status": "failure"}))
        self.assertFalse(condition("success()", {"_status": "cancelled"}))
        self.assertTrue(condition("cancelled()", {"_status": "cancelled"}))
        for fn in ("success()", "failure()", "cancelled()"):
            self.assertFalse(condition(fn, {"_status": "skipped"}))
        self.assertTrue(condition("always()", {"_status": "skipped"}))
        self.assertFalse(condition(None, {"_status": "skipped"}))
        self.assertTrue(condition("failure() && cancelled()", {"_status": {"failure", "cancelled"}}))
        self.assertTrue(condition("${{ inputs.flag }}", CTX))
        self.assertTrue(condition(None, {}))

    def test_braces_render_and_references(self):
        e = "${{ format('{{\"a\":{0}}}', inputs.runner) }}"
        self.assertEqual(render(e, CTX), '{"a":linux}')
        self.assertEqual(references(e), {"inputs.runner"})
        self.assertEqual(render("${{ inputs.flag }}", CTX), True)
        self.assertEqual(render("x-${{ inputs.runner }}-${{ inputs.flag }}", CTX), "x-linux-true")
        self.assertEqual(render("plain", CTX), "plain")
        self.assertEqual(references("${{ secrets.A }} and ${{ github.token }}"), {"secrets.A", "github.token"})
        self.assertEqual(references("${{ x != 'p' && secrets['B'] || toJSON(secrets) }}"), {"x", "secrets.B", "secrets"})
        self.assertEqual(references("${{ format('{0}-{1}', inputs.a, inputs.b) }}"), {"inputs.a", "inputs.b"})
        self.assertEqual(references("inputs.a == 'x'", bare=True), {"inputs.a"})

    def test_unsupported_fails_loudly(self):
        for bad in ("${{ inputs.runner", "x-${{ 'a }}"):
            with self.assertRaises(Unsupported, msg=bad):
                references(bad)
        for e in (
            "hashFiles('x')", "github.*.name", "a ? b : c", "1 < 2", "contains('ab', 'a')", "startsWith('a', 'a')", "0x10",
            "inputs.runner ==", "(inputs.runner",
            "1 == '1'", "1 != '1'", "null == false", "null != false", "0 == ''", "null == 0", "null == '0'", "true == 'true'", "0 == false",
        ):
            with self.assertRaises(Unsupported, msg=e):
                evaluate(e, CTX)


if __name__ == "__main__":
    unittest.main()
