"""A deliberately small evaluator for the GitHub Actions expression subset used by this repository's workflows.

Why: the workflow policy checks (check-workflows.py) must judge what an `if:`, `runs-on:` or `env:` value DOES in a concrete situation
(a fork pull request, a Preview target, a failed CI gate) instead of whether some substring appears in it. Substring checks pass on
equivalent rewrites only by luck and keep passing when a comment or an inverted operator contains the expected text.

Scope (and its limits, stated so nobody mistakes this for GitHub's engine):
  * literals: 'strings' (with '' escapes), numbers, true / false / null
  * context access: a.b.c, a['b'], a.b-c (hyphenated names such as needs.app-smoke.result)
  * operators: ( ) ! == != < <= > >= && ||  with GitHub's loose equality (case-insensitive strings, numeric coercion) and
    JavaScript-like && / || that return an operand
  * functions: fromJSON, toJSON, format, contains, startsWith, endsWith, join, success, failure, cancelled, always
  * object filters (a.*.b), hashFiles and anything else raise Unsupported. A check that meets Unsupported must FAIL, never pass.
Status functions read ctx['_status'] ('success' | 'failure' | 'cancelled' | 'skipped' or a set/frozenset of active statuses);
an `if:` without any status function gets GitHub's implicit `success() &&`.
"""
import json
import math
import re


class Unsupported(Exception):
    """The expression uses syntax or a function outside the supported subset."""


class ExprError(Exception):
    """The expression is supported but would fail at run time (e.g. fromJSON of invalid JSON)."""


_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<str>'(?:[^']|'')*')
  | (?P<num>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|0x[0-9a-fA-F]+)
  | (?P<op>==|!=|<=|>=|&&|\|\||[!<>()\[\],.*])
  | (?P<ident>[A-Za-z_][A-Za-z0-9_-]*)
