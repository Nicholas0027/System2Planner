"""Conversion pipeline: paper -> verified system dynamics model -> model server.

One workspace per paper, ROOT/KEY (ROOT defaults to ./conversions):

  init            copy the paper, render every page as text and image
  source_reader   agent: transcribe the model                 -> reader/spec.json ...
  results_reader  agent: extract the reported results          -> private/targets.json
  builder (r)     agent: make it run and reproduce dev targets -> build/rN/
  verify  (r)     deterministic: four levels on dev + holdout  -> verify/rN/report.json
  auditor (r)     agent: independent review                    -> audit/rN/audit.json
  ... builder/verify/auditor repeat while the verdict is "revise"
  package         deterministic: server bundle with a fidelity report (accept only)

Each agent works in its own sandbox directory holding only what its role may see. Agents
run through headless Claude Code; `sandbox` and `collect` let any other agent host play a
role instead.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from .sdkit.checks import run_checks
from .sdkit.model import load_json
from .sdkit.targets import evaluate_targets, run_experiments

HERE = Path(__file__).resolve().parent
PYTHON = Path(sys.executable)
DEFAULT_ROOT = Path(os.environ.get("SYSTEM2PLANNER_HOME", "conversions"))
DEFAULT_MODEL = os.environ.get("SYSTEM2PLANNER_MODEL", "claude-opus-5-5")
ROLES = ("source_reader", "results_reader", "builder", "auditor")
OUTPUTS = {
    "source_reader": ["spec.json", "experiments.json", "notes.md"],
    "results_reader": ["targets.json", "notes.md"],
    "builder": ["spec.json", "experiments.json", "changes.jsonl", "notes.md"],
    "auditor": ["audit.json", "audit.md"],
}
ALLOWED_TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash(./sd:*)", "Bash(./py:*)",
                 "Bash(./fig:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(head:*)", "Bash(tail:*)",
                 "Bash(wc:*)", "Bash(mkdir:*)", "Bash(cp:*)"]
# Claude Code variables passed to the agents; other CLAUDE* variables describe the calling
# session and are dropped so that each agent starts clean.
PASSED_CLAUDE_VARIABLES = ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR",
                           "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def key_from(paper):
    """Workspace name from a file name: lower case letters, digits and hyphens."""
    stem = re.sub(r"[^a-z0-9]+", "-", Path(paper).stem.lower()).strip("-")
    return stem[:48] or "paper"


class Workspace:
    def __init__(self, key, root=None):
        self.key = key
        self.dir = Path(root or DEFAULT_ROOT).resolve() / key
        self.state_path = self.dir / "state.json"

    @property
    def state(self):
        if not self.state_path.exists():
            raise SystemExit(f"no conversion named '{self.key}' in {self.dir.parent}")
        return load_json(self.state_path)

    @property
    def server_dir(self):
        return self.dir / "server"

    def log(self, stage, status, **detail):
        state = self.state
        state["events"].append({"time": now(), "stage": stage, "status": status, **detail})
        write_json(self.state_path, state)

    def round_dir(self, stage, number):
        return self.dir / stage / f"r{number}"

    def latest_round(self, stage):
        rounds = sorted(int(p.name[1:]) for p in (self.dir / stage).glob("r*") if p.is_dir())
        return rounds[-1] if rounds else 0


# ---------------------------------------------------------------------------- init
def init(key, paper, files=(), citation="", root=None, model=None):
    import pymupdf

    ws = Workspace(key, root)
    if ws.state_path.exists():
        raise SystemExit(f"workspace {ws.dir} already exists; use 'system2planner resume {key}'")
    if not Path(paper).is_file():
        raise SystemExit(f"paper not found: {paper}")
    for extra in files:
        if not Path(extra).is_file():
            raise SystemExit(f"file not found: {extra}")
    pages = ws.dir / "source" / "pages"
    pages.mkdir(parents=True)
    shutil.copy2(paper, ws.dir / "source" / "paper.pdf")
    for extra in files:
        (ws.dir / "source" / "files").mkdir(exist_ok=True)
        shutil.copy2(extra, ws.dir / "source" / "files" / Path(extra).name)
    document = pymupdf.open(paper)
    for index, page in enumerate(document, start=1):
        (pages / f"p{index:02d}.txt").write_text(page.get_text(), encoding="utf-8")
        page.get_pixmap(dpi=150).save(pages / f"p{index:02d}.png")
    write_json(ws.state_path, {"key": key, "citation": citation, "paper": Path(paper).name,
                               "pages": document.page_count, "model": model or DEFAULT_MODEL,
                               "events": []})
    ws.log("init", "done", pages=document.page_count, files=[Path(f).name for f in files])
    print(f"workspace {ws.dir} ({document.page_count} pages)")
    return ws


# ------------------------------------------------------------------------- sandbox
def _wrapper(path, body):
    path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP)


def box_dir(ws, role, number):
    first_reading = role.endswith("reader") and number == 1
    return ws.dir / "agents" / (role if first_reading else f"{role}-r{number}")


def sandbox(ws, role, number=1):
    """Create the role's working directory with exactly the inputs it may see.

    A Results Reader round above 1 is a revision: it receives its earlier targets and
    the targets an Auditor flagged as misread, and nothing produced by the model.
    """
    box = box_dir(ws, role, number)
    if box.exists():
        shutil.rmtree(box)
    (box / "in").mkdir(parents=True)
    (box / "out").mkdir()
    shutil.copytree(ws.dir / "source", box / "source")
    shutil.copy2(HERE / "SPEC.md", box / "SPEC.md")
    _wrapper(box / "sd", f'exec "{PYTHON}" -m system2planner.sdkit "$@"')
    _wrapper(box / "py", f'exec "{PYTHON}" "$@"')
    _wrapper(box / "fig", f'exec "{PYTHON}" -m system2planner.figtools "$@"')
    reader = ws.dir / "reader"
    if role == "results_reader":
        spec = load_json(reader / "spec.json")
        write_json(box / "in" / "variables.json", {
            name: {k: v.get(k) for k in ("kind", "label", "units", "role")}
            for name, v in spec["variables"].items()})
        write_json(box / "in" / "time.json", spec["time"])
        shutil.copy2(reader / "experiments.json", box / "in" / "experiments.json")
        if number > 1:
            shutil.copy2(ws.dir / "private" / "targets.json", box / "in" / "previous_targets.json")
            audit = load_json(ws.round_dir("audit", ws.latest_round("audit")) / "audit.json")
            write_json(box / "in" / "flagged_targets.json", {"flagged": [
                t for t in audit.get("target_problems", [])
                if t.get("cause", "extraction") == "extraction"]})
    elif role == "builder":
        previous = ws.round_dir("build", number - 1)
        origin = previous if number > 1 else reader
        shutil.copy2(origin / "spec.json", box / "in" / "spec.json")
        shutil.copy2(origin / "experiments.json", box / "in" / "experiments.json")
        shutil.copy2(reader / "notes.md", box / "in" / "reader_notes.md")
        targets = load_json(ws.dir / "private" / "targets.json")["targets"]
        write_json(box / "in" / "targets_dev.json",
                   {"targets": [t for t in targets if t.get("split", "dev") == "dev"]})
        if number > 1:
            shutil.copy2(previous / "changes.jsonl", box / "in" / "previous_changes.jsonl")
            shutil.copy2(previous / "notes.md", box / "in" / "previous_notes.md")
            shutil.copy2(ws.round_dir("audit", number - 1) / "audit.md", box / "in" / "audit.md")
    elif role == "auditor":
        build = ws.round_dir("build", number)
        for name, target in (("spec.json", "spec.json"), ("experiments.json", "experiments.json"),
                             ("changes.jsonl", "changes.jsonl"), ("notes.md", "builder_notes.md")):
            shutil.copy2(build / name, box / "in" / target)
        shutil.copy2(reader / "spec.json", box / "in" / "reader_spec.json")
        shutil.copy2(reader / "notes.md", box / "in" / "reader_notes.md")
        shutil.copy2(ws.round_dir("verify", number) / "report.json", box / "in" / "report.json")
        shutil.copy2(ws.dir / "private" / "targets.json", box / "in" / "targets.json")
    task = (HERE / "roles" / "common.md").read_text() + "\n\n" + \
        (HERE / "roles" / f"{role}.md").read_text()
    (box / "TASK.md").write_text(task, encoding="utf-8")
    ws.log(role, "sandbox", round=number, path=str(box))
    return box


def launch_prompt(box, role):
    return (f"You are the {role.replace('_', ' ').title()} of the System2Planner converter. "
            f"Your working directory is {box}. Change into it, read TASK.md and SPEC.md "
            f"completely, then carry out your role. Work only inside that directory and "
            f"write your results to its out/ folder. This is an unattended run: do not ask "
            f"questions, decide and record your reasoning. Use only the ./sd, ./py and ./fig "
            f"wrappers to execute anything. End with a short plain-text summary.")


def collect(ws, role, number=1):
    """Validate an agent's outputs and file them in the workspace."""
    box = box_dir(ws, role, number)
    missing = [name for name in OUTPUTS[role] if not (box / "out" / name).exists()]
    if missing:
        ws.log(role, "failed", round=number, missing=missing)
        raise SystemExit(f"{role}: missing outputs {missing}")
    for name in OUTPUTS[role]:
        if name.endswith(".json"):
            load_json(box / "out" / name)
    if role == "source_reader":
        destination = ws.dir / "reader"
    elif role == "results_reader":
        destination = ws.dir / "private"   # holdout targets stay out of the Builder's view
    else:
        destination = ws.round_dir("build" if role == "builder" else "audit", number)
    destination.mkdir(parents=True, exist_ok=True)
    if role == "results_reader" and number > 1:   # keep the superseded targets
        shutil.copy2(destination / "targets.json", destination / f"targets_r{number - 1}.json")
    for name in OUTPUTS[role]:
        target = name
        if role == "results_reader" and name == "notes.md":
            target = "results_notes.md" if number == 1 else f"results_notes_r{number}.md"
        shutil.copy2(box / "out" / name, destination / target)
    ws.log(role, "collected", round=number)
    return destination


