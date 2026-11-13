"""PROCEDURAL: numbers for the probabilistic history-selection follow-up slide (appendix A3).
Reads outputs/forecast_pilot/jfk_random_history_v1/results.json, recomputes the table, asserts the report values
and the claims made on the slide, and writes random_history_numbers_v3.json.
Per-policy value = mean over the ten training seeds of (mean over that policy's history draws of the error of the
mean of 20 sampled trajectories). Deterministic policies have one history per seed. Metres.
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/make_random_history_v3.py
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
R = json.loads((ROOT / "outputs/forecast_pilot/jfk_random_history_v1/results.json").read_text())

assert R["seeds"] == list(range(1, 11)) and R["optimizer_steps"] == 1500 and R["flow_draws_per_history"] == 20 and R["euler_steps"] == 20
assert R["stochastic_history_repeats"] == 8 and R["splits"] == {"train": 371, "validation": 277, "test": 667}
POL = ["recent", "uniform", "event", "random", "motion_random"]
per = {}
for p in POL:
    rows = sorted((r for r in R["runs"] if r["policy"] == p), key=lambda r: r["seed"])
    assert [r["seed"] for r in rows] == R["seeds"]
    reps = 8 if p.endswith("random") else 1
    assert all(len(r["repeat_metrics"]) == reps for r in rows)
    ade = np.array([np.mean([m["average"] for m in r["repeat_metrics"]]) for r in rows])   # one number per seed
    fde = np.array([np.mean([m["final"] for m in r["repeat_metrics"]]) for r in rows])
    avg_hist = np.array([r["averaged_histories"]["average"] for r in rows])
    per[p] = dict(ade=ade, fde=fde, avg_hist=avg_hist, all_repeat_ade=[m["average"] for r in rows for m in r["repeat_metrics"]])

cv = R["constant_velocity"]
T = {"cv": [cv["average"], cv["final"]], "policies": {}}
for p in POL:
    T["policies"][p] = {"ade": float(per[p]["ade"].mean()), "fde": float(per[p]["fde"].mean()), "ade_sd": float(per[p]["ade"].std(ddof=1)),
                        "ade_by_seed": per[p]["ade"].tolist(), "avg_histories_ade": float(per[p]["avg_hist"].mean())}

def approx(a, b, tol=0.005):
    assert abs(a - b) <= tol, (a, b)

# values given in the brief and the report
approx(cv["average"], 22.18); approx(cv["final"], 44.06)
for p, (a, f, sd) in {"recent": (24.46, 47.57, 0.24), "uniform": (25.24, 49.40, 0.39), "event": (25.67, 50.25, 0.41), "random": (24.96, 48.72, 0.21), "motion_random": (24.96, 48.73, 0.21)}.items():
    approx(T["policies"][p]["ade"], a); approx(T["policies"][p]["fde"], f); approx(T["policies"][p]["ade_sd"], sd)
# claims on the slide
learned = ["uniform", "event", "random", "motion_random"]
T["recent_best_seeds"] = int(sum(all(per["recent"]["ade"][i] < per[q]["ade"][i] for q in learned) for i in range(10)))
assert T["recent_best_seeds"] == 10
T["stochastic_beating_cv"] = int(sum(a < cv["average"] for p in ("random", "motion_random") for a in per[p]["all_repeat_ade"]))
assert T["stochastic_beating_cv"] == 0                                    # no individual seed-repeat aggregate beat constant velocity
approx(T["policies"]["random"]["avg_histories_ade"], 24.85); approx(T["policies"]["motion_random"]["avg_histories_ade"], 24.85)
assert T["policies"]["recent"]["ade"] < T["policies"]["random"]["ade"] < T["policies"]["uniform"]["ade"]          # randomized sit between recent and spaced
assert abs(T["policies"]["random"]["ade"] - T["policies"]["motion_random"]["ade"]) < 0.01
(OUT / "random_history_numbers_v3.json").write_text(json.dumps(T, indent=1))
print("ok", {p: (round(v["ade"], 2), round(v["fde"], 2)) for p, v in T["policies"].items()}, "recent best on", T["recent_best_seeds"], "seeds")
