"""Deterministic execution of a system dynamics model specification.

A specification is plain data (JSON). Stocks carry an initial value and a net-rate
equation; every other variable is an instantaneous function of stocks, time and other
variables. Integration is explicit Euler on a fixed step, the default of the common
system dynamics packages, with time computed from an integer step counter.
"""

from __future__ import annotations

import copy
import json
import math
from collections import deque
from pathlib import Path

from .expr import SpecError, base_functions, clean_points, compile_expression, _interp

SCHEMA = "system2planner-sd-spec/1"
KINDS = {"stock", "flow", "aux", "constant", "lookup"}
ROLES = {"decision", "exogenous", "endogenous", "performance"}
STATUSES = {"stated", "figure", "model_file", "inferred", "assumed", "missing"}


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def is_file_backend(spec):
    return (spec.get("backend") or {}).get("type") == "vensim"


def make_model(spec):
    """Native model, or the author's model file when the spec declares one."""
    if is_file_backend(spec):
        from .vensim import VensimModel
        return VensimModel(spec)
    return Model(spec)


def apply_overrides(spec, overrides):
    """Return a copy of `spec` with scenario overrides applied.

    A number or expression string replaces a variable's equation (for a stock, its
    initial value); a list of points replaces a lookup table; the special key `_time`
    updates the time settings.
    """
    new = copy.deepcopy(spec)
    if is_file_backend(spec):
        merged = dict(new.get("_overrides") or {})
        for name, value in (overrides or {}).items():
            if name == "_time":
                new["time"].update(value)
            elif name not in new["variables"]:
                raise SpecError(f"override names an unknown variable '{name}'")
            else:
                merged[name] = value
        new["_overrides"] = merged
        return new
    for name, value in (overrides or {}).items():
        if name == "_time":
            new["time"].update(value)
            continue
        if name not in new["variables"]:
            raise SpecError(f"override names an unknown variable '{name}'")
        variable = new["variables"][name]
        if variable["kind"] == "lookup":
            variable["points"] = value["points"] if isinstance(value, dict) else value
        elif variable["kind"] == "stock":
            if isinstance(value, dict):
                variable.update(value)
            else:
                variable["initial"] = value
        else:
            variable["equation"] = value
    return new