# -------------------------------------------------------------------------- verify
def verify(ws, number=None):
    os.environ["SDKIT_BASE"] = str(ws.dir)   # author model files resolve inside the workspace
    number = ws.latest_round("build") if number is None else number
    build = ws.round_dir("build", number) if number else ws.dir / "reader"
    spec = load_json(build / "spec.json")
    experiments = load_json(build / "experiments.json")["experiments"]
    targets = load_json(ws.dir / "private" / "targets.json")["targets"]
    base = next((e for e in experiments if e["id"] == "base"), {})
    report, _, _ = run_checks(spec, base_overrides=base.get("overrides"))
    simulated = run_experiments(spec, experiments)   # once, scored for both splits
    for split in ("dev", "holdout"):
        scored, _ = evaluate_targets(spec, experiments, targets, split, simulated)
        report[split] = scored
    counts = {}
    for variable in spec["variables"].values():
        status = (variable.get("provenance") or {}).get("status", "?")
        counts[status] = counts.get(status, 0) + 1
    report["provenance_counts"] = counts
    report["assumptions"] = len(spec.get("assumptions", []))
    out = ws.round_dir("verify", number or 0) / "report.json"
    write_json(out, report)
    summary = {
        "round": number,
        "level1": report["level1"]["passed"], "level2": report["level2"]["passed"],
        **{f"{split}_level{level}":
           f"{report[split][f'level{level}']['passed_targets']}/"
           f"{report[split][f'level{level}']['targets']}"
           for split in ("dev", "holdout") for level in (3, 4)}}
    ws.log("verify", "done", **summary)
    print(json.dumps(summary))
    return report


