"""Structure and numerical tests of a model specification (verification levels 1 and 2).

Level 1 needs no simulation: completeness, stock-flow structure, units, and agreement
between the causal links and feedback loops a paper draws and the equations it prints.
Level 2 runs the base case: finite values, admissible ranges, conservation and
sensitivity to the integration step.
"""

from __future__ import annotations

import copy
import math

from .expr import SpecError
from .model import (KINDS, ROLES, STATUSES, Model, apply_overrides, is_file_backend,
                    make_model)
from .units import check_units


def _issue(check, severity, variable, message):
    return {"check": check, "severity": severity, "variable": variable, "message": message}


def structure(spec):
    """Level 1a: completeness and stock-flow structure. Returns (model or None, issues)."""
    issues = []
    try:
        model = Model(spec)
    except SpecError as error:
        return None, [_issue("compile", "error", None, str(error))]
    variables = spec["variables"]
    lowered = {}
    for name, variable in variables.items():
        lowered.setdefault(name.lower(), []).append(name)
        role = variable.get("role")
        if variable["kind"] != "lookup" and role not in ROLES:
            issues.append(_issue("role", "warning", name,
                                 f"role should be one of {sorted(ROLES)}"))
        status = (variable.get("provenance") or {}).get("status")
        if status not in STATUSES:
            issues.append(_issue("provenance", "error", name,
                                 f"provenance.status must be one of {sorted(STATUSES)}"))
        elif status == "missing":
            issues.append(_issue("provenance", "error", name,
                                 "value is marked missing; it needs a recorded assumption"))
        if status in ("inferred", "assumed") and not any(
                a.get("variable") == name for a in spec.get("assumptions", [])):
            issues.append(_issue("provenance", "error", name,
                                 f"status '{status}' needs an entry in assumptions"))
    used = set()
    for compiled in list(model.code.values()) + list(model.initial.values()):
        used |= compiled.all_names
        used |= compiled.lookups
        for site in compiled.sites:
            for part in (site.input, site.delay, site.initial):
                if part is not None:
                    used |= part.lookups
    rate_terms = set()
    for name in model.stocks:
        rate_terms |= model.code[name].all_names
    for name, variable in variables.items():
        kind = variable["kind"]
        if kind == "flow" and name not in rate_terms:
            issues.append(_issue("stock_flow", "error", name,
                                 "flow does not enter the net rate of any stock"))
        if kind == "stock" and not model.code[name].all_names:
            issues.append(_issue("stock_flow", "warning", name, "stock has a constant net rate"))
        if name not in used and kind != "stock" and variable.get("role") != "performance":
            issues.append(_issue("unused", "warning", name, "variable is never used"))
    return model, issues


def _direction(delta, scale):
    if abs(delta) <= 1e-9 * max(scale, 1e-12):
        return "0"
    return "+" if delta > 0 else "-"


def link_signs(model, base, links, samples=5):
    """Level 1b: instantaneous sign of each declared causal link at sampled base states.

    The source is raised by one percent with every stock and delay output held fixed;
    the response is read on the target (on its net rate when the target is a stock).
    """
    snapshots = [base["_snapshots"][t] for t in sorted(base["_snapshots"])][:samples]
    graph = model.influence_graph()
    reach_cache = {}

    def reaches(source, target):
        if source not in reach_cache:
            seen, frontier = set(), [source]
            while frontier:
                for nxt in graph.get(frontier.pop(), ()):
                    if nxt not in seen:
                        seen.add(nxt)
                        frontier.append(nxt)
            reach_cache[source] = seen
        return target in reach_cache[source]

    results = []
    for link in links:
        source, target, declared = link.get("from"), link.get("to"), str(link.get("sign", ""))
        row = {"from": source, "to": target, "declared": declared}
        if source not in model.code or target not in model.code:
            row.update(status="unknown_variable", observed=None)
            results.append(row)
            continue
        observed = set()
        for snapshot in snapshots:
            value = snapshot["values"][source]
            bump = abs(value) * 0.01 if value != 0 else 0.01
            before = model.evaluate_at(snapshot, {})
            try:
                after = model.evaluate_at(snapshot, {source: value + bump})
            except SpecError:
                continue
            key = ("rate", target) if target in model.stocks else target
            observed.add(_direction(after[key] - before[key], abs(before[key])))
        observed.discard("0") if len(observed) > 1 else None
        if not observed or observed == {"0"}:
            row.update(observed="0", status="delayed" if reaches(source, target) else "absent")
        elif len(observed) > 1:
            row.update(observed="mixed", status="mixed")
        else:
            sign = observed.pop()
            row.update(observed=sign, status="match" if sign == declared else "mismatch")
        results.append(row)
    return results


