# How a conversion works

This page follows one paper through the pipeline. It covers what each stage receives,
what it does and what it leaves behind. The model format, the expression language and
the target format are defined in [`SPEC.md`](../src/system2planner/SPEC.md). The full
instructions each agent receives are in [`roles/`](../src/system2planner/roles).

## The workspace

`system2planner convert paper.pdf --name NAME` creates `conversions/NAME/`:

```
source/paper.pdf, source/pages/pNN.txt|png   every page as text and as a 150 dpi image
source/files/                                authors' model files (--files)
agents/<role>[-rN]/                          one sandbox per agent run
reader/                                      Source Reader output
private/targets.json                         all reported results, dev and holdout
build/rN/                                    Builder output of round N
verify/rN/report.json                        deterministic verification of round N
audit/rN/audit.json, audit.md                Auditor verdict of round N
log/<run>/events.jsonl, stderr.txt           full transcript of every agent run
server/                                      released model (accept only)
state.json                                   every step with time, cost and outcome
```

Everything is kept. The released model can be traced to the paper through
`reader/notes.md`, `build/rN/changes.jsonl` and the audit.

## What each agent may see

An agent runs in its own sandbox folder, `agents/<role>/`. The folder holds:

* a copy of the source;
* `TASK.md` (the role's instructions);
* `SPEC.md`;
* `in/` with that role's inputs;
* an empty `out/`.

The agent runs with headless Claude Code. It may read and write files in the folder and
run three wrappers: `./sd` (the simulation and verification toolkit), `./py` (Python
with numpy and PyMuPDF) and `./fig` (page rendering and vector extraction). It cannot
run other commands.

| Role | Receives | Produces |
|---|---|---|
| Source Reader | the paper and the authors' files | `spec.json`, `experiments.json`, `notes.md` |
| Results Reader | the paper; variable names, units and roles; experiment ids; **no equations** | `targets.json` with a dev/holdout split, `notes.md` |
| Builder | the transcription, the reader's notes, **development targets only**, the previous audit | revised `spec.json` and `experiments.json`, `changes.jsonl`, `notes.md` |
| Auditor | the paper, the original and revised specifications, the change log, the verification report, all targets | `audit.json` (verdict, rulings, required fixes, target problems, fidelity statement), `audit.md` |

The Results Reader never sees the equations. The reported results are therefore read
from the paper and are not shaped by the model. The Builder never sees the holdout
targets. Passing them is evidence that the model is right, not that it was tuned.

## Transcription

The Source Reader writes every stock (initial value, inflows and outflows), flow,
auxiliary, constant and lookup table, with units. Each variable records its provenance
and the place in the paper it comes from:

* `stated`: the paper prints it.
* `figure`: it is read from a diagram or plot.
* `model_file`: it comes from the authors' files.
* `inferred`: it follows from other stated content.
* `assumed`: the paper does not give it, so the agent chose a value and justified it.
  Every such value is also listed in `assumptions`.
* `missing`: the paper does not give it, and no value has been chosen yet.

Each variable also has a role:

* `decision`: a policy lever.
* `exogenous`: a future condition.
* `performance`: an outcome to report.
* `endogenous`: the rest of the model.

The roles decide what a planning agent may change later.

When the authors supplied a Vensim `.mdl` file, the model runs from that file through
PySD in a separate process. The specification then maps the variables a planner or a
test needs onto the authors' names. Scenario files (`.cin`) are translated into
experiments with `./sd read-cin`.

## Reported results as targets

The Results Reader turns every table of simulation results, every result figure and
every number in the text into targets. It also turns the paper's qualitative policy
conclusions into targets. There are four kinds:

| Kind | Example |
|---|---|
| `series` | a curve read at 8-25 points |
| `point` | "emissions reach 12.4 Mt in 2035" |
| `difference` | "the subsidy raises the electric share" (a sign) |
| `ordering` | "scenario C has the lowest emissions in 2050" |

Level 3 targets are about the base run. Level 4 targets are about policy experiments.
The tolerance depends on how a value was read:

* table or text values: half a unit of the last printed digit plus 1%;
* vector curves: 1% of the axis range;
* raster curves: 2.5% of the axis range.

A `series` passes when at least 95% of its points pass.

## Building and verifying

The Builder may make four classes of change. Each change is logged with its evidence:

* `transcription`: a copying error;
* `ambiguity`: a choice between readings the paper allows;
* `missing_value`: a value the paper omits;
* `numerical`: a step size or integration method.

It may not alter a value the paper states in order to fit a result.

After each Builder round the verifier runs four levels, without an agent:

1. **Structure.** Every variable is defined once. Every stock has an initial value and
   flows. Units balance. Each causal link the paper draws has the stated sign in the
   equations, and each named feedback loop closes with the stated polarity.
2. **Numerical behaviour.** These checks run on the paper's base experiment. Values are
   finite. Stocks stay in admissible ranges. Conserved totals are conserved. Results
   are stable when the time step is halved.
3. **Base-run reproduction.** Level 3 targets, on both splits.
4. **Policy reproduction.** Level 4 targets, on both splits.

## Audit and release

The Auditor re-reads the paper on its own. It checks every changed equation and at
least fifteen influential ones it chooses itself. It rules on every logged change and
spot-checks targets against the figures. For each failed target it names a cause:

* `extraction`: the value was misread. The target is sent back to the Results Reader.
* `tolerance`: the reading is right, but the paper is not that precise.
* `paper`: the paper's equations cannot produce its reported value.
* `model`: the specification is at fault.

The verdict is one of three:

* `accept`: the remaining failures are documented properties of the paper, and no rule
  was broken.
* `revise`: another Builder round, up to `--max-rounds`.
* `not_reproducible`: the paper lacks the information, and the assumptions needed
  cannot be justified.

Only `accept` releases a server. The fidelity report carries the auditor's statement,
every unreproduced target with its location in the paper, and every assumption. The
model server returns this report to any agent that calls `fidelity_report`.

## Resuming

`system2planner resume NAME` skips every stage whose output is already filed. A stage
that was interrupted is started again. `system2planner role launch NAME ROLE --round N
--resume` instead continues an interrupted agent inside its existing sandbox, and the
agent is told to keep its partial work.

## Environment variables

| Variable | Effect |
|---|---|
| `SYSTEM2PLANNER_HOME` | default conversions folder (otherwise `./conversions`) |
| `SYSTEM2PLANNER_MODEL` | default agent model (otherwise `claude-opus-5-5`) |
| `CLAUDE_BIN` | path of the Claude Code CLI, if it is not on `PATH` |
| `CLAUDE_CONFIG_DIR` | a separate Claude Code login for the agents |
| `SDKIT_PYSD_PYTHON` | a different Python interpreter for running Vensim files with PySD |
| `SDKIT_DENY` | extra Claude Code permission rules (`--disallowedTools`) for the agents |