# ------------------------------------------------------------------------- package
def mcp_entry(server):
    """Launch command of a server bundle for an MCP client configuration."""
    return {"type": "stdio", "command": str(PYTHON),
            "args": ["-m", "system2planner", "serve", str(Path(server).resolve())]}


def package(ws):
    number = ws.latest_round("build")
    build, server = ws.round_dir("build", number), ws.server_dir
    server.mkdir(exist_ok=True)
    for name in ("spec.json", "experiments.json"):
        shutil.copy2(build / name, server / name)
    bundled = load_json(server / "spec.json")
    if (bundled.get("backend") or {}).get("type") == "vensim":
        source = ws.dir / bundled["backend"]["file"]
        shutil.copy2(source, server / source.name)
        bundled["backend"]["file"] = source.name
        write_json(server / "spec.json", bundled)
    report = load_json(ws.round_dir("verify", number) / "report.json")
    audit_path = ws.round_dir("audit", number) / "audit.json"
    audit = load_json(audit_path) if audit_path.exists() else {}
    spec = load_json(build / "spec.json")

    def reproduced(split, level):
        part = report[split][f"level{level}"]
        return {"passed": part["passed_targets"], "targets": part["targets"]}

    fidelity = {
        "paper": spec.get("paper"), "generated": now(), "rounds": number,
        "verdict": audit.get("verdict"), "statement": audit.get("fidelity_statement"),
        "structure_passed": report["level1"]["passed"],
        "numerical_passed": report["level2"]["passed"],
        "behavior": {s: reproduced(s, 3) for s in ("dev", "holdout")},
        "policy": {s: reproduced(s, 4) for s in ("dev", "holdout")},
        "provenance_counts": report["provenance_counts"],
        "assumptions": spec.get("assumptions", []),
        "open_structure_issues": [i for i in report["level1"]["issues"]
                                  if i["severity"] == "error"],
        "unreproduced_targets": [
            {"id": r["id"], "split": split, "level": r["level"], "where": r.get("where"),
             "variable": r.get("variable"), "experiment": r.get("experiment")}
            for split in ("dev", "holdout") for r in report[split]["targets"]
            if not r["passed"]],
    }
    write_json(server / "fidelity.json", fidelity)
    notes = []
    for title, path in (("Source Reader notes", ws.dir / "reader" / "notes.md"),
                        ("Builder notes", build / "notes.md"),
                        ("Auditor findings", ws.round_dir("audit", number) / "audit.md")):
        if path.exists():
            notes.append(f"# {title}\n\n{path.read_text(encoding='utf-8')}")
    (server / "notes.md").write_text("\n\n".join(notes), encoding="utf-8")
    write_json(server / "mcp.json", {"mcpServers": {f"sd_{ws.key}": mcp_entry(server)}})
    ws.log("package", "done", verdict=audit.get("verdict"))
    print(f"server bundle at {server}")
    return server


