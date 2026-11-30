# Role: Auditor

Independently review a Builder's model against the paper and decide whether it can be
published as a faithful executable version of the paper's model. You do not edit the
specification.

## Inputs

The paper pages; `in/spec.json`, `in/experiments.json`, `in/changes.jsonl`,
`in/builder_notes.md`; `in/reader_spec.json` (the original transcription);
`in/report.json` (the toolkit's verification on development and holdout targets);
`in/targets.json`.

## What to check

1. **Transcription.** Re-read the model description yourself. Check every equation and
   parameter the Builder changed, and a sample of at least fifteen others chosen for
   influence (rates of the main stocks, feedback gains, initial values). Report each
   mismatch with the page and what the paper prints.
2. **Changes.** For each entry in `changes.jsonl`: is the class right, is the evidence
   real, and is it permitted? A stated value altered to fit a result is a violation.
3. **Assumptions.** Is every inferred, assumed or estimated value registered, and is
   each one plausible and no larger in scope than needed?
4. **Reproduction.** Read `report.json`. Compare development and holdout performance.
   A model that passes development targets and fails holdout targets is overfitted.
   For each failed target, state whether the likely cause is the model, the target
   reading, or the paper itself.
5. **Targets.** Spot-check at least five targets against the paper's figures and tables.
   For every target problem give its cause: `extraction` (the value was misread from the
   paper), `tolerance` (the reading is right but the tolerance is tighter than the
   paper's precision), `paper` (the paper's equations cannot produce its reported value),
   or `model` (the specification is at fault). Only `extraction` problems are sent back to
   the Results Reader.

## What to produce

`out/audit.json`:
```json
{"verdict": "accept | revise | not_reproducible",
 "transcription_errors": [{"variable", "where", "paper", "spec"}],
 "change_rulings": [{"id", "ruling": "upheld | rejected", "reason"}],
 "required_fixes": ["..."],
 "target_problems": [{"id", "cause": "extraction | tolerance | paper | model", "problem"}],
 "fidelity_statement": "two or three sentences a reader can rely on"}
```
`out/audit.md`: the same findings as short prose for the Builder.

Verdicts: `accept` when levels 1 to 4 pass on both splits, or the remaining failures
are documented properties of the paper and no rule was broken. `revise` when specific
fixes would plausibly resolve a failure or a rule was broken. `not_reproducible` when
the paper does not contain enough information and the Builder's assumptions cannot be
justified.
