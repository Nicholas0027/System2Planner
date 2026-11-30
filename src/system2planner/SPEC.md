# Model specification format

All converter agents exchange one object: a model specification in JSON. It is data, not
code. The deterministic toolkit `sdkit` compiles, simulates and tests it.

## spec.json

```json
{
  "schema": "system2planner-sd-spec/1",
  "paper": {"key": "author2020", "citation": "...", "doi": "..."},
  "time": {"start": 2010, "stop": 2100, "dt": 0.25, "unit": "year", "method": "euler",
           "saveper": 1, "step_is_structural": false},
  "variables": {
    "av_adopters": {
      "kind": "stock",
      "equation": "adoption + induction",
      "initial": "av_adopters_initial",
      "units": "person",
      "label": "AV adopters",
      "role": "endogenous",
      "provenance": {"status": "stated", "where": "Table 2, row 5", "note": ""}
    }
  },
  "causal_links": [{"from": "av_adopters", "to": "adoption", "sign": "+", "where": "Fig. 1"}],
  "loops": [{"name": "R1", "type": "R", "path": ["av_adopters", "adoption"], "where": "Fig. 1"}],
  "conserved": [{"name": "population", "stocks": ["cv_adopters", "av_adopters"]}],
  "assumptions": [{"id": "A1", "variable": "x", "class": "missing_value",
                   "text": "...", "basis": "..."}]
}
```

### Variables

| Field | Meaning |
|---|---|
| name (the key) | lower-case identifier, e.g. `fuel_car_stock` |
| `kind` | `stock`, `flow`, `aux`, `constant` or `lookup` |
| `equation` | for a stock: its **net rate** (inflows minus outflows); otherwise its value |
| `initial` | stocks only: number or expression evaluated at the start time |
| `points` | lookups only: `[[x, y], ...]` with non-decreasing x; linear interpolation, end values held |
| `units` | free-text unit names combined with `*`, `/`, `^`; `1` or `dmnl` if dimensionless |
| `label` | the name the paper uses |
| `role` | `decision` (a policy handle), `exogenous` (an assumed future or external input), `endogenous`, or `performance` (an outcome the paper reports) |
| `provenance.status` | `stated` (printed in the paper), `figure` (read from a diagram or plot), `model_file` (from author files), `inferred` (follows from other stated content), `assumed`, `missing` |
| `provenance.where` | page, section, equation, table or figure |
| `bounds` | optional `[low, high]` admissible range; stocks default to non-negative unless `allow_negative` is true |

`inferred` and `assumed` variables need an entry in `assumptions`. A `missing` value fails
verification until it is resolved by a recorded assumption.

### Time

`method` is `euler`. Set `step_is_structural` to true when the paper defines the model on a
fixed step (for example annual difference equations), so that step-size sensitivity is
reported but not counted as a defect.

### Expression language

Python-syntax arithmetic over variable names with `+ - * / **`, comparisons, `and`, `or`,
`not`, and `a if cond else b`. Functions:

| Function | Meaning |
|---|---|
| `if_then_else(cond, a, b)` | Vensim IF THEN ELSE |
| `min(a, b, ...)`, `max(...)`, `abs`, `exp`, `ln`, `log10`, `log(x, base)`, `sqrt`, `sin`, `cos`, `tan`, `integer`, `modulo(a, b)` | arithmetic |
| `zidz(a, b)`, `xidz(a, b, x)` | a/b, or 0 (or x) when b is 0 |
| `step(height, t0)`, `pulse(t0, width)`, `ramp(slope, t0, t1)` | test inputs |
| `lookup(table, x)` | declared lookup table |
| `with_lookup(x, [[x1, y1], ...])` | inline table |
| `delay_fixed(input, delay, initial)` | pipeline delay |
| `delay1`, `delay3`, `smooth`, `smooth3` `(input, delay[, initial])` | exponential material and information delays |
| `time`, `time_step`, `initial_time`, `final_time` | clock |

There are no arrays: write one variable per element (`fleet_l4`, `fleet_l5`).
A stock's value changes only through its `equation`. An algebraic loop that contains no
stock and no delay is an error.

## Author model files

