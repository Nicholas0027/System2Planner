"""MCP server for one qualified system dynamics model.

  system2planner serve conversions/KEY/server

The server exposes the model as tools (run a scenario, compare it with a reference,
repeat an experiment of the paper), resources (specification, notes, fidelity report)
and a planning prompt. Scenario inputs are limited to variables the conversion classified
as decision or exogenous, within their recorded bounds, so the source equations stay
fixed whatever a planning agent asks for.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from .sdkit import SpecError, apply_overrides, load_json, make_model
from .sdkit.targets import _value_at


def create_server(directory):
    directory = Path(directory).resolve()
    os.environ.setdefault("SDKIT_BASE", str(directory))
    spec = load_json(directory / "spec.json")
    experiments = {e["id"]: e for e in load_json(directory / "experiments.json")["experiments"]}
    fidelity = load_json(directory / "fidelity.json")
    notes = (directory / "notes.md").read_text(encoding="utf-8") \
        if (directory / "notes.md").exists() else ""
    variables = spec["variables"]
    key = (spec.get("paper") or {}).get("key", directory.parent.name)
    server = FastMCP(f"sd_{key}")
    adjustable = {n for n, v in variables.items() if v.get("role") in ("decision", "exogenous")}

    def check_inputs(overrides):
        for name, value in (overrides or {}).items():
            if name == "_time":
                continue
            if name not in adjustable:
                raise ToolError(f"'{name}' is not a decision or exogenous input. "
                                f"Adjustable inputs: {sorted(adjustable)}")
            bounds = variables[name].get("bounds")
            if bounds and isinstance(value, (int, float)) and not isinstance(value, bool):
                low, high = bounds
                if (low is not None and value < low) or (high is not None and value > high):
                    raise ToolError(f"'{name}'={value} is outside its recorded range {bounds}")

    base_settings = (experiments.get("base") or {}).get("overrides") or {}

    def starting(base):
        """Settings of the paper experiment a scenario starts from.

        An author model file's defaults need not be the paper's base case (a technology may
        be introduced only after the horizon), so scenarios start from the paper's base
        run unless another experiment, or "none" for the bare model defaults, is named.
        """
        if base in (None, "", "none"):
            return {}
        if base not in experiments:
            if base == "base":
                return {}
            raise ToolError(f"unknown base experiment; choose from {sorted(experiments)}")
        return dict(experiments[base].get("overrides") or {})

    def simulate(overrides, outputs, times, base="base"):
        check_inputs(overrides)
        settings = starting(base)
        for name, value in (overrides or {}).items():
            if name == "_time" and isinstance(settings.get("_time"), dict):
                settings["_time"] = {**settings["_time"], **value}
            else:
                settings[name] = value
        try:
            run = make_model(apply_overrides(spec, settings)).run()
        except SpecError as error:
            raise ToolError(f"simulation failed: {error}") from error
        chosen = outputs or [n for n, v in variables.items() if v.get("role") == "performance"]
        table = {"time": times or run["time"]}
        for expression in chosen:
            try:
                table[expression] = [_value_at(run, expression, t) for t in table["time"]]
            except SpecError as error:
                raise ToolError(str(error)) from error
        return table

    @server.tool
    def describe_model() -> dict:
        """Summary of the model: source paper, time settings, inputs a planner may change,
        outcomes it reports, and how faithfully it reproduces the paper."""
        def brief(name):
            v = variables[name]
            return {"name": name, "label": v.get("label"), "units": v.get("units"),
                    "base_value": base_settings.get(name, v.get("equation"))
                    if v["kind"] != "lookup" else "lookup",
                    "bounds": v.get("bounds"), "where": (v.get("provenance") or {}).get("where")}
        return {
            "paper": spec.get("paper"), "time": spec["time"],
            "decision_inputs": [brief(n) for n, v in variables.items()
                                if v.get("role") == "decision"],
            "exogenous_inputs": [brief(n) for n, v in variables.items()
                                 if v.get("role") == "exogenous"],
            "performance_outputs": [brief(n) for n, v in variables.items()
                                    if v.get("role") == "performance"],
            "stocks": [n for n, v in variables.items() if v["kind"] == "stock"],
            "paper_experiments": [{"id": e["id"], "description": e.get("description")}
                                  for e in experiments.values()],
            "fidelity": {k: fidelity.get(k) for k in ("verdict", "statement", "behavior",
                                                     "policy", "structure_passed")},
        }

    @server.tool
    def list_variables(role: str | None = None, kind: str | None = None) -> list:
        """Variables with equations, units and provenance; filter by role or kind."""
        return [{"name": n, **{k: v.get(k) for k in ("kind", "label", "equation", "initial",
                                                     "units", "role", "provenance")}}
                for n, v in variables.items()
                if (role is None or v.get("role") == role) and (kind is None or v["kind"] == kind)]

    @server.tool
    def run_scenario(overrides: dict | None = None, outputs: list[str] | None = None,
                     times: list[float] | None = None, base: str = "base") -> dict:
        """Simulate the model with decision or exogenous inputs changed.

        overrides: {input_name: value} applied on top of the paper experiment `base`
        (default: the paper's base run; "none" for the bare model defaults). Values are
        numbers, or expressions of time for a transcribed model. outputs: variable names or
        arithmetic expressions of names (default: all performance outputs). times: report
        times (default: every saved step).
        """
        return simulate(overrides, outputs, times, base)

    @server.tool
    def compare_scenarios(policy: dict, reference: dict | None = None,
                          outputs: list[str] | None = None,
                          times: list[float] | None = None, base: str = "base") -> dict:
        """Matched comparison: the same model and horizon with and without a policy.

        Both runs start from the paper experiment `base`. Put shared future assumptions in
        both `policy` and `reference`; the difference is then attributable to the remaining
        inputs in `policy`.
        """
        a = simulate(policy, outputs, times, base)
        b = simulate(reference or {}, outputs, times, base)
        return {"time": a["time"],
                "policy": {k: v for k, v in a.items() if k != "time"},
                "reference": {k: v for k, v in b.items() if k != "time"},
                "difference": {k: [x - y for x, y in zip(a[k], b[k])]
                               for k in a if k != "time"}}

    @server.tool
    def reproduce_experiment(experiment_id: str, outputs: list[str] | None = None,
                             times: list[float] | None = None) -> dict:
        """Re-run one of the paper's own experiments exactly as the paper defines it."""
        if experiment_id not in experiments:
            raise ToolError(f"unknown experiment; choose from {sorted(experiments)}")
        try:
            run = make_model(apply_overrides(spec, experiments[experiment_id].get("overrides"))).run()
        except SpecError as error:
            raise ToolError(f"simulation failed: {error}") from error
        chosen = outputs or [n for n, v in variables.items() if v.get("role") == "performance"]
        table = {"time": times or run["time"]}
        for expression in chosen:
            table[expression] = [_value_at(run, expression, t) for t in table["time"]]
        return {"experiment": experiments[experiment_id], **table}

    @server.tool
    def fidelity_report() -> dict:
        """What the conversion verified: reproduced and unreproduced results of the paper,
        recorded assumptions and the auditor's statement. Read this before relying on an
        output."""
        return fidelity

    @server.resource(f"sd://{key}/spec")
    def specification() -> str:
        """Complete model specification (JSON)."""
        return json.dumps(spec, indent=1)

    @server.resource(f"sd://{key}/notes")
    def conversion_notes() -> str:
        """Reader, Builder and Auditor notes on the paper and its conversion."""
        return notes

    @server.prompt
    def plan_investigation(question: str) -> str:
        """Workflow for answering a planning question with this model."""
        return (
            f"Planning question: {question}\n\n"
            "1. Call describe_model and fidelity_report. Use only outputs whose reproduction "
            "was verified, and state any assumption that affects your answer.\n"
            "2. State the objective, the decision inputs you may change, the exogenous futures "
            "you will consider and the assessment horizon.\n"
            "3. For each candidate policy and each future, call compare_scenarios with a "
            "reference that shares the same future, and record outcomes and resource use.\n"
            "4. If two policies differ in more than one input, add a run that changes one "
            "input at a time before attributing the effect.\n"
            "5. Recommend a policy that holds across the futures you tested, or say which "
            "future changes the choice.")

    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="server directory with spec.json")
    create_server(parser.parse_args(argv).model).run()


if __name__ == "__main__":
    main()
