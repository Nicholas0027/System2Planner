"""Backend for papers that come with an author model file (Vensim .mdl).

The specification then holds metadata only: the variables a planner or a test needs,
each mapped to the author's variable by `source_name` ("Name" or "Name[SUB,...]"). The
equations are the author's, executed through PySD in a separate process, so nothing is
re-transcribed. PySD runs with the current Python unless SDKIT_PYSD_PYTHON names another
interpreter.

  "backend": {"type": "vensim", "file": "source/files/model.mdl"}
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .expr import SpecError

HERE = Path(__file__).resolve().parent
PYSD_PYTHON = Path(os.environ.get("SDKIT_PYSD_PYTHON", sys.executable))


def resolve(path):
    """Model files are relative to the working directory or to SDKIT_BASE."""
    candidates = [Path(path)]
    if os.environ.get("SDKIT_BASE"):
        candidates.append(Path(os.environ["SDKIT_BASE"]) / path)
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    raise SpecError(f"model file not found: {path}")


def call(request, timeout=1800):
    try:
        process = subprocess.run([str(PYSD_PYTHON), str(HERE / "vensim_runner.py")],
                                 input=json.dumps(request), capture_output=True, text=True,
                                 timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise SpecError("author model run timed out") from error
    try:
        result = json.loads(process.stdout)
    except json.JSONDecodeError as error:
        raise SpecError(f"author model runner failed: {process.stderr[-500:]}") from error
    if not result.get("ok"):
        raise SpecError(f"author model: {result.get('error')}")
    return result


def describe_file(path):
    return call({"action": "describe", "file": str(resolve(path))})


class VensimModel:
    """Same interface as sdkit.model.Model for the parts the tests and server use."""

    def __init__(self, spec):
        self.spec = spec
        self.file = resolve(spec["backend"]["file"])
        time = spec.get("time") or {}
        try:
            self.start, self.stop = float(time["start"]), float(time["stop"])
            self.dt = float(time["dt"])
        except (KeyError, TypeError, ValueError) as error:
            raise SpecError("time needs numeric start, stop and dt (as in the model file)") \
                from error
        self.saveper = float(time.get("saveper", self.dt))
        variables = spec.get("variables") or {}
        self.source = {}
        for name, variable in variables.items():
            if variable.get("kind") == "lookup":
                continue
            if not variable.get("source_name"):
                raise SpecError(f"{name}: variables of a model-file backend need source_name")
            self.source[name] = variable["source_name"]
        self.stocks = [n for n in self.source if variables[n].get("kind") == "stock"]
        self.others = [n for n in self.source if n not in self.stocks]
        self.order = self.others
        self.lookups, self.code, self.initial, self.sites = {}, {}, {}, {}
        self.adapters = []

    def run(self, record=None, snapshots=None):
        names = list(record or self.source)
        params = {}
        for name, value in (self.spec.get("_overrides") or {}).items():
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise SpecError(f"override of {name} must be a number for a model-file backend")
            params[self.source[name]] = value
        result = call({"action": "run", "file": str(self.file), "params": params,
                       "time": {"final_time": self.stop, "time_step": self.dt,
                                "saveper": self.saveper},
                       "columns": sorted({self.source[n] for n in names})})
        self.adapters = result.get("adapters", [])
        output = {"time": result["time"]}
        for name in names:
            output[name] = result["columns"][self.source[name]]
        if snapshots is not None:
            output["_snapshots"] = {}
        return output


def read_cin(path, model_file):
    """Parse a Vensim scenario file (name=value lines) into exact model names.

    Names are matched case-insensitively against the model file, as Vensim does.
    Returns ({"Exact Name[SUB]": value}, [unmatched names]).
    """
    names = {row["Real Name"].lower(): row["Real Name"]
             for row in describe_file(model_file)["variables"]}
    params, unknown = {}, []
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or "=" not in line or line.startswith(("{", ":")):
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        base, _, subscript = key.partition("[")
        real = names.get(" ".join(base.split()).lower())
        if real is None:
            unknown.append(base.strip())
            continue
        try:
            params[real + ("[" + subscript if subscript else "")] = float(value)
        except ValueError:
            unknown.append(key)
    return params, unknown