""", re.X)


def _tokens(src):
    pos, out = 0, []
    while pos < len(src):
        m = _TOKEN.match(src, pos)
        if not m:
            raise Unsupported(f"cannot tokenise expression at {src[pos:pos + 20]!r}")
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        text = m.group(kind)
        if kind == "str":
            out.append(("lit", text[1:-1].replace("''", "'")))
        elif kind == "num":
            out.append(("lit", int(text, 16) if text.startswith("0x") else float(text)))
        elif kind == "ident" and text in ("true", "false", "null"):
            out.append(("lit", {"true": True, "false": False, "null": None}[text]))
        else:
            out.append((kind, text))
    return out


# ---- AST: tuples ('lit', v) | ('ctx', name) | ('prop', obj, name) | ('idx', obj, expr) | ('call', fname, [args]) | ('not', e) | ('bin', op, a, b)
class _Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self, *vals):
        if self.i < len(self.t) and (not vals or self.t[self.i][1] in vals) and self.t[self.i][0] in ("op", "ident"):
            return self.t[self.i][1]
        return None

    def take(self, val):
        if self.peek(val) != val:
            got = self.t[self.i][1] if self.i < len(self.t) else "end of expression"
            raise Unsupported(f"expected {val!r}, found {got!r}")
        self.i += 1

    def parse(self):
        e = self.or_()
        if self.i != len(self.t):
            raise Unsupported(f"unexpected trailing token {self.t[self.i][1]!r}")
        return e

    def or_(self):
        e = self.and_()
        while self.peek("||"):
            self.i += 1
            e = ("bin", "||", e, self.and_())
        return e

    def and_(self):
        e = self.cmp()
        while self.peek("&&"):
            self.i += 1
            e = ("bin", "&&", e, self.cmp())
        return e

    def cmp(self):
        e = self.unary()
        while self.peek("==", "!=", "<", "<=", ">", ">="):
            op = self.t[self.i][1]
            self.i += 1
            e = ("bin", op, e, self.unary())
        return e

    def unary(self):
        if self.peek("!"):
            self.i += 1
            return ("not", self.unary())
        return self.postfix(self.primary())

    def primary(self):
        if self.i >= len(self.t):
            raise Unsupported("unexpected end of expression")
        kind, val = self.t[self.i]
        if kind == "lit":
            self.i += 1
            return ("lit", val)
        if self.peek("("):
            self.i += 1
            e = self.or_()
            self.take(")")
            return e
        if kind == "ident":
            self.i += 1
            if self.peek("("):
                self.i += 1
                args = []
                if not self.peek(")"):
                    args.append(self.or_())
                    while self.peek(","):
                        self.i += 1
                        args.append(self.or_())
                self.take(")")
                return ("call", val.lower(), args)
            return ("ctx", val)
        raise Unsupported(f"unexpected token {val!r}")

    def postfix(self, e):
        while True:
            if self.peek("."):
                self.i += 1
                if self.peek("*"):
                    raise Unsupported("object filters (.*) are not supported")
                kind, val = self.t[self.i] if self.i < len(self.t) else (None, None)
                if kind != "ident":
                    raise Unsupported("expected a property name after '.'")
                self.i += 1
                e = ("prop", e, val)
            elif self.peek("["):
                self.i += 1
                if self.peek("*"):
                    raise Unsupported("object filters ([*]) are not supported")
                idx = self.or_()
                self.take("]")
                e = ("idx", e, idx)
            else:
                return e


def parse(src):
    return _Parser(_tokens(src)).parse()


# ---- semantics ------------------------------------------------------------------------------------------------------------------
def truthy(v):
    if v is None or v is False or v == "":
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return not (v == 0 or math.isnan(v))
    return True


def _num(v):
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if s == "":
            return 0.0
        try:
            return float(int(s, 16)) if s.lower().startswith("0x") else float(s)
        except ValueError:
            return math.nan
    return math.nan


def _kind(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "num"
    if isinstance(v, str):
        return "str"
    return "obj"


def _eq(a, b):
    ka, kb = _kind(a), _kind(b)
    if ka == kb:
        if ka == "str":
            return a.lower() == b.lower()
        if ka == "obj":
            return a is b
        return a == b
    if "obj" in (ka, kb):
        return False
    return _num(a) == _num(b)


def _cmp(op, a, b):
    if _kind(a) == "str" and _kind(b) == "str":
        a, b = a.lower(), b.lower()
    else:
        a, b = _num(a), _num(b)
        if math.isnan(a) or math.isnan(b):
            return False
    return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


def to_str(v):
    if v is None:
        return ""
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    if isinstance(v, (dict, list)):
        return json.dumps(v, indent=2)
    return str(v)


def _get(obj, name):
    if isinstance(obj, dict):
        if name in obj:
            return obj[name]
        low = name.lower()
        for k, v in obj.items():
            if isinstance(k, str) and k.lower() == low:
                return v
        return None
    if isinstance(obj, list) and isinstance(name, (int, float)) and not isinstance(name, bool):
        i = int(name)
        return obj[i] if 0 <= i < len(obj) else None
    return None


_STATUS = {"success": "success", "failure": "failure", "cancelled": "cancelled"}


def _status_is(ctx, want):
    st = ctx.get("_status", "success")
    if isinstance(st, (set, frozenset)):
        return want in st
    return st == want


def _call(name, args, ctx):
    if name in ("success", "failure", "cancelled"):
        return _status_is(ctx, _STATUS[name])
    if name == "always":
        return True
    if name == "fromjson":
        s = to_str(args[0])
        try:
            return json.loads(s)
        except ValueError as e:
            raise ExprError(f"fromJSON: invalid JSON {s[:60]!r}") from e
    if name == "tojson":
        return json.dumps(args[0], indent=2)
    if name == "format":
        fmt = to_str(args[0])
        # one left-to-right pass: in '{0}}}' the placeholder is read before the escaped brace
        return re.sub(r"\{\{|\}\}|\{(\d+)\}", lambda m: m.group(0)[0] if m.group(1) is None else to_str(args[1 + int(m.group(1))]), fmt)
    if name == "contains":
        hay, needle = args
        if isinstance(hay, list):
            return any(_eq(x, needle) for x in hay)
        return to_str(needle).lower() in to_str(hay).lower()
    if name == "startswith":
        return to_str(args[0]).lower().startswith(to_str(args[1]).lower())
    if name == "endswith":
        return to_str(args[0]).lower().endswith(to_str(args[1]).lower())
    if name == "join":
        sep = to_str(args[1]) if len(args) > 1 else ","
        return sep.join(to_str(x) for x in args[0]) if isinstance(args[0], list) else to_str(args[0])
    raise Unsupported(f"function {name}() is not supported")


def _ev(node, ctx):
    k = node[0]
    if k == "lit":
        return node[1]
    if k == "ctx":
        return _get(ctx, node[1])
    if k == "prop":
        return _get(_ev(node[1], ctx), node[2])
    if k == "idx":
        return _get(_ev(node[1], ctx), _ev(node[2], ctx))
    if k == "call":
        return _call(node[1], [_ev(a, ctx) for a in node[2]], ctx)
    if k == "not":
        return not truthy(_ev(node[1], ctx))
    op, a = node[1], _ev(node[2], ctx)
    if op == "&&":
        return _ev(node[3], ctx) if truthy(a) else a
    if op == "||":
        return a if truthy(a) else _ev(node[3], ctx)
    b = _ev(node[3], ctx)
    if op == "==":
        return _eq(a, b)
    if op == "!=":
        return not _eq(a, b)
    return _cmp(op, a, b)


def evaluate(src, ctx):
    """Value of a bare expression (no ${{ }})."""
    return _ev(parse(src), ctx)


# A `}}` inside a 'string' literal (format('{{...}}')) does not close the expression.
_TEMPLATE = re.compile(r"\$\{\{((?:'[^']*'|[^'])*?)\}\}", re.S)


def _checked(value):
    """A `${{` the pattern cannot close must never pass as plain text."""
    if "${{" in _TEMPLATE.sub("", value):
        raise Unsupported(f"unterminated ${{{{ in {value[:60]!r}")
    return value


def expressions(value):
    """Every ${{ }} expression inside a string (or nested dict / list of strings)."""
    if isinstance(value, dict):
        return [e for v in value.values() for e in expressions(v)]
    if isinstance(value, list):
        return [e for v in value for e in expressions(v)]
    return [m.group(1).strip() for m in _TEMPLATE.finditer(_checked(value))] if isinstance(value, str) else []


def render(value, ctx):
    """A workflow value as GitHub would see it: a lone ${{ }} keeps its type, otherwise every expression is interpolated as a string."""
    if not isinstance(value, str):
        return value
    m = _TEMPLATE.fullmatch(_checked(value).strip())
    if m and len(_TEMPLATE.findall(value)) == 1:
        return evaluate(m.group(1).strip(), ctx)
    return _TEMPLATE.sub(lambda mm: to_str(evaluate(mm.group(1).strip(), ctx)), value)


def _uses_status(node):
    if node[0] == "call":
        return node[1] in ("success", "failure", "cancelled", "always") or any(_uses_status(a) for a in node[2])
    return any(_uses_status(c) for c in node[1:] if isinstance(c, tuple))


def condition(src, ctx):
    """Truth of an `if:` (with or without ${{ }}); missing `if` means success()."""
    if src is None or src == "":
        return _status_is(ctx, "success")
    if isinstance(src, bool):
        return src
    s = str(src).strip()
    m = _TEMPLATE.fullmatch(s)
    if m:
        s = m.group(1).strip()
    node = parse(s)
    v = truthy(_ev(node, ctx))
    return v if _uses_status(node) else v and _status_is(ctx, "success")


def references(src, bare=False):
    """Context paths a workflow value reads, e.g. {'secrets.CLOUDFLARE_API_TOKEN', 'github.token', 'inputs.runner'} (static, every branch).
    Values are scanned for ${{ }} (plain text reads nothing); bare=True treats the whole string as one expression, as an `if:` is."""
    out = set()

    def path(n):
        if n[0] == "ctx":
            return n[1]
        if n[0] == "prop":
            p = path(n[1])
            return f"{p}.{n[2]}" if p else None
        if n[0] == "idx" and n[2][0] == "lit" and isinstance(n[2][1], str):
            p = path(n[1])
            return f"{p}.{n[2][1]}" if p else None
        return None

    def walk(n):
        if n[0] in ("ctx", "prop", "idx"):
            p = path(n)
            if p:
                out.add(p)
                return
        for c in n[1:]:
            if isinstance(c, tuple):
                walk(c)
            elif isinstance(c, list):
                for x in c:
                    walk(x)

    if bare and isinstance(src, str) and "${{" not in src and src.strip():
        exprs = [src]
    else:
        exprs = expressions(src)
    for e in exprs:
        walk(parse(e))
    return out
