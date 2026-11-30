"""Engine checks against closed-form solutions and hand-computed delays."""

import math

from system2planner.sdkit import Model, SpecError, simulate
from system2planner.sdkit.checks import run_checks
from system2planner.sdkit.targets import evaluate_targets

P = {"status": "stated", "where": "test"}


def var(kind, equation, units, role="endogenous", **extra):
    return {"kind": kind, "equation": equation, "units": units, "role": role,
            "provenance": P, **extra}


def bass(dt=0.0625):
    return {
        "time": {"start": 0, "stop": 20, "dt": dt, "unit": "year", "saveper": 1},
        "variables": {
            "potential": var("stock", "-adoption", "person", initial="total - 10"),
            "adopters": var("stock", "adoption", "person", initial="10"),
            "adoption": var("flow", "p * potential + q * potential * adopters / total",
                            "person/year"),
            "total": var("constant", "1000", "person", "exogenous"),
            "p": var("constant", "0.03", "1/year", "decision"),
            "q": var("constant", "0.38", "1/year", "exogenous"),
        },
        "conserved": [{"name": "people", "stocks": ["potential", "adopters"]}],
        "causal_links": [{"from": "adopters", "to": "adoption", "sign": "+"},
                         {"from": "adoption", "to": "adopters", "sign": "+"},
                         {"from": "potential", "to": "adoption", "sign": "+"},
                         {"from": "adoption", "to": "potential", "sign": "-"}],
        "loops": [{"name": "R1", "type": "R", "path": ["adopters", "adoption"]},
                  {"name": "B1", "type": "B", "path": ["potential", "adoption"]}],
    }


def bass_exact(t, m=1000.0, a0=10.0, p=0.03, q=0.38):
    c = (m - a0) / (p * m + q * a0)
    e = math.exp(-(p + q) * t)
    return m * (1 - p * c * e) / (1 + q * c * e)


def test_bass_converges_to_closed_form():
    errors = []
    for dt in (0.0625, 0.03125):
        run = simulate(bass(dt))
        errors.append(max(abs(a - bass_exact(t)) for t, a in zip(run["time"], run["adopters"])))
    assert errors[1] < errors[0] < 5.0
    assert 1.8 < errors[0] / errors[1] < 2.2  # first-order Euler


def test_checks_pass_and_catch_a_sign_error():
    report, _, _ = run_checks(bass())
    assert report["level1"]["passed"], report["level1"]["issues"]
    assert report["level2"]["passed"], report["level2"]["issues"]
    assert {r["name"]: r["status"] for r in report["level1"]["loops"]} == {"R1": "match",
                                                                           "B1": "match"}
    broken = bass()
    broken["variables"]["potential"]["equation"] = "adoption"
    report, _, _ = run_checks(broken)
    assert not report["level1"]["passed"]
    assert not report["level2"]["passed"]  # people are no longer conserved


def test_units_flag_a_mixed_sum():
    spec = bass()
    spec["variables"]["adoption"]["equation"] = "p * potential + total"
    report, _, _ = run_checks(spec)
    assert any(i["check"] == "units" and i["severity"] == "error"
               for i in report["level1"]["issues"])


def test_delays_and_lookup():
    spec = {
        "time": {"start": 0, "stop": 10, "dt": 0.25, "unit": "year"},
        "variables": {
            "signal": var("aux", "step(4, 2)", "widget/year", "exogenous"),
            "late": var("aux", "delay_fixed(signal, 3, 0)", "widget/year"),
            "smoothed": var("aux", "smooth(signal, 2, 0)", "widget/year"),
            "pipeline": var("aux", "delay3(signal, 3, 0)", "widget/year"),
            "level": var("stock", "signal - pipeline", "widget", initial="0"),
            "shape": var("aux", "lookup(table, time) + with_lookup(time, [[0, 0], [10, 1]])",
                         "1"),
            "table": {"kind": "lookup", "points": [[0, 1], [5, 2], [10, 2]], "units": "1"},
        },
    }
    run = Model(spec).run()
    at = dict(zip(run["time"], range(len(run["time"]))))
    assert run["late"][at[4.75]] == 0 and run["late"][at[5.0]] == 4
    assert abs(run["shape"][at[2.5]] - (1.5 + 0.25)) < 1e-12
    assert 0 < run["smoothed"][at[4.0]] < 4 and run["smoothed"][at[10.0]] > 3.9
    # Material in a third-order delay: inflow minus outflow accumulates to rate * delay.
    assert abs(run["level"][at[10.0]] - 4 * 3) < 0.6


def test_errors_are_reported():
    spec = bass()
    spec["variables"]["adoption"]["equation"] = "p * potental"
    try:
        Model(spec)
    except SpecError as error:
        assert "potental" in str(error)
    else:
        raise AssertionError("undefined name accepted")
    loop = bass()
    loop["variables"]["x"] = var("aux", "y + 1", "1")
    loop["variables"]["y"] = var("aux", "x + 1", "1")
    try:
        Model(loop)
    except SpecError as error:
        assert "algebraic loop" in str(error)
    else:
        raise AssertionError("algebraic loop accepted")


def test_targets():
    spec = bass()
    experiments = [{"id": "base", "overrides": {}}, {"id": "push", "overrides": {"p": 0.06}}]
    targets = [
        {"id": "T1", "kind": "series", "level": 3, "experiment": "base", "variable": "adopters",
         "points": [[t, bass_exact(t)] for t in (2, 5, 10, 15)], "tolerance": {"rel": 0.02}},
        {"id": "T2", "kind": "point", "level": 3, "experiment": "base",
         "variable": "adopters / total", "time": 20, "value": 1.0, "tolerance": {"abs": 0.01}},
        {"id": "T3", "kind": "difference", "level": 4, "experiment": "push", "reference": "base",
         "variable": "adopters", "time": 5, "sign": "+"},
        {"id": "T4", "kind": "ordering", "level": 4, "experiments": ["push", "base"],
         "variable": "adopters", "time": 5, "order": "descending"},
        {"id": "T5", "kind": "point", "level": 4, "experiment": "push", "variable": "adopters",
         "time": 5, "value": 1.0, "tolerance": {"abs": 1.0}, "split": "holdout"},
    ]
    report, _ = evaluate_targets(spec, experiments, targets, "dev")
    assert report["level3"]["passed"] and report["level4"]["passed"], report
    report, _ = evaluate_targets(spec, experiments, targets, "holdout")
    assert not report["level4"]["passed"]


if __name__ == "__main__":
    for name, function in sorted(globals().items()):
        if name.startswith("test_"):
            function()
            print("ok", name)
