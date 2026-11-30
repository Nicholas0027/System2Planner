"""Dimensional consistency of a model specification.

Units are free-text names combined with *, / and ^ (for example "vehicle/year").
A numeric literal is treated as a wildcard that adopts whatever dimension its context
needs, because papers routinely embed dimensional constants in equations.
"""

from __future__ import annotations

import ast
import re

from .expr import STATEFUL, SpecError

WILD = "wild"
DIMENSIONLESS = {"", "1", "dmnl", "dimensionless", "unitless", "fraction", "-", "%",
                 "percent", "index", "ratio", "none"}
_TOKEN = re.compile(r"\s*([*/()^]|[^*/()^]+)")


def _name(token):
    text = " ".join(token.strip().lower().split())
    if text in DIMENSIONLESS:
        return None
    if len(text) > 3 and text.endswith("s") and not text.endswith("ss"):
        text = text[:-1]
    return text


def parse_units(text):
    """Parse a unit string into {base: power}; None stands for 'not declared'."""
    if text is None:
        return None
    tokens = [t for t in _TOKEN.findall(str(text)) if t.strip()]
    position = 0

    def atom():
        nonlocal position
        if position >= len(tokens):
            raise SpecError(f"cannot parse units '{text}'")
        token = tokens[position]
        position += 1
        if token == "(":
            value = product()
            if position >= len(tokens) or tokens[position] != ")":
                raise SpecError(f"unbalanced parentheses in units '{text}'")
            position += 1
        elif token in "*/^)":
            raise SpecError(f"cannot parse units '{text}'")
        else:
            name = _name(token)
            value = {} if name is None else {name: 1.0}
        if position < len(tokens) and tokens[position] == "^":
            position += 1
            try:
                power = float(tokens[position])
            except (IndexError, ValueError) as error:
                raise SpecError(f"bad exponent in units '{text}'") from error
            position += 1
            value = {k: v * power for k, v in value.items()}
        return value

    def product():
        nonlocal position
        value = atom()
        while position < len(tokens) and tokens[position] in "*/":
            operator = tokens[position]
            position += 1
            value = combine(value, atom(), 1 if operator == "*" else -1)
        return value

    if not tokens:
        return {}
    result = product()
    if position != len(tokens):
        raise SpecError(f"cannot parse units '{text}'")
    return result


def combine(a, b, sign=1):
    if a == WILD or b == WILD:
        return WILD
    out = dict(a)
    for key, power in b.items():
        out[key] = out.get(key, 0.0) + sign * power
    return {k: v for k, v in out.items() if abs(v) > 1e-9}


def same(a, b):
    return a == WILD or b == WILD or a is None or b is None or \
        {k: round(v, 6) for k, v in a.items()} == {k: round(v, 6) for k, v in b.items()}


def show(dim):
    if dim == WILD or dim is None:
        return "?"
    if not dim:
        return "dimensionless"
    top = [k if abs(v - 1) < 1e-9 else f"{k}^{v:g}" for k, v in sorted(dim.items()) if v > 0]
    bottom = [k if abs(v + 1) < 1e-9 else f"{k}^{-v:g}" for k, v in sorted(dim.items()) if v < 0]
    return ("*".join(top) or "1") + ("/" + "/".join(bottom) if bottom else "")