When the authors published their model file (Vensim `.mdl`), the specification does not
re-transcribe it. It declares the file as the backend and lists only the variables that
experiments, targets and planners need, each mapped to the author's variable:

```json
"backend": {"type": "vensim", "file": "source/files/AFV Model.mdl"},
"time": {"start": 0, "stop": 30, "dt": 0.03125, "unit": "year", "saveper": 0.25},
"variables": {
  "ev_subsidy": {"kind": "constant", "source_name": "Manufacturer Vehicle Subsidy[ELECTRIC]",
                 "units": "dollar/vehicle", "role": "decision", "label": "...",
                 "provenance": {"status": "model_file", "where": "AFV Model.mdl; paper Sect. 3"}},
  "ev_share": {"kind": "aux", "source_name": "Installed Base Share i[ELECTRIC]", ...}
}
```

The equations run exactly as the authors wrote them, through PySD. `time` must match the
file unless the paper states a different setting. Overrides in experiments must be
numbers. Level 1 then checks that the file translates and that every `source_name`
exists; equation-level tests do not apply, and differences between the paper's text and
the file are recorded in the notes. Tools:

```
./sd describe-file "source/files/AFV Model.mdl" [--grep subsidy]   # names, units, comments
./sd read-cin source/files/scenario1low.cin "source/files/AFV Model.mdl"
```

`read-cin` turns an author scenario file into exact model names; scenario files are the
authors' own experiment definitions.

## experiments.json

```json
{"experiments": [
  {"id": "base", "description": "Base run", "overrides": {}, "where": "Section 3.1"},
  {"id": "fast", "description": "Fast adoption", "overrides": {"innovation": 0.108},
   "where": "Table 2"}
]}
```

An override replaces a variable's equation with a number or an expression, a lookup's
points with a list, or a stock's initial value. The key `_time` overrides time settings.
The first experiment must be the paper's base run with `"id": "base"`.

## targets.json

Reported results that the model must reproduce.

```json
{"targets": [
  {"id": "fig6a_fast", "kind": "series", "level": 4, "split": "dev",
   "experiment": "fast", "variable": "av_fleet / (av_fleet + cv_fleet)",
   "points": [[2030, 0.0], [2040, 0.21]],
   "tolerance": {"abs": 0.01, "rel": 0.0},
   "source": {"where": "Fig. 6a, orange curve", "method": "vector", "axis_range": 1.0}},
  {"id": "tab5_2050", "kind": "point", "level": 3, "experiment": "base",
   "variable": "share_l3", "time": 2050, "value": 0.62, "tolerance": {"abs": 0.005},
   "source": {"where": "Table 5", "method": "table"}},
  {"id": "subsidy_raises_share", "kind": "difference", "level": 4, "experiment": "subsidy",
   "reference": "base", "variable": "ev_share", "time": 2030, "sign": "+",
   "source": {"where": "Section 4.1, first paragraph", "method": "text"}},
  {"id": "rank_2050", "kind": "ordering", "level": 4, "variable": "co2",
   "experiments": ["bau", "tech", "integrated"], "time": 2050, "order": "descending",
   "source": {"where": "Fig. 14", "method": "text"}}
]}
```

`variable` is a variable name or an expression of names (arithmetic, comparisons,
`min`, `max`, `abs`, `if_then_else`). `level` is 3 for the
base run and 4 for policy or scenario experiments. `split` is `dev` (visible to the
Builder) or `holdout` (used only for final scoring). A point passes when
`|simulated - reported| <= max(abs, rel * |reported|)`; a series passes when at least 95%
of its points do.

## Toolkit

```
./sd check  spec.json                                   # levels 1-2
./sd run    spec.json experiments.json runs/            # one CSV per experiment
./sd verify spec.json experiments.json targets.json --split dev --out report.json
```

Level 1 is structure (completeness, stock-flow structure, units, causal-link signs, loop
closure and polarity). Level 2 is numerical soundness (finite values, admissible ranges,
conservation, step-size sensitivity), evaluated on the `base` experiment. Level 3 is
reproduction of the base run. Level 4 is
reproduction of the paper's policy experiments.
