"""Restricted expression language for system dynamics model specifications.

Equations are Python-syntax arithmetic over snake_case variable names plus a fixed set
of system dynamics functions. Nothing else is executable: every expression is parsed
into an AST, checked against a whitelist and rewritten before compilation.

Stateful functions (delays and smooths) hold hidden stocks. Their output is read from
state, so they break algebraic loops exactly as an explicit stock would.
"""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass, field

TIME_NAMES = {"time", "time_step", "initial_time", "final_time"}
STATEFUL = {"delay_fixed": (2, 3), "delay1": (2, 3), "delay3": (2, 3),
            "smooth": (2, 3), "smooth3": (2, 3)}
PURE_ARITY = {
    "if_then_else": (3, 3), "min": (2, None), "max": (2, None), "abs": (1, 1),
    "exp": (1, 1), "ln": (1, 1), "log10": (1, 1), "log": (2, 2), "sqrt": (1, 1),
    "sin": (1, 1), "cos": (1, 1), "tan": (1, 1), "integer": (1, 1), "modulo": (2, 2),
    "zidz": (2, 2), "xidz": (3, 3), "step": (2, 2), "pulse": (2, 2), "ramp": (3, 3),
    "lookup": (2, 2), "with_lookup": (2, 2),
}
ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.Call, ast.Name,
    ast.Constant, ast.IfExp, ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow,
    ast.Mod, ast.USub, ast.UAdd, ast.Not, ast.And, ast.Or, ast.Lt, ast.LtE, ast.Gt,
    ast.GtE, ast.Eq, ast.NotEq, ast.List, ast.Tuple,
)


class SpecError(ValueError):
    """A model specification cannot be compiled or executed."""


@dataclass
class Site:
    """One call site of a stateful function inside a variable's equation."""

    key: str
    kind: str
    input: "Compiled"
    delay: "Compiled"
    initial: "Compiled | None"


@dataclass
class Compiled:
    source: str
    code: object
    tree: ast.AST
    deps: set = field(default_factory=set)       # same-time dependencies
    all_names: set = field(default_factory=set)  # every variable mentioned
    sites: list = field(default_factory=list)
    lookups: set = field(default_factory=set)


def _interp(points, x):
    """Piecewise-linear lookup that holds its end values outside the table."""
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]
    lo, hi = 0, len(points) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if points[mid][0] <= x:
            lo = mid
        else:
            hi = mid
    (x0, y0), (x1, y1) = points[lo], points[hi]
    return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def clean_points(points, where):
    try:
        pts = [(float(x), float(y)) for x, y in points]
    except (TypeError, ValueError) as error:
        raise SpecError(f"{where}: lookup points must be [x, y] number pairs") from error
    if len(pts) < 2 or any(b[0] < a[0] for a, b in zip(pts, pts[1:])):
        raise SpecError(f"{where}: lookup needs at least two points with non-decreasing x")
    return pts


