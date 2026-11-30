"""Behavior and policy reproduction against reported results (verification levels 3, 4).

A target is one reported result: a value, a curve, a difference between two experiments
or an ordering of experiments. Level 3 targets describe the base run; level 4 targets
describe the policy experiments a paper reports.
"""

from __future__ import annotations

import ast
import math

from .expr import SpecError
from concurrent.futures import ThreadPoolExecutor

from .model import apply_overrides, is_file_backend, make_model

_FUNCTIONS = {"min": min, "max": max, "abs": abs,
              "if_then_else": lambda condition, a, b: a if condition else b}


def _value_at(run, expression, time):
    """Linear interpolation of a variable, or an arithmetic expression of variables."""
    times = run["time"]
    if time < times[0] - 1e-9 or time > times[-1] + 1e-9:
        raise SpecError(f"time {time:g} is outside the simulated range")
    hi = next((i for i, t in enumerate(times) if t >= time - 1e-9), len(times) - 1)
    lo = max(hi - 1, 0)
    weight = 0.0 if times[hi] == times[lo] else (time - times[lo]) / (times[hi] - times[lo])
    weight = min(max(weight, 0.0), 1.0)
    if abs(times[hi] - time) < 1e-9:
        lo, weight = hi, 0.0

    def column(name):
        if name not in run:
            raise SpecError(f"unknown variable '{name}' in target")
        return run[name][lo] + weight * (run[name][hi] - run[name][lo])

    tree = ast.parse(str(expression), mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Name, ast.Constant,
                                 ast.Call, ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div,
                                 ast.Pow, ast.USub, ast.UAdd, ast.Compare, ast.IfExp, ast.Lt,
                                 ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.BoolOp,
                                 ast.And, ast.Or, ast.Not)):
            raise SpecError(f"unsupported target expression '{expression}'")
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) not in _FUNCTIONS:
            raise SpecError(f"unsupported function in target expression '{expression}'")
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} - set(_FUNCTIONS)
    scope = {name: column(name) for name in names}
    return float(eval(compile(tree, "<target>", "eval"),  # noqa: S307 - whitelisted AST
                      {"__builtins__": {}, **_FUNCTIONS}, scope))


def _allowed(reference, tolerance):
    tolerance = tolerance or {}
    return max(float(tolerance.get("abs", 0.0)), float(tolerance.get("rel", 0.0)) * abs(reference))


def run_experiments(spec, experiments):
    """Simulate every experiment. Returns ({id: run}, {id: error message})."""
    runs, errors = {}, {}

    def one(experiment):
        try:
            runs[experiment["id"]] = make_model(
                apply_overrides(spec, experiment.get("overrides"))).run()
        except SpecError as error:
            errors[experiment["id"]] = str(error)

    # Author model files run in separate processes, so experiments can run side by side.
    with ThreadPoolExecutor(max_workers=4 if is_file_backend(spec) else 1) as pool:
        list(pool.map(one, experiments))
    return runs, errors


def evaluate_target(target, runs, errors):
    """Score one target. Returns a result row with `passed` and a normalized error."""
    row = {"id": target.get("id"), "kind": target.get("kind"), "level": target.get("level"),
           "split": target.get("split", "dev"), "experiment": target.get("experiment"),
           "variable": target.get("variable"), "where": (target.get("source") or {}).get("where")}
    try:
        kind = target["kind"]
        needed = list(target.get("experiments") or [target["experiment"]])
        if target.get("reference"):
            needed.append(target["reference"])
        for experiment in needed:
            if experiment in errors:
                raise SpecError(f"experiment '{experiment}' failed: {errors[experiment]}")
            if experiment not in runs:
                raise SpecError(f"unknown experiment '{experiment}'")
        variable = target["variable"]
        if kind in ("point", "series"):
            points = target["points"] if kind == "series" else [[target["time"], target["value"]]]
            run = runs[target["experiment"]]
            details, worst, inside = [], 0.0, 0
            for time, reference in points:
                simulated = _value_at(run, variable, float(time))
                allowed = _allowed(float(reference), target.get("tolerance"))
                error = abs(simulated - float(reference))
                ratio = error / allowed if allowed > 0 else (0.0 if error == 0 else math.inf)
                worst = max(worst, ratio)
                inside += ratio <= 1.0
                details.append([float(time), float(reference), simulated])
            share = inside / len(points)
            row.update(points=details, normalized_error=worst, share_within=share,
                       passed=share >= float(target.get("min_share", 1.0 if kind == "point"
                                                        else 0.95)))
        elif kind == "difference":
            time = float(target["time"])
            delta = _value_at(runs[target["experiment"]], variable, time) - \
                _value_at(runs[target["reference"]], variable, time)
            row["simulated"] = delta
            if "value" in target:
                allowed = _allowed(float(target["value"]), target.get("tolerance"))
                error = abs(delta - float(target["value"]))
                ratio = error / allowed if allowed > 0 else (0.0 if error == 0 else math.inf)
                row.update(reported=float(target["value"]), normalized_error=ratio,
                           passed=ratio <= 1.0)
            else:
                sign = "+" if delta > 0 else "-" if delta < 0 else "0"
                row.update(reported=target["sign"], observed=sign, passed=sign == target["sign"],
                           normalized_error=0.0 if sign == target["sign"] else math.inf)
        elif kind == "ordering":
            time = float(target["time"])
            values = [_value_at(runs[e], variable, time) for e in target["experiments"]]
            ordered = all(a >= b for a, b in zip(values, values[1:])) \
                if target.get("order", "descending") == "descending" \
                else all(a <= b for a, b in zip(values, values[1:]))
            row.update(simulated=values, passed=ordered,
                       normalized_error=0.0 if ordered else math.inf)
        else:
            raise SpecError(f"unknown target kind '{kind}'")
    except (SpecError, KeyError, ValueError, TypeError, SyntaxError) as error:
        row.update(passed=False, normalized_error=None, error=f"{type(error).__name__}: {error}")
    return row


def evaluate_targets(spec, experiments, targets, split=None, simulated=None):
    """Levels 3 and 4. `split` restricts scoring to 'dev' or 'holdout' targets.

    `simulated` is an optional (runs, errors) pair from run_experiments, so one set of runs
    can be scored for several splits.
    """
    runs, errors = simulated or run_experiments(spec, experiments)
    chosen = [t for t in targets if split in (None, "all") or t.get("split", "dev") == split]
    rows = [evaluate_target(t, runs, errors) for t in chosen]
    summary = {}
    for level in (3, 4):
        scored = [r for r in rows if r.get("level") == level]
        summary[f"level{level}"] = {
            "targets": len(scored), "passed_targets": sum(bool(r["passed"]) for r in scored),
            "passed": bool(scored) and all(r["passed"] for r in scored)}
    return {"experiment_errors": errors, "targets": rows, **summary}, runs