class _Checker:
    def __init__(self, declared, lookup_units, time_unit, owner, issues):
        self.declared, self.lookup_units = declared, lookup_units
        self.time, self.owner, self.issues = time_unit, owner, issues

    def note(self, message):
        self.issues.append({"variable": self.owner, "message": message})

    def together(self, dims, what):
        known = [d for d in dims if d != WILD and d is not None]
        for other in known[1:]:
            if not same(known[0], other):
                self.note(f"{what} mixes {show(known[0])} with {show(other)}")
                return WILD
        return known[0] if known else WILD

    def visit(self, node):
        if isinstance(node, ast.Expression):
            return self.visit(node.body)
        if isinstance(node, ast.Constant):
            return WILD
        if isinstance(node, ast.Name):
            if node.id in ("time", "initial_time", "final_time", "time_step"):
                return self.time
            dim = self.declared.get(node.id)
            return WILD if dim is None else dim
        if isinstance(node, ast.UnaryOp):
            return {} if isinstance(node.op, ast.Not) else self.visit(node.operand)
        if isinstance(node, ast.BoolOp):
            for value in node.values:
                self.visit(value)
            return {}
        if isinstance(node, ast.Compare):
            self.together([self.visit(node.left)] + [self.visit(c) for c in node.comparators],
                          "comparison")
            return {}
        if isinstance(node, ast.IfExp):
            self.visit(node.test)
            return self.together([self.visit(node.body), self.visit(node.orelse)], "branches")
        if isinstance(node, ast.BinOp):
            left, right = self.visit(node.left), self.visit(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub, ast.Mod)):
                return self.together([left, right], "sum")
            if isinstance(node.op, ast.Mult):
                return combine(left, right, 1)
            if isinstance(node.op, ast.Div):
                return combine(left, right, -1)
            if right not in (WILD, {}):
                self.note(f"exponent has units {show(right)}")
            if left in (WILD, {}):
                return left
            if isinstance(node.right, ast.Constant):
                return {k: v * float(node.right.value) for k, v in left.items()}
            self.note(f"variable exponent applied to a quantity in {show(left)}")
            return WILD
        if isinstance(node, ast.Call):
            return self.call(node)
        return WILD

    def call(self, node):
        name = node.func.id
        if name == "lookup":
            self.visit(node.args[1])
            return self.lookup_units.get(node.args[0].id, WILD)
        if name == "with_lookup":
            self.visit(node.args[0])
            return WILD
        args = [self.visit(a) for a in node.args]
        if name in STATEFUL:
            if args[1] not in (WILD,) and not same(args[1], self.time):
                self.note(f"{name} delay time is in {show(args[1])}, not {show(self.time)}")
            return self.together([args[0]] + args[2:], f"{name} input and initial value")
        if name == "if_then_else":
            return self.together(args[1:], "if_then_else branches")
        if name in ("min", "max"):
            return self.together(args, name)
        if name in ("abs", "integer"):
            return args[0]
        if name == "modulo":
            return self.together(args, "modulo")
        if name in ("exp", "ln", "log10", "log", "sin", "cos", "tan"):
            if args[0] not in (WILD, {}):
                self.note(f"{name} argument has units {show(args[0])}")
            return {}
        if name == "sqrt":
            return WILD if args[0] == WILD else {k: v / 2 for k, v in args[0].items()}
        if name == "zidz":
            return combine(args[0], args[1], -1)
        if name == "xidz":
            return self.together([combine(args[0], args[1], -1), args[2]], "xidz")
        if name == "step":
            return args[0]
        if name == "pulse":
            return {}
        if name == "ramp":
            return combine(args[0], self.time, 1)
        return WILD


def check_units(model):
    """Return a list of dimensional issues for a compiled Model."""
    spec = model.spec
    variables = spec["variables"]
    issues, declared, lookup_units = [], {}, {}
    time_unit = parse_units(spec["time"].get("unit", "year"))
    for name, variable in variables.items():
        try:
            dim = parse_units(variable.get("units"))
        except SpecError as error:
            issues.append({"variable": name, "message": str(error)})
            dim = None
        if variable["kind"] == "lookup":
            lookup_units[name] = WILD if dim is None else dim
        else:
            declared[name] = dim
            if dim is None:
                issues.append({"variable": name, "message": "units not declared"})
    for name in model.stocks + model.others:
        checker = _Checker(declared, lookup_units, time_unit, name, issues)
        found = checker.visit(model.code[name].tree)
        expected = declared[name]
        if name in model.stocks:
            first = _Checker(declared, lookup_units, time_unit, name + " (initial)", issues)
            start = first.visit(model.initial[name].tree)
            if expected is not None and not same(start, expected):
                first.note(f"initial value is in {show(start)}, declared {show(expected)}")
            expected = None if expected is None else combine(expected, time_unit, -1)
            label = "net rate"
        else:
            label = "equation"
        if expected is not None and not same(found, expected):
            checker.note(f"{label} is in {show(found)}, expected {show(expected)}")
    return issues