def loop_checks(model, link_results, loops):
    """Level 1c: every feedback loop the paper names must close in the equations."""
    graph = model.influence_graph()

    def connected(source, target, allowed):
        seen, frontier = set(), [source]
        while frontier:
            for nxt in graph.get(frontier.pop(), ()):
                if nxt == target:
                    return True
                if nxt not in seen and nxt not in allowed and nxt not in model.stocks:
                    seen.add(nxt)
                    frontier.append(nxt)
        return False

    signs = {(r["from"], r["to"]): r.get("observed") for r in link_results}
    results = []
    for loop in loops:
        path = loop.get("path", [])
        row = {"name": loop.get("name"), "declared": loop.get("type"), "path": path}
        if len(path) < 2 or any(p not in model.code for p in path):
            row.update(status="unknown_variable")
            results.append(row)
            continue
        pairs = list(zip(path, path[1:] + path[:1]))
        broken = [f"{a}->{b}" for a, b in pairs if not connected(a, b, set(path))]
        if broken:
            row.update(status="open", broken=broken)
        else:
            known = [signs.get(pair) for pair in pairs]
            if all(s in ("+", "-") for s in known):
                polarity = "R" if known.count("-") % 2 == 0 else "B"
                row.update(observed=polarity,
                           status="match" if polarity == loop.get("type") else "mismatch")
            else:
                row.update(status="closed", observed=None)
        results.append(row)
    return results


def numerical(spec, model, base):
    """Level 2: admissible ranges, conservation and step-size sensitivity."""
    issues, metrics = [], {}
    variables = spec["variables"]
    for name in model.stocks + model.others:
        variable, series = variables[name], base[name]
        low, high = (variable.get("bounds") or [None, None])[:2]
        if variable["kind"] == "stock" and low is None and not variable.get("allow_negative"):
            low = 0.0
        scale = max(max(abs(v) for v in series), 1e-12)
        if low is not None and min(series) < low - 1e-9 * scale:
            issues.append(_issue("bounds", "error", name,
                                 f"falls to {min(series):g}, below {low:g}"))
        if high is not None and max(series) > high + 1e-9 * scale:
            issues.append(_issue("bounds", "error", name,
                                 f"rises to {max(series):g}, above {high:g}"))
    for group in spec.get("conserved", []):
        try:
            total = [sum(base[s][i] for s in group["stocks"]) for i in range(len(base["time"]))]
        except KeyError as error:
            issues.append(_issue("conservation", "error", None, f"unknown stock {error}"))
            continue
        drift = max(abs(t - total[0]) for t in total)
        scale = max(abs(total[0]), 1e-12)
        metrics[f"conservation:{group.get('name', '+'.join(group['stocks']))}"] = drift / scale
        if drift > 1e-6 * scale:
            issues.append(_issue("conservation", "error", None,
                                 f"{group.get('name')}: total drifts by {drift:g} from {total[0]:g}"))
    halved = copy.deepcopy(spec)
    halved["time"]["dt"] = spec["time"]["dt"] / 2
    halved["time"]["saveper"] = model.saveper
    try:
        fine = make_model(halved).run(record=model.stocks or model.others[:20])
        worst, worst_name = 0.0, None
        for name in (model.stocks or model.others[:20]):
            coarse = dict(zip(base["time"], base[name]))
            scale = max(max(abs(v) for v in base[name]), 1e-12)
            for t, value in zip(fine["time"], fine[name]):
                if t in coarse and abs(coarse[t] - value) / scale > worst:
                    worst, worst_name = abs(coarse[t] - value) / scale, name
        metrics["step_halving_max_relative_change"] = worst
        metrics["step_halving_most_sensitive_stock"] = worst_name
        limit = float(spec["time"].get("step_tolerance", 0.02))
        if worst > limit and not spec["time"].get("step_is_structural"):
            issues.append(_issue("step_size", "warning", worst_name,
                                 f"halving the time step changes it by {worst:.2%} of its range"))
    except SpecError as error:
        issues.append(_issue("step_size", "warning", None, f"half-step run failed: {error}"))
    return issues, metrics