class Model:
    def __init__(self, spec):
        self.spec = spec
        variables = spec.get("variables")
        if not isinstance(variables, dict) or not variables:
            raise SpecError("specification has no variables")
        time = spec.get("time") or {}
        try:
            self.start, self.stop = float(time["start"]), float(time["stop"])
            self.dt = float(time["dt"])
        except (KeyError, TypeError, ValueError) as error:
            raise SpecError("time needs numeric start, stop and dt") from error
        if self.dt <= 0 or self.stop <= self.start:
            raise SpecError("time needs dt > 0 and stop > start")
        if str(time.get("method", "euler")).lower() != "euler":
            raise SpecError("only Euler integration is supported")
        self.saveper = float(time.get("saveper", self.dt))

        self.lookups, self.stocks, self.others = {}, [], []
        for name, variable in variables.items():
            if not name.isidentifier() or name != name.lower():
                raise SpecError(f"'{name}': variable names must be lower-case identifiers")
            kind = variable.get("kind")
            if kind not in KINDS:
                raise SpecError(f"{name}: kind must be one of {sorted(KINDS)}")
            if kind == "lookup":
                self.lookups[name] = clean_points(variable.get("points"), name)
            elif kind == "stock":
                self.stocks.append(name)
            else:
                self.others.append(name)
        names = set(self.stocks) | set(self.others)
        counter, self.tables = [0], dict(self.lookups)
        self.code, self.initial, self.sites = {}, {}, {}

        def build(source, owner):
            compiled = compile_expression(source, owner, names, set(self.lookups), counter,
                                          self.tables)
            for site in compiled.sites:
                self.sites[site.key] = site
            return compiled

        for name in self.stocks + self.others:
            variable = variables[name]
            if "equation" not in variable:
                raise SpecError(f"{name}: missing equation")
            self.code[name] = build(variable["equation"], name)
            if variable["kind"] == "stock":
                if "initial" not in variable:
                    raise SpecError(f"{name}: stock needs an initial value")
                self.initial[name] = build(variable["initial"], name + ".initial")
        self.order = self._order()

    def _order(self):
        """Topological order of non-stock variables over same-time dependencies."""
        pending = {n: {d for d in self.code[n].deps if d in self.code and d not in self.stocks}
                   for n in self.others}
        order = []
        while pending:
            ready = sorted(n for n, deps in pending.items() if not deps)
            if not ready:
                cycle = sorted(pending)
                raise SpecError("algebraic loop without a stock or delay among: "
                                + ", ".join(cycle[:12]))
            for name in ready:
                order.append(name)
                del pending[name]
            for deps in pending.values():
                deps.difference_update(ready)
        return order

    # ------------------------------------------------------------------ execution
    def _environment(self, values, state_output, clock):
        env = base_functions()

        def step(height, start):
            return height if clock["time"] >= start - 1e-12 else 0.0

        def pulse(start, width):
            return 1.0 if start - 1e-12 <= clock["time"] < start + max(width, self.dt) - 1e-12 \
                else 0.0

        def ramp(slope, start, end):
            now = clock["time"]
            return 0.0 if now <= start else slope * (min(now, end) - start)

        env.update({
            "V": values, "T": clock, "S": state_output,
            "_lookup": lambda table, x: _interp(self.tables[table], x),
            "_inline": lambda table, x: _interp(self.tables[table], x),
            "_step": step, "_pulse": pulse, "_ramp": ramp,
        })
        return env

    def _eval(self, compiled, env, owner):
        try:
            value = eval(compiled.code, env)  # noqa: S307 - whitelisted AST only
        except SpecError:
            raise
        except ZeroDivisionError as error:
            raise SpecError(f"{owner}: division by zero at time {env['T']['time']:g}") from error
        except (ValueError, OverflowError, TypeError) as error:
            raise SpecError(f"{owner}: {error} at time {env['T']['time']:g}") from error
        value = float(value)
        if not math.isfinite(value):
            raise SpecError(f"{owner}: non-finite value at time {env['T']['time']:g}")
        return value

    def run(self, record=None, snapshots=None):
        """Simulate and return {'time': [...], name: [...]} at the save interval.

        `snapshots` is an optional list of times at which the full internal state is kept
        for structural analysis.
        """
        steps = int(round((self.stop - self.start) / self.dt))
        save_every = max(1, int(round(self.saveper / self.dt)))
        clock = {"time": self.start, "time_step": self.dt, "initial_time": self.start,
                 "final_time": self.stop}
        state, outputs = {}, {}
        values = _Lazy()
        env = self._environment(values, lambda key: outputs[key], clock)

        # Initialization: resolve initial values by need, detecting circular definitions.
        visiting = []

        def resolve(name):
            if name in visiting:
                raise SpecError("circular initialization: " + " -> ".join(visiting + [name]))
            visiting.append(name)
            compiled = self.initial[name] if name in self.initial else self.code[name]
            value = self._eval(compiled, env, name)
            visiting.pop()
            return value

        def initial_output(key):
            if key in visiting:
                raise SpecError("circular initialization through " + key)
            visiting.append(key)
            site = self.sites[key]
            delay = self._eval(site.delay, env, key)
            if delay <= 0:
                raise SpecError(f"{key}: delay time must be positive")
            first = self._eval(site.initial if site.initial is not None else site.input, env, key)
            visiting.pop()
            kind = site.kind
            if kind == "delay_fixed":
                state[key] = {"history": deque(), "initial": first, "delay": delay}
            elif kind == "delay1":
                state[key] = {"levels": [first * delay], "delay": delay}
            elif kind == "delay3":
                state[key] = {"levels": [first * delay / 3.0] * 3, "delay": delay}
            elif kind == "smooth":
                state[key] = {"levels": [first], "delay": delay}
            else:
                state[key] = {"levels": [first] * 3, "delay": delay}
            return first

        values.resolver = resolve
        outputs = _Lazy()
        outputs.resolver = initial_output
        env["S"] = lambda key: outputs[key]
        for name in self.stocks + self.order:
            values[name]
        for key in self.sites:
            outputs[key]
        values.resolver = outputs.resolver = None

        columns = record or (self.stocks + self.order)
        result = {"time": []}
        result.update({name: [] for name in columns})
        kept = {}
        wanted = sorted(snapshots or [])
        for index in range(steps + 1):
            clock["time"] = self.start + index * self.dt
            for name in self.order:
                values[name] = self._eval(self.code[name], env, name)
            if index % save_every == 0 or index == steps:
                result["time"].append(clock["time"])
                for name in columns:
                    result[name].append(values[name])
            while wanted and clock["time"] >= wanted[0] - 1e-9:
                kept[wanted.pop(0)] = {"time": clock["time"], "values": dict(values),
                                       "outputs": dict(outputs)}
            if index == steps:
                break
            rates = {name: self._eval(self.code[name], env, name) for name in self.stocks}
            updates = {}
            for key, site in self.sites.items():
                updates[key] = (self._eval(site.input, env, key),
                                self._eval(site.delay, env, key))
            for key, (value, delay) in updates.items():
                if delay <= 0:
                    raise SpecError(f"{key}: delay time must be positive")
                outputs[key] = self._advance(self.sites[key].kind, state[key], value, delay)
            for name in self.stocks:
                values[name] += self.dt * rates[name]
                if not math.isfinite(values[name]):
                    raise SpecError(f"{name}: non-finite stock at time {clock['time']:g}")
        if snapshots is not None:
            result["_snapshots"] = kept
        return result

    def _advance(self, kind, memory, value, delay):
        """Update one hidden state by a step and return its next output."""
        dt = self.dt
        if kind == "delay_fixed":
            memory["history"].append(value)
            lag = max(1, int(round(delay / dt)))
            history = memory["history"]
            while len(history) > lag + 1:
                history.popleft()
            return history[-lag] if len(history) >= lag else memory["initial"]
        levels = memory["levels"]
        if kind in ("delay1", "delay3"):
            stage = delay / len(levels)
            inflow = value
            for i, level in enumerate(levels):
                outflow = level / stage
                levels[i] = level + dt * (inflow - outflow)
                inflow = outflow
            return levels[-1] / stage
        stage = delay / len(levels)
        target = value
        for i, level in enumerate(levels):
            levels[i] = level + dt * (target - level) / stage
            target = level
        return levels[-1]

    # ------------------------------------------------------------------ structure
    def evaluate_at(self, snapshot, pinned):
        """Recompute instantaneous variables from a saved state with some values pinned.

        Stocks and delay outputs keep their saved values unless pinned. Returns all
        values plus the net rate of every stock under the key ('rate', name).
        """
        values = dict(snapshot["values"])
        values.update(pinned)
        clock = {"time": snapshot["time"], "time_step": self.dt, "initial_time": self.start,
                 "final_time": self.stop}
        outputs = snapshot["outputs"]
        env = self._environment(values, lambda key: outputs[key], clock)
        for name in self.order:
            if name not in pinned:
                values[name] = self._eval(self.code[name], env, name)
        for name in self.stocks:
            values[("rate", name)] = self._eval(self.code[name], env, name)
        return values

    def influence_graph(self):
        """Edges a -> b when b's equation (or net rate, or delay input) mentions a."""
        edges = {name: set() for name in self.stocks + self.others}
        for name, compiled in self.code.items():
            for source in compiled.all_names:
                edges[source].add(name)
        return edges


class _Lazy(dict):
    """Dictionary that computes missing entries through a resolver during start-up."""

    resolver = None

    def __missing__(self, key):
        if self.resolver is None:
            raise KeyError(key)
        value = self.resolver(key)
        self[key] = value
        return value


def simulate(spec, overrides=None, record=None):
    return make_model(apply_overrides(spec, overrides)).run(record=record)
