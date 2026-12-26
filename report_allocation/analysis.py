"""SUBSTANTIVE: score saved agent decisions against rules, chance and hindsight.

    python -m report_allocation.analysis --study STUDY --out report_allocation/results/agents_v2

Reads ``decisions.json``; makes no model calls.  Besides caught conflicts and
false flags at the main cutoff it reports what a single cutoff can hide:
other flag cutoffs, catches with a minimum warning time, and the Brier score
of the pair probabilities, which uses no cutoff.  Intervals resample UTC days.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path

import numpy as np

from . import agents, conflicts, features, policies, snapshots
from .forecasts import FlowDraws
from .run_baselines import FLOW_DRAWS
from .uncertainty import day_bootstrap
from .windows import SITES, load_site

CUTOFFS = (0.1, 0.2, 0.3, 0.5)
WARNING_MIN = (2, 5)  # minimum minutes between decision and loss of separation
RANDOM_DRAWS = 50
REFERENCES = ("fixed_rule", "borderline_rule", "no_extra_reports")
_STATE = {}


def _start(study, config):
    forecaster = FlowDraws(FLOW_DRAWS)
    _STATE.update(config=config, forecaster=forecaster, sites={
        site: (windows, snapshots.build(windows, config["snapshots"], seed=config["seed"]))
        for site in SITES for windows in [load_site(study, site)]})


def _snapshot(row):
    """Per-pair outcome arrays for one snapshot under every policy."""
    config, forecaster = _STATE["config"], _STATE["forecaster"]
    windows, groups = _STATE["sites"][row["site"]]
    index = groups[row["snapshot"]]
    w, budget, separation = windows.subset(index), config["budget"], config["separation_nm"]
    sealed = conflicts.score_snapshot(w, forecaster, separation_nm=separation,
                                      flag_probability=config["flag_probability"])
    view = {"aircraft": features.aircraft_table(w), "separation_nm": separation,
            "pairs": features.pair_table(w, forecaster, separation_nm=separation)}
    outside = features.developing_pairs(view["pairs"], separation)
    n = len(w)
    masks = {"no_extra_reports": np.zeros(n, bool), "every_aircraft": np.ones(n, bool),
             "borderline_rule": policies.rule_borderline(view["aircraft"], outside, budget),
             "procedure_in_code": agents.procedure_in_code(view, budget),
             "best_in_hindsight": policies.best_allocation(sealed, budget)[0]}
    for name, level in row["levels"].items():
        masks[name] = np.zeros(n, bool)
        masks[name][level["aircraft"]] = True
    rows = np.arange(len(sealed.pairs))

    def probability(mask):
        return sealed.probability[rows, 2 * mask[sealed.pairs[:, 0]] + mask[sealed.pairs[:, 1]]]

    rng = np.random.default_rng(config["seed"] + row["snapshot"])
    chance = []
    for _ in range(RANDOM_DRAWS):
        mask = np.zeros(n, bool)
        mask[rng.choice(n, min(budget, n), replace=False)] = True
        chance.append(probability(mask))
    return {"site": row["site"], "days": w.utc_day[sealed.pairs], "truth": sealed.developing,
            "loss_min": sealed.loss_time_s / 60, "unique": np.sort(index[sealed.pairs], axis=1),
            "p": {name: probability(mask) for name, mask in masks.items()},
            "reports": {name: int(mask.sum()) for name, mask in masks.items()},
            "random": np.array(chance).reshape(RANDOM_DRAWS, -1),
            "agree": int((masks["full_procedure"] & masks["procedure_in_code"]).sum())}


def analyze(study, saved):
    config = saved["config"]
    with ProcessPoolExecutor(max(1, min(8, (os.cpu_count() or 2) // 2)), initializer=_start,
                             initargs=(study, config)) as pool:
        scored = list(pool.map(_snapshot, saved["decisions"], chunksize=8))
    out = {}
    for site in SITES:
        rows = [s for s in scored if s["site"] == site]
        decisions = [d["levels"] for d in saved["decisions"] if d["site"] == site]
        if not rows:
            continue
        days, truth = np.concatenate([s["days"] for s in rows]), np.concatenate([s["truth"] for s in rows])
        loss, unique = np.concatenate([s["loss_min"] for s in rows]), np.concatenate([s["unique"] for s in rows])
        p = {name: np.concatenate([s["p"][name] for s in rows]) for name in rows[0]["p"]}
        cutoff = config["flag_probability"]
        policies_out = {}
        for name, value in p.items():
            flag = value >= cutoff
            entry = {"reports": sum(s["reports"][name] for s in rows),
                     "caught": int((flag & truth).sum()), "false_flags": int((flag & ~truth).sum()),
                     "brier": float(np.mean((value - truth) ** 2)),
                     "caught_with_warning": {str(m): int((flag & truth & (loss >= m)).sum()) for m in WARNING_MIN},
                     "by_cutoff": {str(c): [int(((value >= c) & truth).sum()), int(((value >= c) & ~truth).sum())]
                                   for c in CUTOFFS}}
            for reference in REFERENCES:
                change = flag.astype(int) - (p[reference] >= cutoff).astype(int)
                brier = (value - truth) ** 2 - (p[reference] - truth) ** 2
                entry[f"vs_{reference}"] = {
                    key: day_bootstrap(days[:, 0], days[:, 1], v, seed=config["seed"])
                    for key, v in (("caught", change * truth), ("false_flags", change * ~truth), ("brier_sum", brier))}
            if name in decisions[0]:
                entry.update(calls=sum(d[name]["calls"] for d in decisions),
                             cost_usd=sum(d[name]["cost_usd"] for d in decisions),
                             invalid=sum(not d[name]["valid"] for d in decisions))
            policies_out[name] = entry
        random = np.concatenate([s["random"] for s in rows], axis=1) >= cutoff
        chosen = [d["self_chosen"]["chosen_level"] for d in decisions]
        out[site] = {
            "snapshots": len(rows), "scorable_pairs": len(truth), "conflicts": int(truth.sum()),
            "unique_conflicts": len(np.unique(unique[truth], axis=0)), "days": len(np.unique(days)),
            "conflicts_with_warning": {str(m): int((truth & (loss >= m)).sum()) for m in WARNING_MIN},
            "random": {"caught": float((random & truth).sum(axis=1).mean()),
                       "false_flags": float((random & ~truth).sum(axis=1).mean())},
            "procedure_agreement": sum(s["agree"] for s in rows) / max(1, policies_out["full_procedure"]["reports"]),
            "level_6_choices": {str(k): chosen.count(k) for k in sorted(set(chosen), key=str)},
            "policies": policies_out}
    return out


def _interval(values, digits=0):
    return "{:+.{d}f} [{:+.{d}f}, {:+.{d}f}]".format(*values, d=digits)


def report(saved, results):
    c = saved["config"]
    lines = ["# Extra-report allocation: agent levels", "",
             f"Model {c['model']} (reasoning {c['effort']}), {c['budget']} extra reports per snapshot, "
             f"{c['separation_nm']:.0f} NM, flow-matching forecasts, flag cutoff {c['flag_probability']:.0%}. "
             f"Ledger spend ${saved['spent_usd']:.2f}.", "",
             "Intervals are 95%, from resampling UTC days, and are not adjusted for the number of comparisons.", ""]
    for site, r in results.items():
        table, none = r["policies"], r["policies"]["no_extra_reports"]
        lines += [f"## {site}", "",
                  f"{r['snapshots']} snapshots, {r['conflicts']} near-conflicts ({r['unique_conflicts']} distinct "
                  f"aircraft pairs) from {r['days']} days.", "",
                  "| Policy | caught | false flags | extra caught per report | false flags removed per report | "
                  "Brier x1000 | calls | USD | invalid |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for name, e in table.items():
            per = ["-", "-"] if not e["reports"] else [
                f"{(e['caught'] - none['caught']) / e['reports']:+.4f}",
                f"{(none['false_flags'] - e['false_flags']) / e['reports']:+.4f}"]
            lines.append(f"| {name} | {e['caught']} | {e['false_flags']} | {per[0]} | {per[1]} | "
                         f"{1000 * e['brier']:.2f} | {e.get('calls', 0)} | {e.get('cost_usd', 0):.2f} | "
                         f"{e.get('invalid', 0)} |")
        lines.append(f"| random | {r['random']['caught']:.1f} | {r['random']['false_flags']:.1f} | | | | 0 | 0.00 | 0 |")
        lines += ["", "| Policy | caught, minus fixed rule | false flags, minus fixed rule | caught, minus "
                  "borderline rule | false flags, minus borderline rule |", "|---|---:|---:|---:|---:|"]
        for name, e in table.items():
            if name not in ("no_extra_reports", "every_aircraft"):
                lines.append(f"| {name} | " + " | ".join(_interval(e[f"vs_{ref}"][k]) for ref in REFERENCES[:2]
                                                          for k in ("caught", "false_flags")) + " |")
        lines += ["", "Caught / false flags at other cutoffs, and catches with minimum warning:", "",
                  "| Policy | " + " | ".join(f"cutoff {x}" for x in CUTOFFS)
                  + " | " + " | ".join(f"{m}+ min warning (of {r['conflicts_with_warning'][str(m)]})" for m in WARNING_MIN)
                  + " |", "|---|" + "---:|" * (len(CUTOFFS) + len(WARNING_MIN))]
        for name, e in table.items():
            lines.append(f"| {name} | " + " | ".join("{} / {}".format(*e["by_cutoff"][str(x)]) for x in CUTOFFS)
                         + " | " + " | ".join(str(e["caught_with_warning"][str(m)]) for m in WARNING_MIN) + " |")
        lines += ["", f"Agent picks matching the procedure computed in code: {r['procedure_agreement']:.0%}. "
                  f"Levels picked by the self-chosen agent: {r['level_6_choices']}.", ""]
    lines += ["The self-chosen row's calls and cost include its chosen level's calls, which are shared with that "
              "level's row and paid once.", ""]
    return "\n".join(lines)


def write(study, out):
    saved = json.loads((Path(out) / "decisions.json").read_text())
    results = analyze(study, saved)
    (Path(out) / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    text = report(saved, results)
    (Path(out) / "REPORT.md").write_text(text)
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    arguments = parser.parse_args()
    print(write(arguments.study, arguments.out))
