"""Execute an author's Vensim model with PySD. Run with the PySD environment's Python.

Reads one JSON request on stdin and writes one JSON response on stdout.

  {"action": "describe", "file": "..."}
  {"action": "run", "file": "...", "params": {"Name[SUB]": 1.0},
   "time": {"final_time": 30, "time_step": 0.03125, "saveper": 0.25},
   "columns": ["Name[SUB]", ...],
   "segments": [{"until": 21, "params": {...}}, {"params": {...}}]}   (optional)

The model equations are executed exactly as translated by PySD. Compatibility adapters
change how PySD evaluates a Vensim built-in, never an equation, and every adapter used is
reported back so it can be recorded with the model.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
import warnings
from pathlib import Path

warnings.simplefilter("ignore")

import pysd  # noqa: E402
import xarray as xr  # noqa: E402
from pysd.py_backend import functions as F  # noqa: E402

CACHE = Path.home() / ".cache" / "system2planner-sdkit" / "pysd"
ADAPTERS_USED = set()
_PULSE = F.pulse


def _pulse(time, start, repeat_time=0, width=None, magnitude=None, end=None):
    """Vensim PULSE with subscripted start or width, evaluated element by element.

    PySD's scalar implementation compares an array with a scalar inside a Python
    condition and fails. This applies the same rule as PySD's scalar code to every
    element; single pulses only.
    """
    if not (isinstance(start, xr.DataArray) or isinstance(width, xr.DataArray)):
        return _PULSE(time, start, repeat_time, width, magnitude, end)
    if repeat_time not in (0, None):
        raise ValueError("subscripted PULSE TRAIN is not supported")
    ADAPTERS_USED.add("pulse_subscripted_arguments")
    t = time()
    width = .5 * time.time_step() if width is None else width
    out = magnitude / time.time_step() if magnitude is not None else 1.0
    return xr.where((start - F.SMALL_VENSIM <= t) & (t < start + width), out, 0.0)


F.pulse = _pulse   # must precede loading so the translated module imports this version


def load(path):
    source = Path(path).resolve()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    folder = CACHE / digest
    translated = folder / "model.py"
    if not translated.exists():
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, folder / "model.mdl")
        pysd.read_vensim(str(folder / "model.mdl"))
    return pysd.load(str(translated)), digest


def split(name):
    if "[" not in name:
        return name, []
    base, rest = name.split("[", 1)
    return base.strip(), [s.strip() for s in rest.rstrip("]").split(",")]


def _clean(value):
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def describe(model):
    doc = model.doc
    rows = []
    for _, row in doc.iterrows():
        rows.append({k: _clean(v) for k, v in row.items() if k in
                     ("Real Name", "Units", "Limits", "Type", "Subtype", "Comment", "Subscripts")})
    return rows


def to_values(model, params):
    """Translate {"Name[SUB]": value} into PySD parameters, merging subscripted elements
    into the model's current array."""
    values = {}
    for name, value in params.items():
        base, subscripts = split(name)
        if not subscripts:
            values[base] = value
            continue
        current = values.get(base)
        if current is None:
            current = model[base]
            if not isinstance(current, xr.DataArray):
                raise ValueError(f"{base} is not subscripted")
            # A constant written as an integer literal translates to an integer array, which
            # would silently truncate a fractional override; overrides are always real values.
            current = current.astype(float)
        if len(subscripts) != len(current.dims):
            raise ValueError(f"{name}: expected {len(current.dims)} subscripts")
        where = dict(zip(current.dims, subscripts))
        current.loc[where] = float(value)
        if float(current.loc[where]) != float(value):
            raise ValueError(f"{name}: override was not applied")
        values[base] = current
    return values


def run(model, params, time, columns, segments=None):
    """One run, or a run in segments.

    `segments` is [{"until": t1, "params": {...}}, ..., {"params": {...}}]: the run stops at
    each `until`, the next segment's parameters are added on top of the earlier ones and
    the run continues from the state reached, so a policy can start part-way through a
    run without altering what happened before. (PySD's exported states do not restore
    this model exactly, so every segmented run is computed from the start.)
    """
    import pandas as pd
    kwargs = {k: time[k] for k in ("final_time", "time_step", "saveper") if k in time}
    if not segments:
        return _table(model.run(params=to_values(model, params), return_columns=columns,
                                **kwargs), columns)
    step = {k: v for k, v in kwargs.items() if k != "final_time"}
    merged, frames, start = dict(params), [], "original"
    for segment in segments:
        merged.update(segment.get("params", {}))
        until = segment.get("until", kwargs.get("final_time"))
        frame = model.run(params=to_values(model, merged), initial_condition=start,
                          final_time=until, return_columns=columns, **step)
        frames.append(frame if not frames else frame.iloc[1:])
        start = "current"
    return _table(pd.concat(frames), columns)


def _table(output, columns):
    missing = [c for c in columns if c not in output.columns]
    if missing:
        raise ValueError(f"unknown output columns: {missing[:5]}")
    return {"time": [float(t) for t in output.index],
            "columns": {c: [float(v) for v in output[c]] for c in columns}}


def main():
    request = json.load(sys.stdin)
    try:
        model, digest = load(request["file"])
        if request["action"] == "describe":
            result = {"variables": describe(model)}
        else:
            result = run(model, request.get("params", {}), request.get("time", {}),
                         request["columns"], request.get("segments"))
        result.update(ok=True, translation=digest, pysd=pysd.__version__,
                      adapters=sorted(ADAPTERS_USED))
    except Exception as error:  # reported to the caller as a model error
        result = {"ok": False, "error": f"{type(error).__name__}: {error}"}
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
