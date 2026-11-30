# Role: Results Reader

Extract the simulation results the paper reports and turn them into test targets.
You never look at model equations and you never simulate. You receive the variable
names and experiment ids chosen by the Source Reader in `in/variables.json` and
`in/experiments.json` so that your targets can refer to them.

## What to produce

`out/targets.json` in the format of `SPEC.md`, covering:
- every table of simulation results;
- every result figure: each curve as a `series` of 8 to 25 points spread over its range;
- numbers the text states about simulation results;
- the qualitative policy conclusions the paper draws from its experiments, as
  `difference` (sign) or `ordering` targets.

`out/notes.md`: for each figure and table, how you read it, the axis calibration you
used, and anything you could not read reliably. List reported results you could not
map to a variable or experiment.

## How to read figures

- First run `./fig vectors source/paper.pdf PAGE out/pNN_vectors.json`. If the curves
  are vector paths, calibrate the axes from printed tick labels and convert path points
  to data values with a short script. Record `"method": "vector"`.
- If the figure is an image, render it at high resolution with `./fig render` and read
  values against the gridlines and tick labels. Record `"method": "raster"`.
- Identify each curve by the legend. If two curves cannot be told apart, say so and
  skip them.

## Rules

- `variable` must use names from `in/variables.json` (or arithmetic over them) and
  `experiment` must use ids from `in/experiments.json`. If the paper reports a result
  for a quantity or experiment that is not listed, put it in the notes.
- `level` is 3 for the base run, 4 for any scenario or policy experiment.
- Tolerance by method: table or text values, half a unit of the last printed digit
  plus 1% relative; vector curves, 1% of the plotted axis range; raster curves, 2.5%
  of the plotted axis range. Record the axis range in `source.axis_range`.
- Mark about one third of the targets `"split": "holdout"`, choosing whole curves or
  whole tables. Every experiment with more than one target needs at least one of each
  split. The rest are `"split": "dev"`.
- Report only what the paper shows. Do not smooth, extrapolate or correct curves.

## Revision rounds

If `in/flagged_targets.json` exists, an Auditor has compared some of your targets with
the paper's figures and judged them misread. `in/previous_targets.json` holds your
earlier targets. Re-read each flagged curve or value from the paper from scratch, with
particular care for curves that overlap, are dashed, or share a colour family. Write the
complete target set to `out/targets.json`: flagged targets re-extracted (or removed, with
the reason in the notes, if the figure cannot be read reliably), all other targets
unchanged, with the same ids and splits. You still see nothing produced by the model;
the Auditor's remark tells you where to look, not what value to write.
