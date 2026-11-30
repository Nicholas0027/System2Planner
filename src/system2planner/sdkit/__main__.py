"""Command line for the converter agents.

  ./sd check  SPEC                     levels 1-2
  ./sd run    SPEC EXPERIMENTS OUTDIR  one CSV per experiment
  ./sd verify SPEC EXPERIMENTS TARGETS [--split dev|holdout|all] [--out FILE]
  ./sd describe-file MODEL.mdl [--grep TEXT]       variables of an author file
  ./sd read-cin SCENARIO.cin MODEL.mdl             scenario file -> exact names
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .checks import run_checks
from .model import load_json
from .targets import evaluate_targets, run_experiments


def _summary(report):
    lines = []
    for level in ("level1", "level2", "level3", "level4"):
        part = report.get(level)
        if not part:
            continue
        extra = f" ({part['passed_targets']}/{part['targets']} targets)" if "targets" in part else ""
        lines.append(f"{level}: {'PASS' if part['passed'] else 'FAIL'}{extra}")
        for issue in part.get("issues", []):
            lines.append(f"  [{issue['severity']}] {issue['check']}: "
                         f"{issue.get('variable') or '-'}: {issue['message']}")
    for name, message in report.get("experiment_errors", {}).items():
        lines.append(f"  [error] experiment {name}: {message}")
    for row in report.get("targets", []):
        if not row["passed"]:
            detail = row.get("error") or f"normalized error {row.get('normalized_error')}"
            lines.append(f"  [fail] {row['id']} (level {row['level']}, {row['split']}): {detail}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sdkit", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("spec")
    run = sub.add_parser("run")
    run.add_argument("spec"); run.add_argument("experiments"); run.add_argument("outdir")
    verify = sub.add_parser("verify")
    verify.add_argument("spec"); verify.add_argument("experiments"); verify.add_argument("targets")
    verify.add_argument("--split", default="dev", choices=("dev", "holdout", "all"))
    verify.add_argument("--out")
    describe = sub.add_parser("describe-file")
    describe.add_argument("model"); describe.add_argument("--grep", default="")
    cin = sub.add_parser("read-cin")
    cin.add_argument("scenario"); cin.add_argument("model")
    args = parser.parse_args(argv)
    if args.command == "describe-file":
        from .vensim import describe_file
        rows = describe_file(args.model)["variables"]
        needle = args.grep.lower()
        for row in rows:
            if needle and needle not in json.dumps(row).lower():
                continue
            print(json.dumps(row, ensure_ascii=False))
        print(f"{len(rows)} variables in the file", file=sys.stderr)
        return 0
    if args.command == "read-cin":
        from .vensim import read_cin
        params, unknown = read_cin(args.scenario, args.model)
        print(json.dumps({"params": params, "unmatched": unknown}, indent=1))
        return 0
    spec = load_json(args.spec)
    if args.command == "check":
        report, _, _ = run_checks(spec)
        print(_summary(report))
        return 0 if report["level1"]["passed"] and report["level2"]["passed"] else 1
    experiments = load_json(args.experiments)["experiments"]
    if args.command == "run":
        runs, errors = run_experiments(spec, experiments)
        out = Path(args.outdir)
        out.mkdir(parents=True, exist_ok=True)
        for name, result in runs.items():
            columns = list(result)
            with (out / f"{name}.csv").open("w", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(columns)
                writer.writerows(zip(*(result[c] for c in columns)))
        for name, message in errors.items():
            print(f"[error] experiment {name}: {message}")
        print(f"wrote {len(runs)} runs to {out}")
        return 1 if errors else 0
    report, _, _ = run_checks(spec)
    scored, _ = evaluate_targets(spec, experiments, load_json(args.targets)["targets"], args.split)
    report.update(scored)
    report["split"] = args.split
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(_summary(report))
    return 0 if all(report[k]["passed"] for k in ("level1", "level2", "level3", "level4")
                    if report[k].get("targets", 1)) else 1


if __name__ == "__main__":
    sys.exit(main())
