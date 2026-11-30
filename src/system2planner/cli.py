"""System2Planner command line.

  system2planner convert PAPER.pdf [--files MODEL.mdl ...]   paper -> verified model server
  system2planner resume NAME                                 continue a stopped conversion
  system2planner status [NAME]                               progress and fidelity
  system2planner connect NAME|DIR                            add a model server to Claude Code
  system2planner serve NAME|DIR                              run a model server (stdio MCP)
  system2planner doctor                                      check the installation

Advanced: `verify`, `package`, and `role sandbox|collect|launch` run single stages, so a
role can be played by another agent host.
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import subprocess
import sys
from pathlib import Path

from . import __version__
from . import pipeline as P


def _workspace(args):
    return P.Workspace(args.name, args.root)


def server_dir(target, root=None):
    """A server bundle given as a directory or as the name of a conversion."""
    path = Path(target)
    if (path / "spec.json").exists():
        return path.resolve()
    if (path / "server" / "spec.json").exists():
        return (path / "server").resolve()
    bundle = P.Workspace(target, root).server_dir
    if (bundle / "spec.json").exists():
        return bundle
    raise SystemExit(f"no model server found for '{target}'. Give a directory that contains "
                     f"spec.json, or the name of a conversion with an accepted model.")


def server_name(directory):
    """sd_<conversion name> for a conversion, sd_<paper key> for any other bundle."""
    if directory.name == "server" and (directory.parent / "state.json").exists():
        key = directory.parent.name
    else:
        spec = json.loads((directory / "spec.json").read_text(encoding="utf-8"))
        key = (spec.get("paper") or {}).get("key") or directory.name
    return "sd_" + re.sub(r"[^A-Za-z0-9_-]+", "_", key)


def missing_model_file(directory):
    spec = json.loads((directory / "spec.json").read_text(encoding="utf-8"))
    backend = spec.get("backend") or {}
    if backend.get("type") == "vensim" and not (directory / backend["file"]).exists():
        return directory / backend["file"]
    return None


def fidelity_lines(directory):
    path = directory / "fidelity.json"
    if not path.exists():
        return []
    f = json.loads(path.read_text(encoding="utf-8"))
    lines = [f"verdict: {f.get('verdict')}"]
    for label, level in (("reported behaviour", "behavior"), ("policy results", "policy")):
        parts = f.get(level) or {}
        passed = sum(p.get("passed", 0) for p in parts.values())
        total = sum(p.get("targets", 0) for p in parts.values())
        held = parts.get("holdout") or {}
        lines.append(f"{label}: {passed}/{total} reproduced "
                     f"({held.get('passed', 0)}/{held.get('targets', 0)} withheld from the Builder)")
    if f.get("statement"):
        lines.append(f"auditor: {f['statement']}")
    return lines


def print_next_steps(directory):
    name = server_name(directory)
    print("\nThe model server is ready:", directory)
    for line in fidelity_lines(directory):
        print("  " + line)
    print("\nConnect it to Claude Code:\n"
          f"  system2planner connect {directory}\n"
          "then ask a planning question, for example\n"
          f"  claude \"Use the {name} tools: which policy in this model meets <goal> by <year>?\"")


# ------------------------------------------------------------------------ commands
def cmd_convert(args):
    name = args.name or P.key_from(args.paper)
    ws = P.Workspace(name, args.root)
    if ws.state_path.exists():
        raise SystemExit(f"a conversion named '{name}' already exists in {ws.dir.parent}. "
                         f"Continue it with `system2planner resume {name}` or pick --name.")
    P.find_claude()   # fail before any work if the agents cannot run
    P.init(name, args.paper, args.files, args.citation, args.root, args.model)
    if args.prepare_only:
        print(f"prepared; start the agents with `system2planner resume {name}`")
        return
    _finish(ws, args)


def cmd_resume(args):
    ws = _workspace(args)
    ws.state   # exits with a clear message when the conversion does not exist
    _finish(ws, args)


def _finish(ws, args):
    server = P.run(ws, args.max_rounds, args.budget_usd)
    if server:
        print_next_steps(server)
    else:
        sys.exit(2)


def cmd_status(args):
    root = Path(args.root or P.DEFAULT_ROOT)
    names = [args.name] if args.name else sorted(
        p.name for p in root.glob("*") if (p / "state.json").exists())
    if not names:
        print(f"no conversions in {root.resolve()}")
    for name in names:
        ws = P.Workspace(name, args.root)
        state = ws.state
        cost = sum(e.get("total_cost_usd") or 0 for e in state["events"])
        last = state["events"][-1] if state["events"] else {}
        print(f"{name}: {state.get('paper')} ({state.get('pages')} pages, {state.get('model')}), "
              f"agent cost so far ${cost:.2f}")
        if args.name:
            for event in state["events"]:
                detail = {k: v for k, v in event.items() if k not in ("time", "stage", "status")}
                print(f"  {event['time']}  {event['stage']:<15} {event['status']:<10} "
                      f"{json.dumps(detail) if detail else ''}")
        else:
            print(f"  last step: {last.get('stage')} {last.get('status')}")
        if (ws.server_dir / "fidelity.json").exists():
            for line in fidelity_lines(ws.server_dir):
                print("  " + line)


def cmd_serve(args):
    from .server import create_server
    create_server(server_dir(args.target, args.root)).run()


def cmd_connect(args):
    directory = server_dir(args.target, args.root)
    name = args.server_name or server_name(directory)
    entry = P.mcp_entry(directory)
    absent = missing_model_file(directory)
    if absent:
        print(f"note: this model runs the authors' model file, which is not here yet. Place "
              f"it at\n  {absent}\nbefore asking the server to simulate.\n")
    claude = None
    if not args.print:
        try:
            claude = P.find_claude()
        except SystemExit:
            claude = None
    if claude:
        command = [str(claude), "mcp", "add", "--scope", args.scope, name, "--",
                   entry["command"], *entry["args"]]
        result = subprocess.run(command, text=True, capture_output=True)
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        if result.returncode == 0:
            print(f"Added '{name}' to Claude Code ({args.scope} scope). Start `claude` and ask "
                  f"a planning question that uses the {name} tools.")
            return
        print("Could not add the server automatically; add this entry by hand:\n")
    print("Add this entry to your MCP client configuration (for Claude Desktop: "
          "claude_desktop_config.json):\n")
    print(json.dumps({"mcpServers": {name: entry}}, indent=2))


def cmd_doctor(args):
    ok = True
    print(f"system2planner {__version__}, Python {sys.version.split()[0]} ({sys.executable})")
    for module, purpose in (("fastmcp", "model servers"), ("pymupdf", "reading papers"),
                            ("numpy", "simulation"), ("pysd", "authors' Vensim files")):
        try:
            importlib.import_module(module)
            print(f"  ok       {module:<8} {purpose}")
        except Exception as error:   # noqa: BLE001 - report any import failure
            ok = ok and module == "pysd"
            print(f"  missing  {module:<8} {purpose}: {error}")
    try:
        claude = P.find_claude()
        version = subprocess.run([str(claude), "--version"], text=True,
                                 capture_output=True).stdout.strip()
        print(f"  ok       claude   {version} at {claude}")
    except SystemExit as error:
        ok = False
        print(f"  missing  claude   {error}")
    print(f"agent model: {P.DEFAULT_MODEL} (change with --model or SYSTEM2PLANNER_MODEL)")
    print(f"conversions folder: {Path(P.DEFAULT_ROOT).resolve()}")
    sys.exit(0 if ok else 1)


def cmd_verify(args):
    P.verify(_workspace(args), args.round)


def cmd_package(args):
    ws = _workspace(args)
    number = ws.latest_round("audit")
    audit = ws.round_dir("audit", number) / "audit.json"
    verdict = json.loads(audit.read_text())["verdict"] if number else None
    if verdict != "accept" and not args.force:
        raise SystemExit(f"the latest audit verdict is '{verdict}'; only an accepted model is "
                         f"released. Use --force to package it anyway, for inspection only.")
    print_next_steps(P.package(ws))


def cmd_role(args):
    ws = _workspace(args)
    if args.action == "sandbox":
        print(P.launch_prompt(P.sandbox(ws, args.role, args.round), args.role))
    elif args.action == "collect":
        print(P.collect(ws, args.role, args.round))
    else:
        print(P.launch(ws, args.role, args.round, budget_usd=args.budget_usd,
                       resume=args.resume))


# -------------------------------------------------------------------------- parser
def build_parser():
    parser = argparse.ArgumentParser(prog="system2planner", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def with_root(p):
        p.add_argument("--root", help=f"conversions folder (default: ./{P.DEFAULT_ROOT})")
        return p

    def with_run_limits(p):
        p.add_argument("--max-rounds", type=int, default=3,
                       help="Builder-Auditor rounds before giving up (default 3)")
        p.add_argument("--budget-usd", type=float, default=15.0,
                       help="spending limit of each agent run (default 15)")
        return p

    p = with_run_limits(with_root(sub.add_parser(
        "convert", help="convert a paper into a verified model server")))
    p.add_argument("paper", help="the paper as a PDF")
    p.add_argument("--files", nargs="*", default=[],
                   help="model files the authors published (e.g. a Vensim .mdl and .cin files)")
    p.add_argument("--name", help="name of the conversion (default: from the file name)")
    p.add_argument("--citation", default="", help="reference of the paper, for the records")
    p.add_argument("--model", default=P.DEFAULT_MODEL, help="Claude model of the agents")
    p.add_argument("--prepare-only", action="store_true",
                   help="prepare the workspace without starting the agents")
    p.set_defaults(handler=cmd_convert)

    p = with_run_limits(with_root(sub.add_parser("resume", help="continue a conversion")))
    p.add_argument("name"); p.set_defaults(handler=cmd_resume)

    p = with_root(sub.add_parser("status", help="progress and fidelity of conversions"))
    p.add_argument("name", nargs="?"); p.set_defaults(handler=cmd_status)

    p = with_root(sub.add_parser("connect", help="add a model server to Claude Code"))
    p.add_argument("target", help="conversion name or server directory")
    p.add_argument("--server-name", help="MCP server name (default: sd_<paper key>)")
    p.add_argument("--scope", default="user", choices=("local", "user", "project"),
                   help="Claude Code configuration scope (default: user)")
    p.add_argument("--print", action="store_true",
                   help="only print the configuration entry, for any MCP client")
    p.set_defaults(handler=cmd_connect)

    p = with_root(sub.add_parser("serve", help="run a model server over stdio"))
    p.add_argument("target", help="conversion name or server directory")
    p.set_defaults(handler=cmd_serve)

    sub.add_parser("doctor", help="check the installation").set_defaults(handler=cmd_doctor)

    p = with_root(sub.add_parser("verify", help="re-run the deterministic verification"))
    p.add_argument("name"); p.add_argument("--round", type=int)
    p.set_defaults(handler=cmd_verify)

    p = with_root(sub.add_parser("package", help="package an accepted model as a server"))
    p.add_argument("name")
    p.add_argument("--force", action="store_true", help="package without an accept verdict")
    p.set_defaults(handler=cmd_package)

    p = with_root(sub.add_parser("role", help="run one agent role step by step"))
    p.add_argument("action", choices=("sandbox", "collect", "launch"))
    p.add_argument("name"); p.add_argument("role", choices=P.ROLES)
    p.add_argument("--round", type=int, default=1)
    p.add_argument("--resume", action="store_true",
                   help="launch: continue an interrupted run in its existing sandbox")
    p.add_argument("--budget-usd", type=float, default=15.0)
    p.set_defaults(handler=cmd_role)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.handler(args)


if __name__ == "__main__":
    main()