# ----------------------------------------------------------------- headless backend
def find_claude():
    """The Claude Code CLI: CLAUDE_BIN, then `claude` on PATH, then the desktop app's copy."""
    if os.environ.get("CLAUDE_BIN"):
        return Path(os.environ["CLAUDE_BIN"])
    on_path = shutil.which("claude")
    if on_path:
        return Path(on_path)
    bundled = Path.home() / "Library" / "Application Support" / "Claude" / "claude-code"
    found = sorted(bundled.glob("*/*/claude.app/Contents/MacOS/claude"))
    if found:
        return found[-1]
    raise SystemExit("Claude Code CLI not found. Install it (https://claude.com/claude-code), "
                     "log in once with `claude`, or set CLAUDE_BIN to its path.")


RESUME_NOTE = (" A previous run of this role in this directory was interrupted before it "
               "finished. Read TASK.md and SPEC.md again, then inspect out/ and any helper files "
               "you left: continue from that state rather than starting over, keep every change "
               "already recorded in out/changes.jsonl (append new ones), and complete all "
               "required outputs.")


def agent_environment():
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("CLAUDE") or k in PASSED_CLAUDE_VARIABLES}
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    return env


def launch(ws, role, number=1, minutes=120, budget_usd=15.0, resume=False):
    """Run one role with headless Claude Code inside its sandbox.

    With `resume`, the existing sandbox and its partial outputs are kept and the agent is
    told to continue; the run is logged separately so the interrupted log is preserved.
    """
    box = box_dir(ws, role, number) if resume else sandbox(ws, role, number)
    if resume and not box.exists():
        raise SystemExit(f"nothing to resume: {box} does not exist")
    record = ws.dir / "log" / (box.name + ("-resume" if resume else ""))
    if resume and record.exists():
        index = 2
        while (ws.dir / "log" / f"{box.name}-resume{index}").exists():
            index += 1
        record = ws.dir / "log" / f"{box.name}-resume{index}"
    record.mkdir(parents=True, exist_ok=True)
    model = ws.state.get("model") or DEFAULT_MODEL
    argv = [str(find_claude()), "--print", "--model", model, "--effort", "high",
            "--output-format", "stream-json", "--verbose", "--setting-sources", "",
            "--strict-mcp-config", "--no-session-persistence",
            "--tools", "Read,Write,Edit,Glob,Grep,Bash",
            "--permission-mode", "acceptEdits", "--allowedTools", ",".join(ALLOWED_TOOLS),
            "--max-budget-usd", str(budget_usd)]
    if os.environ.get("SDKIT_DENY"):   # permission rules that keep a role away from given paths
        argv += ["--disallowedTools", os.environ["SDKIT_DENY"]]
    started = now()
    print(f"[{started}] {role} (round {number}) started; log in {record}", flush=True)
    with (record / "events.jsonl").open("w") as out, (record / "stderr.txt").open("w") as err:
        try:
            prompt = launch_prompt(box, role) + (RESUME_NOTE if resume else "")
            process = subprocess.run(argv, cwd=box, env=agent_environment(), input=prompt,
                                     stdout=out, stderr=err, text=True, timeout=minutes * 60)
            code = process.returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
    result = {}
    for line in (record / "events.jsonl").read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            result = {k: event.get(k) for k in ("is_error", "num_turns", "total_cost_usd",
                                                "duration_ms", "result")}
    ws.log(role, "resumed" if resume else "launched", round=number, started=started, exit=code, **{
        k: v for k, v in result.items() if k != "result"})
    if code != 0 or result.get("is_error"):
        detail = str(result.get("result") or (record / "stderr.txt").read_text()[-300:])
        raise SystemExit(f"{role}: agent run failed ({code}): {detail[:300]}\n"
                         f"Continue later with: system2planner resume {ws.key}")
    print(f"[{now()}] {role} (round {number}) finished", flush=True)
    return collect(ws, role, number)


