"""SUBSTANTIVE. Open the Bluebird panels only after all paired choices verify."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations, product
from math import isclose, isfinite
from pathlib import Path
from statistics import fmean

import numpy as np

from . import clearance_decisions_score as clearance_score
from . import map_reading as records
from . import mixed_panel_profiles as profiles
from . import mixed_panel_routing as study
from . import visual_decisions_score as scoring


CONTROL, SELECTIVE = study.ARMS
INTERACTION = profiles.frozen.INTERACTION
ARM_LABELS = {CONTROL: "Luna only", SELECTIVE: "Selective Astra"}


def _claims(reply, routes):
    return [{"candidate_id": row["candidate_id"], "frame_id": row["frame_id"], "band": row["band"],
             "expected_value": "intersects" if row["geometry_intersects"] else "separate",
             "value": reply["answer"]["intersections"][row["candidate_id"]]["value"]}
            for row in routes]


def score_profile(out, case_id, choices):
    panel_path = out / "unblinded_panels" / f"{case_id}.json"
    if not panel_path.is_file():
        panel = profiles.stage_two().hidden_panel(case_id)
        records.commit(panel_path, panel)
    panel = records.read(panel_path)
    if panel["profile"] != profiles.specification()[case_id] or panel["case_id"] != case_id:
        raise ValueError("The unblinded panel belongs to a different profile")
    index = {item["candidate_id"]: item for item in panel["candidates"]}
    if len(index) != 8 or len(panel["candidates"]) != 8 or set(index) != {row["candidate_id"] for row in choices["routes"]}:
        raise ValueError("The unblinded panel and issue evidence require the same eight distinct candidates")
    values = {cid: row[INTERACTION] for cid, row in index.items()}
    for row in index.values():
        cells = row["flow_cell_horizontal_error_km"]
        computed = (cells["turn_long"] - cells["turn_short"]) - (cells["straight_long"] - cells["straight_short"])
        if not isfinite(row[INTERACTION]) or not isclose(row[INTERACTION], computed, rel_tol=0, abs_tol=1e-10):
            raise ValueError("The signed interaction differs from the four outcome cells")
    mean = fmean(values.values())

    def pair(ids):
        return scoring.score_pair(ids, index, mean)

    all_pairs = [pair(ids) for ids in combinations(index, 2)]
    cross_wind = [row for row in all_pairs if row["covers_both_winds"]]
    if len(cross_wind) != 16:
        raise ValueError("Each panel requires four candidates per wind")
    arms = {arm: {"score": pair(choices["final"][arm]["pair"]),
                  "claims": _claims(choices["final"][arm], choices["routes"])} for arm in study.ARMS}
    for arm in study.ARMS:
        arms[arm]["per_profile_cost_usd"] = choices["final"][arm]["receipt"]["estimated_cost_usd"]
    shared = [row["receipt"] for row in choices["proposals"].values()] + [choices["luna"]["receipt"]]
    shared_cost = sum(row["estimated_cost_usd"] for row in shared)
    astra_cost = 0 if choices["astra"] is None else choices["astra"]["receipt"]["estimated_cost_usd"]
    for arm in study.ARMS:
        arms[arm]["estimated_cost_if_run_alone_usd"] = (shared_cost + arms[arm]["per_profile_cost_usd"]
                                                        + (astra_cost if arm == SELECTIVE else 0))
    return {
        "case_id": case_id, "boundary_id": choices["boundary_id"], "routed": choices["routed"],
        "panel_sha256": records.digest(panel_path), "panel_mean_interaction_km": mean,
        "candidate_interactions_km": values, "arms": arms,
        "paired_loss_difference_km": arms[SELECTIVE]["score"]["loss_km"] - arms[CONTROL]["score"]["loss_km"],
        "pair_changed": set(arms[CONTROL]["score"]["pair"]) != set(arms[SELECTIVE]["score"]["pair"]),
        "luna_claims": _claims(choices["luna"], choices["routes"]),
        "astra_claims": _claims(choices["astra"], choices["routes"]) if choices["astra"] else [],
        "routing": choices["routes"], "astra_elapsed_s": choices["astra"]["receipt"]["elapsed_s"] if choices["astra"] else None,
        "baseline_loss_km": {"cross_wind": fmean(row["loss_km"] for row in cross_wind),
                             "any_pair": fmean(row["loss_km"] for row in all_pairs)},
        "oracle": min(all_pairs, key=lambda row: row["loss_km"]),
        "cross_wind_oracle": min(cross_wind, key=lambda row: row["loss_km"]),
        "proposal_scores": {role: pair(item["pair"]) for role, item in choices["proposals"].items()},
        "reader_scores": {"luna": pair(choices["luna"]["pair"]),
                          "astra": pair(choices["astra"]["pair"]) if choices["astra"] else None},
    }


def paired_summary(rows):
    strata = [[row["paired_loss_difference_km"] for row in rows if row["boundary_id"] == site] for site in profiles.SITES]
    if [len(group) for group in strata] != [4, 4]:
        raise ValueError("The planned paired analysis requires four profiles per boundary")
    # Uniform sampling within each stratum yields exactly 4**4 distinct
    # ordered draws per site, and 65,536 equally weighted joint draws.
    first, second = (np.array([sum(draw) for draw in product(group, repeat=len(group))]) for group in strata)
    means = (first[:, None] + second) / len(rows)
    result = scoring._summarize_differences([value for group in strata for value in group])
    result["bootstrap_interval_95_km"] = np.quantile(means, (0.025, 0.975)).tolist()
    result["bootstrap_draws"] = means.size
    result["by_boundary_mean_difference_km"] = {site: fmean(group) for site, group in zip(profiles.SITES, strata, strict=True)}
    return result


def summary(rows, sealed):
    routed = [row for row in rows if row["routed"]]
    luna = [claim for row in rows for claim in row["luna_claims"]]
    luna_routed = [claim for row in routed for claim in row["luna_claims"]]
    astra = [claim for row in routed for claim in row["astra_claims"]]
    triggers = Counter(reason for row in rows for case in row["routing"] for reason in case["escalation_reasons"])
    trigger_profiles = Counter(reason for row in rows
                               for reason in {cause for case in row["routing"] for cause in case["escalation_reasons"]})
    receipts = [receipt for value in sealed["profiles"].values() for receipt in study._all_receipts(value)]
    by_model = {}
    for model in sorted({row["model"] for row in receipts}):
        items = [item for item in receipts if item["model"] == model]
        by_model[model] = {"calls": len(items), "estimated_cost_usd": sum(row["estimated_cost_usd"] for row in items),
                           "input_tokens": sum(row["usage"]["input_tokens"] for row in items),
                           "output_tokens": sum(row["usage"]["output_tokens"] for row in items)}
    by_arm = {arm: {
        "mean_loss_km": fmean(row["arms"][arm]["score"]["loss_km"] for row in rows),
        "cross_wind_pairs": sum(row["arms"][arm]["score"]["covers_both_winds"] for row in rows),
        "final_classifications": clearance_score._classify([claim for row in rows for claim in row["arms"][arm]["claims"]]),
        "estimated_standalone_cost_usd": sum(row["arms"][arm]["estimated_cost_if_run_alone_usd"] for row in rows),
    } for arm in study.ARMS}
    return {
        "profiles": len(rows), "paired_decisions": 2 * len(rows), "routed_profiles": len(routed),
        "changed_pairs": sum(row["pair_changed"] for row in rows), "by_arm": by_arm,
        "paired": paired_summary(rows),
        "routed_profiles_paired": scoring._summarize_differences([row["paired_loss_difference_km"] for row in routed]) if routed else None,
        "expected_loss_km": {**{key: fmean(row["baseline_loss_km"][key] for row in rows) for key in ("cross_wind", "any_pair")},
                             "oracle": fmean(row["oracle"]["loss_km"] for row in rows),
                             "cross_wind_oracle": fmean(row["cross_wind_oracle"]["loss_km"] for row in rows)},
        "classifications": {"luna_all": clearance_score._classify(luna), "luna_routed": clearance_score._classify(luna_routed),
                            "astra_routed": clearance_score._classify(astra)},
        "trigger_candidate_counts": dict(triggers), "trigger_profile_counts": dict(trigger_profiles),
        "ambiguous_regions": sum(row["band"] == "ambiguous" for row in luna),
        "provider": {"calls": sealed["calls"], "estimated_cost_usd": sealed["estimated_cost_usd"], "by_model": by_model,
                     "studio_workflow_elapsed_call_s": sum(item["elapsed_s"] for item in receipts),
                     "astra_total_elapsed_call_s": sum(row["astra_elapsed_s"] for row in routed)},
    }


def report(result):
    summary = result["summary"]
    pair = summary["paired"]
    lo, hi = pair["bootstrap_interval_95_km"]
    provider = summary["provider"]
    geometry = summary["classifications"]["luna_all"]
    rows = [
        "# Selective Astra review on mixed Bluebird panels", "",
        "Eight fresh simulated profiles, four per boundary, were selected using only forecast regions derived from three "
        "reports available through issue. The forecast horizon was 10 minutes. Each of the eight menus contained both "
        f"intersecting and separate regions. The 64 issue regions included {geometry['eligible_intersections']} "
        f"intersections and {geometry['eligible_separations']} separations, with {summary['ambiguous_regions']} regions "
        "inside the rendering ambiguity band. The full decision records were sealed and checked against provider receipts "
        "before evaluating either realized post-issue maneuver.", "",
        "The paired decisions share identical dark maps, proposals, first Luna map reading and exact signed clearances. "
        "One independent Astra map reader was called when Luna disagreed with numeric geometry or any of the eight "
        "regions fell within the archived rendering ambiguity band. Only the selective final analyst saw Astra's reply. "
        "For profiles without a trigger, one Luna choice served both policies.", "",
        "## Scenario-selection loss", "",
        "Loss is the absolute difference between the selected pair's mean signed report-gap-by-turn interaction and the "
        "full panel mean. Lower is better.", "",
        "| Policy | Mean loss (km) | Cross-wind pairs | Final geometry correct |",
        "|---|---:|---:|---:|",
    ]
    for arm in study.ARMS:
        row = summary["by_arm"][arm]
        counts = row["final_classifications"]
        rows.append(f"| {ARM_LABELS[arm]} | {row['mean_loss_km']:.4f} | {row['cross_wind_pairs']}/8 | {counts['correct']}/{counts['claims']} |")
    expected = summary["expected_loss_km"]
    rows.extend([
        "",
        f"Selective review routed {summary['routed_profiles']}/8 profiles and changed {summary['changed_pairs']}/8 pairs. "
        f"The paired selective-minus-Luna loss was {pair['mean_difference_km']:+.4f} km "
        f"(exploratory 95% boundary-stratified bootstrap interval [{lo:+.4f}, {hi:+.4f}] km). "
        f"Loss fell on {pair['negative_profiles']} profiles, rose on {pair['positive_profiles']} and tied on "
        f"{pair['tied_profiles']} (two-sided exact sign test p = {pair['two_sided_exact_sign_p']:.3f}). "
        f"Expected loss for uniformly random cross-wind pairs was {expected['cross_wind']:.4f} km, and for all "
        f"distinct pairs it was {expected['any_pair']:.4f} km. The best attainable pairs averaged {expected['oracle']:.4f} km.",
        "",
        "## Map reading and cost", "",
        "| Reader and subset | Correct | True intersections | Missed intersections | True separations | False intersections |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    names = {"luna_all": "Luna, all profiles", "luna_routed": "Luna, routed profiles", "astra_routed": "Astra, routed profiles"}
    for key, name in names.items():
        counts = summary["classifications"][key]
        rows.append(f"| {name} | {counts['correct']}/{counts['claims']} | {counts['true_crossings']} | {counts['misses']} | "
                    f"{counts['true_separations']} | {counts['false_crossings']} |")
    route_counts = summary["trigger_profile_counts"]
    rows.extend([
        "",
        f"The ambiguity band triggered on {route_counts.get('pixel_ambiguity', 0)} profiles. Luna disagreements triggered "
        f"on {route_counts.get('luna_disagrees_with_geometry', 0)} profiles. These reasons may overlap. "
        f"The batch used {provider['calls']} provider calls at an estimated ${provider['estimated_cost_usd']:.5f}. "
        "The cost estimate uses returned token counts and the registered provider prices.",
        "",
        "Profiles were intentionally selected for mixed geometry and span two simulated meridians. The routed subset is "
        "defined by ambiguity or a Luna classification disagreement, so its map-reader comparison is conditional on that "
        "selection rule. Each final arm uses a single response per routed profile. The eight paired decisions support an "
        "exploratory comparison and leave model-call variability and transfer to recorded flights unresolved.",
        "",
        "[Protocol](protocol.json) · [Input manifest](input_manifest.json) · [Frozen choices](frozen_choices.json) · [Results](results.json)",
        "",
    ])
    return "\n".join(rows)


def score(out, workers):
    sealed = study.freeze(out, dispatch=False, workers=workers)
    lab = profiles.stage_two()
    lab.lab._frozen_model()
    lab.lab._observed_offsets()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(score_profile, out, case_id, sealed["profiles"][case_id]) for case_id in sealed["profile_order"]]
        rows = [job.result() for job in jobs]
    result = {"choice_freeze_sha256": records.digest(out / "frozen_choices.json"),
              "analysis_source_sha256": records.digest(Path(__file__)),
              "profiles": rows, "summary": summary(rows, sealed)}
    records.commit(out / "results.json", result)
    (out / "REPORT.md").write_text(report(result))
    print(f"Scored {len(rows)} paired profiles", flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=study.OUT)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    score(args.out.resolve(), args.workers)
