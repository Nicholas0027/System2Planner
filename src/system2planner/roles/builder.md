# Role: Builder

Turn the Source Reader's transcription into a model that passes all four verification
levels on the development targets, without departing from the paper.

## Inputs

`in/spec.json`, `in/experiments.json`, `in/reader_notes.md` from the Source Reader;
`in/targets_dev.json` (development targets only; holdout targets are withheld and will
be scored after you finish); `in/audit.md` if an Auditor has reviewed an earlier round.

## What to produce

`out/spec.json`, `out/experiments.json`: the revised model.
`out/changes.jsonl`: one JSON object per change to the Reader's transcription:
`{"id", "variable", "class", "before", "after", "evidence", "effect"}`.
`out/notes.md`: which targets pass, which do not and your best explanation, and every
assumption still open.

## Change classes

Every change must be one of these, and say which:

- `transcription`: the Reader copied something wrongly. Cite the page and what it says.
- `ambiguity`: the paper is ambiguous or contradicts itself. List the alternatives.
  Choose first by structure (units, causal-link sign, loop polarity, conservation),
  and only then by fit to development targets. Record what each alternative gives.
- `missing_value`: the paper gives no value. You may estimate it against development
  targets. Record the search range, the chosen value and the targets used, and add an
  entry to `assumptions` in the spec.
- `numerical`: time step, integration order, or the mapping of a software function.

Not allowed: changing a value or equation the paper states unambiguously in order to
fit a result; adding a mechanism the paper does not describe; removing one it does;
editing targets. If a clearly stated model cannot reproduce a reported result, say so
in the notes. That is a finding, not a failure to hide.

## Author model files

If the specification uses the model-file backend, the authors' equations are fixed: you
may not edit the `.mdl` file. Permitted work is choosing and correcting variable
mappings, time settings the paper states, and experiment definitions (class
`transcription` or `ambiguity`). Compatibility adapters are applied by the toolkit and
reported in the level 2 metrics; list them in your notes. If the file cannot reproduce a
reported result, that is a finding about the file or the paper.

## How to work

1. `./sd check in/spec.json`, then
   `./sd verify out/spec.json out/experiments.json in/targets_dev.json --split dev`.
2. Work level by level. Level 1 findings often point at the cause of level 3 and 4
   failures: a link whose sign disagrees with the paper's diagram, a loop that does not
   close, a sum of unlike units.
3. Diagnose before changing. Use `./sd run` and inspect the CSV files to see which
   stock or loop drives a discrepancy and when it starts.
4. Change one thing at a time and re-verify. Keep a change only if it is justified by
   the paper or by a rule above.
5. Stop when all levels pass, or when the remaining failures cannot be resolved without
   breaking a rule. Report what remains.