def run(ws, max_rounds=3, budget_usd=15.0):
    """Run or continue a conversion; completed stages are not repeated.

    Returns the server directory when the audit accepts the model, otherwise None.
    """
    if not (ws.dir / "reader" / "spec.json").exists():
        launch(ws, "source_reader", budget_usd=budget_usd)
    if not (ws.dir / "private" / "targets.json").exists():
        launch(ws, "results_reader", budget_usd=budget_usd)
        verify(ws, 0)
    number = ws.latest_round("audit")
    verdict = load_json(ws.round_dir("audit", number) / "audit.json")["verdict"] if number else None
    while verdict not in ("accept", "not_reproducible") and number < max_rounds:
        number += 1
        if not (ws.round_dir("build", number) / "spec.json").exists():
            launch(ws, "builder", number, budget_usd=budget_usd)
        verify(ws, number)
        launch(ws, "auditor", number, budget_usd=budget_usd)
        audit = load_json(ws.round_dir("audit", number) / "audit.json")
        verdict = audit["verdict"]
        print(f"round {number}: {verdict}", flush=True)
        if any(t.get("cause", "extraction") == "extraction"
               for t in audit.get("target_problems", [])):
            launch(ws, "results_reader", number + 1, budget_usd=budget_usd)
            verify(ws, number)
    if verdict == "accept":   # only an accepted model is released as a server
        return package(ws)
    ws.log("package", "withheld", verdict=verdict)
    print(f"no server released: the last audit verdict is '{verdict}'. "
          f"The reasons are in {ws.round_dir('audit', number) / 'audit.md'}")
    return None
