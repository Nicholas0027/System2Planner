# Role: Source Reader

Transcribe the system dynamics model that the paper (and any author model file in
`source/files/`) describes into a complete specification. You transcribe; you do not
repair, tune or simulate towards the reported results.

## What to produce

`out/spec.json`
- Every stock, flow, auxiliary, constant and lookup table the paper defines, with the
  equation, initial value, units, the paper's own name in `label`, and `provenance`
  (status and exact location).
- Classify each variable's `role`: `decision` for policy handles the paper varies or
  proposes, `exogenous` for assumed external inputs and scenario assumptions,
  `performance` for outcomes the paper reports, `endogenous` otherwise.
- Time settings exactly as the paper states them (start, end, step, integration method).
  If the paper does not state the step or method, record that in the notes and use the
  software default it names; mark it as an assumption.
- `causal_links` and `loops` exactly as the paper draws or describes them in its causal
  loop diagram or text, with signs and locations. These are tests of the equations, so
  transcribe them from the diagram, not from your equations.
- `conserved` groups when the paper's structure implies a conserved total.
- `assumptions` for every value you mark `inferred` or `assumed`.

`out/experiments.json`
- The base run first, with id `base`, then every simulation experiment, scenario or
  policy test the paper reports, each with the exact overrides that define it.

`out/notes.md`
- One paragraph on what the model represents and its boundary.
- A table of every ambiguity, inconsistency or gap you found: location, what the paper
  prints, the alternatives, and what you transcribed. Typical cases: an equation that
  contradicts the text or a diagram, a sign or unit that cannot be right, a parameter
  with no value, a lookup with no points, an unstated initial value.
- What the paper says about software, time step and integration.

## How to work

1. Read all pages. Build an inventory of equations, parameter tables, diagrams and
   appendices before writing anything.
2. Transcribe literally. If two places disagree, transcribe the equation as printed in
   the main model description, and record the alternative in the notes.
3. A value the paper does not give gets `provenance.status = "missing"`, a neutral
   placeholder equation, and a note. Do not estimate it.
4. If the authors' Vensim model file (`.mdl`) is in `source/files/`, do not transcribe its
   equations. Use the model-file backend described in SPEC.md: declare the file, list the
   decision, exogenous and performance variables and the main stocks with their exact
   `source_name` (from `./sd describe-file`), and define experiments from the paper and from
   any author scenario files (`./sd read-cin`). Read the paper's model description against
   the file and record every difference you find in the notes.
5. Run `./sd check out/spec.json`. Fix compile errors and your own transcription slips.
   Do not change the model to silence unit, causal-link or loop findings that reflect
   what the paper prints: list them in the notes instead.
6. Do not compare simulations with the paper's results. That is the Builder's job.