def file_structure(spec):
    """Level 1 for a model-file backend: the file translates and every mapped name exists.

    Equation-level tests (units, link signs, loops) need the equations in the spec; with an
    author file they are recorded as not applicable and the paper/file comparison is the
    Source Reader's responsibility.
    """
    from .vensim import describe_file, VensimModel
    issues = []
    try:
        listing = describe_file(spec["backend"]["file"])
        model = VensimModel(spec)
    except SpecError as error:
        return None, [_issue("compile", "error", None, str(error))]
    known = {row["Real Name"] for row in listing["variables"]}
    for name, variable in spec["variables"].items():
        base = variable.get("source_name", "").split("[")[0].strip()
        if base and base not in known:
            issues.append(_issue("source_name", "error", name, f"'{base}' is not in the model file"))
        status = (variable.get("provenance") or {}).get("status")
        if status not in STATUSES:
            issues.append(_issue("provenance", "error", name,
                                 f"provenance.status must be one of {sorted(STATUSES)}"))
        if variable.get("kind") != "lookup" and variable.get("role") not in ROLES:
            issues.append(_issue("role", "warning", name, f"role should be one of {sorted(ROLES)}"))
    issues.append(_issue("equations", "info", None,
                         f"equations executed from the author file ({len(known)} variables, "
                         f"PySD {listing.get('pysd')}); equation-level tests not applicable"))
    return model, issues


def run_checks(spec, samples=5, base_overrides=None):
    """Levels 1 and 2 for one specification. Returns a report dictionary.

    `base_overrides` are the settings of the paper's base run. They matter when an author
    model file's defaults differ from the paper's base case (for example a technology that
    the file introduces only after the horizon), where checks on the defaults would test a
    run in which nothing moves.
    """
    if base_overrides:
        spec = apply_overrides(spec, base_overrides)
    report = {"level1": {"passed": False, "issues": []}, "level2": {"passed": False, "issues": []}}
    if is_file_backend(spec):
        model, issues = file_structure(spec)
        report["level1"]["issues"] = issues
        report["level1"]["passed"] = model is not None and not any(
            i["severity"] == "error" for i in issues)
        if model is None:
            return report, None, None
        try:
            base = model.run()
        except SpecError as error:
            report["level2"]["issues"] = [_issue("run", "error", None, str(error))]
            return report, model, None
        base.pop("_snapshots", None)
        level2, metrics = numerical(spec, model, base)
        if model.adapters:
            metrics["compatibility_adapters"] = model.adapters
        report["level2"].update(issues=level2, metrics=metrics,
                                passed=not any(i["severity"] == "error" for i in level2))
        return report, model, base
    model, issues = structure(spec)
    report["level1"]["issues"] = issues
    if model is None:
        return report, None, None
    report["level1"]["issues"] += [
        _issue("units", "error" if "mixes" in i["message"] else "warning", i["variable"],
               i["message"]) for i in check_units(model)]
    span = model.stop - model.start
    times = [model.start + span * (k + 0.5) / samples for k in range(samples)]
    failure = None
    try:
        base = model.run(snapshots=times)
    except SpecError as error:
        # The base run fails; still test the causal structure on the initial state.
        failure = str(error)
        report["level2"]["issues"] = [_issue("run", "error", None, failure)]
        try:
            short = copy.deepcopy(spec)
            short["time"]["stop"] = model.start + model.dt
            short["time"].pop("saveper", None)
            base = Model(short).run(snapshots=[model.start])
        except SpecError:
            report["level1"]["passed"] = not any(i["severity"] == "error" for i in issues)
            return report, model, None
    links = link_signs(model, base, spec.get("causal_links", []), samples)
    loops = loop_checks(model, links, spec.get("loops", []))
    report["level1"]["causal_links"] = links
    report["level1"]["loops"] = loops
    for row in links:
        if row["status"] in ("mismatch", "absent", "unknown_variable"):
            report["level1"]["issues"].append(_issue(
                "causal_link", "error", row["to"],
                f"{row['from']} -> {row['to']} declared '{row['declared']}', "
                f"equations give '{row.get('observed')}' ({row['status']})"))
    for row in loops:
        if row["status"] in ("open", "mismatch", "unknown_variable"):
            report["level1"]["issues"].append(_issue(
                "loop", "error", None,
                f"loop {row['name']} declared {row['declared']}: {row['status']} "
                f"{row.get('broken', row.get('observed', ''))}"))
    report["level1"]["passed"] = not any(
        i["severity"] == "error" for i in report["level1"]["issues"])
    if failure is not None:
        return report, model, None
    level2, metrics = numerical(spec, model, base)
    report["level2"].update(issues=level2, metrics=metrics,
                            passed=not any(i["severity"] == "error" for i in level2))
    base.pop("_snapshots", None)
    return report, model, base
