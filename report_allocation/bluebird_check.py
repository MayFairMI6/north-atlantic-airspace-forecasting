"""SUBSTANTIVE: is the simulated airspace close enough to the recorded one to use?

    python -m report_allocation.bluebird_check --study STUDY --simulated DIR

Compares two-report constant-velocity errors in both reporting states and the
course changes between reports.  Recorded values are split by parity of UTC
day: odd days supply the turns and the fit of ``turn_scale``; even days are
the check.  With flow draws present it also reports how much the best possible
choice gains over the rules, the reason to run agents at all.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import conflicts, features, policies
from .bluebird_airspace import recorded_changes, usable
from .forecasts import STATES, FlowDraws, constant_velocity
from .windows import SITES, load_npz, load_site


def load_simulated(folder, site):
    """(windows, scenario row groups, (time_s, xy))"""
    folder = Path(folder)
    meta = json.loads((folder / "manifest.json").read_text())["sites"][site]
    windows = load_npz(folder / f"{site}_positions.npz", site, meta["lat0_deg"])
    scenario = np.load(folder / f"{site}_positions.npz")["scenario"]
    tracks = np.load(folder / f"{site}_tracks.npz")
    groups = [np.flatnonzero(scenario == k) for k in np.unique(scenario)]
    return windows, groups, (tracks["time_s"], tracks["xy"])


def errors(windows):
    out = {}
    for state in STATES:
        km = np.linalg.norm(constant_velocity(windows, state, windows.horizon_s) - windows.truth_xy, axis=1) / 1000
        out[state] = {"median_km": float(np.median(km)), "mean_km": float(km.mean()),
                      "p90_km": float(np.quantile(km, 0.9))}
    turn = np.abs(recorded_changes(windows)[0])
    out["turn_deg"] = {"median": float(np.median(turn)), "p90": float(np.quantile(turn, 0.9))}
    return out


def headroom(windows, groups, track, forecaster, *, budget=4, separation_nm=50.0):
    """Caught / false flags for no reports, rules, every aircraft and hindsight best."""
    names = ("none", "closest", "borderline", "every_aircraft", "best_in_hindsight")
    total = {name: np.zeros(2, int) for name in names}
    conflicts_total = visible = useful = 0
    for index in groups:
        w = windows.subset(index)
        score = conflicts.score_snapshot(w, forecaster, separation_nm=separation_nm,
                                         track=(track[0], track[1][index].astype(float)))
        table = features.aircraft_table(w)
        pairs = features.developing_pairs(features.pair_table(w, forecaster, separation_nm=separation_nm), separation_nm)
        n = len(w)
        masks = (np.zeros(n, bool), policies.rule_closest(table, pairs, budget),
                 policies.rule_borderline(table, pairs, budget), np.ones(n, bool),
                 policies.best_allocation(score, budget)[0])
        for name, mask in zip(names, masks, strict=True):
            total[name] += score.outcome(mask)
        conflicts_total += int(score.developing.sum())
        visible += score.visible_pairs
        useful += len(score.relevant_aircraft()) > 0
    return {"scenarios": len(groups), "conflicts": conflicts_total, "already_inside_pairs": visible,
            "share_where_a_report_matters": useful / len(groups),
            "caught_false": {name: value.tolist() for name, value in total.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--simulated", type=Path, required=True)
    args = parser.parse_args()
    result = {}
    for site in SITES:
        recorded = load_site(args.study, site)
        recorded = recorded.subset(usable(recorded))
        windows, groups, track = load_simulated(args.simulated, site)
        odd = recorded.utc_day % 2 == 1
        result[site] = {"recorded_odd_days": errors(recorded.subset(np.flatnonzero(odd))),
                        "recorded_even_days": errors(recorded.subset(np.flatnonzero(~odd))),
                        "simulated": errors(windows)}
        draws = args.simulated / "flow_draws"
        if draws.exists():
            result[site]["headroom"] = headroom(windows, groups, track, FlowDraws(draws))
    (args.simulated / "check.json").write_text(json.dumps(result, indent=1) + "\n")
    for site, r in result.items():
        print(site)
        for name in ("recorded_odd_days", "recorded_even_days", "simulated"):
            print(f"  {name:19s}", "  ".join(f"{k} " + "/".join(f"{x:.1f}" for x in v.values()) for k, v in r[name].items()))
        if "headroom" in r:
            print("  ", json.dumps(r["headroom"]))


if __name__ == "__main__":
    main()
