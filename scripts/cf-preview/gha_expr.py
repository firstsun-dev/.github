"""Minimal evaluator for the GitHub Actions expression subset used by this repository's workflows.

Scope (fail-closed — anything outside this subset raises Unsupported):
  * literals: 'strings' (with '' escapes), integers, true / false / null
  * context access: a.b.c, a['b'], a.b-c
  * operators: ( ) ! == != && ||  (case-insensitive string equality, null == '' / non-numeric string; other mixed-type equality raises Unsupported)
  * functions: fromJSON, toJSON, format, success, failure, cancelled, always
Status functions read ctx['_status'] ('success' | 'failure' | 'cancelled' | 'skipped' or a set of active statuses);
an `if:` without any status function gets GitHub's implicit `success() &&`.
"""
import functools
import json
import re


class Unsupported(Exception):
    """The expression uses syntax or a function outside the supported subset."""


class ExprError(Exception):
    """The expression is supported but would fail at run time (e.g. fromJSON of invalid JSON)."""


_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<str>'(?:[^']|'')*')
  | (?P<num>-?\d+(?![.\deExX]))
  | (?P<op>==|!=|&&|\|\||[!()\[\],.])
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
            out.append(("lit", int(text)))
        elif kind == "ident" and text in ("true", "false", "null"):
            out.append(("lit", {"true": True, "false": False, "null": None}[text]))
        else:
            out.append((kind, text))
    return out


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
        e = self.eq()
        while self.peek("&&"):
            self.i += 1
            e = ("bin", "&&", e, self.eq())
        return e

    def eq(self):
        e = self.unary()
        while self.peek("==", "!="):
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
                return ("call", val.lower(), tuple(args))
            return ("ctx", val)
        raise Unsupported(f"unexpected token {val!r}")

    def postfix(self, e):
        while True:
            if self.peek("."):
                self.i += 1
                kind, val = self.t[self.i] if self.i < len(self.t) else (None, None)
                if kind != "ident":
                    raise Unsupported("expected a property name after '.'")
                self.i += 1
                e = ("prop", e, val)
            elif self.peek("["):
                self.i += 1
                idx = self.or_()
                self.take("]")
                e = ("idx", e, idx)
            else:
                return e


@functools.lru_cache(maxsize=None)
def parse(src):
    return _Parser(_tokens(src)).parse()


def truthy(v):
    return v not in (None, False, "", 0)


_NUM_STR = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$|^0[xX][0-9a-fA-F]+$")


def _eq(a, b):
    if isinstance(a, str) and isinstance(b, str):
        return a.lower() == b.lower()
    if a is None and b is None:
        return True
    if type(a) is type(b):
        return a is b if isinstance(a, (dict, list)) else a == b
    if isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
        return False
    if a is None or b is None:
        other = b if a is None else a
        if isinstance(other, str):
            s = other.strip()
            if s == "":
                return True
            if _NUM_STR.match(s):
                raise Unsupported(f"mixed-type equality (null vs numeric string {other!r}) is not supported")
            return False
    raise Unsupported(f"mixed-type equality ({type(a).__name__} vs {type(b).__name__}) is not supported")


def to_str(v):
    if v is None:
        return ""
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (dict, list)):
        return json.dumps(v, indent=2)
    return str(v)


def _get(obj, name):
    if isinstance(obj, dict) and isinstance(name, str):
        if name in obj:
            return obj[name]
        low = name.lower()
        return next((v for k, v in obj.items() if isinstance(k, str) and k.lower() == low), None)
    return None


def _status_is(ctx, want):
    st = ctx.get("_status", "success")
    return want in st if isinstance(st, (set, frozenset)) else st == want


def _call(name, args, ctx):
    if name in ("success", "failure", "cancelled"):
        return _status_is(ctx, name)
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
        return re.sub(r"\{\{|\}\}|\{(\d+)\}", lambda m: m.group(0)[0] if m.group(1) is None else to_str(args[1 + int(m.group(1))]), fmt)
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
    return _eq(a, b) if op == "==" else not _eq(a, b)


def evaluate(src, ctx):
    """Value of a bare expression (no ${{ }})."""
    return _ev(parse(src), ctx)


_TEMPLATE = re.compile(r"\$\{\{((?:'[^']*'|[^'])*?)\}\}", re.S)


def _checked(value):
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
    """A workflow value as GitHub would see it: a lone ${{ }} keeps its type, else interpolates as string."""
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
    """Static context paths read by a workflow value; bare=True treats the whole string as an expression."""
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
        if n[0] == "call":
            for a in n[2]:
                walk(a)
            return
        for c in n[1:]:
            if isinstance(c, tuple):
                walk(c)

    exprs = [src] if bare and isinstance(src, str) and "${{" not in src and src.strip() else expressions(src)
    for e in exprs:
        walk(parse(e))
    return out