class _Rewriter(ast.NodeTransformer):
    def __init__(self, owner, variables, lookups, counter, tables):
        self.owner, self.variables, self.lookups = owner, variables, lookups
        self.counter, self.tables = counter, tables
        self.deps, self.all_names, self.sites, self.used_lookups = set(), set(), [], set()

    def fail(self, message):
        raise SpecError(f"{self.owner}: {message}")

    def generic_visit(self, node):
        if not isinstance(node, ALLOWED_NODES):
            self.fail(f"unsupported syntax '{type(node).__name__}'")
        return super().generic_visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            self.fail(f"only numeric literals are allowed, found {node.value!r}")
        return node

    def visit_Name(self, node):
        name = node.id
        if name in TIME_NAMES:
            return ast.copy_location(
                ast.Subscript(ast.Name("T", ast.Load()), ast.Constant(name), ast.Load()), node)
        if name in self.lookups:
            self.fail(f"lookup table '{name}' must be used as lookup({name}, x)")
        if name not in self.variables:
            self.fail(f"undefined variable '{name}'")
        self.deps.add(name)
        self.all_names.add(name)
        return ast.copy_location(
            ast.Subscript(ast.Name("V", ast.Load()), ast.Constant(name), ast.Load()), node)

    def visit_Call(self, node):
        if not isinstance(node.func, ast.Name) or node.keywords:
            self.fail("function calls must be plain positional calls")
        name, args = node.func.id, node.args
        if name in STATEFUL:
            low, high = STATEFUL[name]
            if not low <= len(args) <= high:
                self.fail(f"{name} takes {low} to {high} arguments")
            index = self.counter[0]
            self.counter[0] += 1
            key = f"{self.owner}#{index}"
            parts = [compile_expression(ast.unparse(a), key, self.variables, self.lookups,
                                        self.counter, self.tables) for a in args]
            for part in parts:
                self.all_names |= part.all_names
                self.sites += part.sites
                self.used_lookups |= part.lookups
            self.sites.append(Site(key, name, parts[0], parts[1],
                                   parts[2] if len(parts) == 3 else None))
            return ast.copy_location(
                ast.Call(ast.Name("S", ast.Load()), [ast.Constant(key)], []), node)
        if name not in PURE_ARITY:
            self.fail(f"unknown function '{name}'")
        low, high = PURE_ARITY[name]
        if len(args) < low or (high is not None and len(args) > high):
            self.fail(f"{name} takes {low}{'' if high == low else '+'} arguments")
        if name == "lookup":
            if not isinstance(args[0], ast.Name) or args[0].id not in self.lookups:
                self.fail("lookup(table, x) needs a declared lookup table as first argument")
            self.used_lookups.add(args[0].id)
            return ast.copy_location(ast.Call(
                ast.Name("_lookup", ast.Load()),
                [ast.Constant(args[0].id), self.visit(args[1])], []), node)
        if name == "with_lookup":
            try:
                points = clean_points(ast.literal_eval(args[1]), self.owner)
            except (ValueError, SyntaxError) as error:
                self.fail(f"with_lookup(x, [[x1, y1], ...]) needs literal points: {error}")
            table = f"__inline_{len(self.tables)}"
            self.tables[table] = points
            return ast.copy_location(ast.Call(
                ast.Name("_inline", ast.Load()),
                [ast.Constant(table), self.visit(args[0])], []), node)
        return ast.copy_location(ast.Call(
            ast.Name("_" + name, ast.Load()), [self.visit(a) for a in args], []), node)


def compile_expression(source, owner, variables, lookups, counter=None, tables=None):
    """Compile one equation. `variables` and `lookups` are the declared names.

    `counter` numbers stateful call sites and `tables` collects inline lookup tables;
    pass the same objects for every equation of one model.
    """
    text = str(source).strip()
    if not text:
        raise SpecError(f"{owner}: empty equation")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as error:
        raise SpecError(f"{owner}: cannot parse '{text}': {error.msg}") from error
    rewriter = _Rewriter(owner, variables, lookups, counter if counter is not None else [0],
                         tables if tables is not None else {})
    new_tree = ast.fix_missing_locations(rewriter.visit(ast.parse(text, mode="eval")))
    return Compiled(text, compile(new_tree, f"<{owner}>", "eval"), tree, rewriter.deps,
                    rewriter.all_names, rewriter.sites, rewriter.used_lookups)


def _if_then_else(condition, a, b):
    return a if condition else b


def _zidz(a, b):
    return 0.0 if b == 0 else a / b


def _xidz(a, b, x):
    return x if b == 0 else a / b


def _integer(x):
    return float(math.trunc(x))


def _log(x, base):
    return math.log(x) / math.log(base)


def base_functions():
    """Pure functions. Time-dependent ones are bound by the engine."""
    return {
        "_if_then_else": _if_then_else, "_min": min, "_max": max, "_abs": abs,
        "_exp": math.exp, "_ln": math.log, "_log10": math.log10, "_log": _log,
        "_sqrt": math.sqrt, "_sin": math.sin, "_cos": math.cos, "_tan": math.tan,
        "_integer": _integer, "_modulo": math.fmod, "_zidz": _zidz, "_xidz": _xidz,
        "__builtins__": {},
    }
