"""SUBSTANTIVE. Score the frozen clearance benchmark and the paired condition comparisons."""

from itertools import product
from math import sqrt
from statistics import fmean

import numpy as np

from . import clearance_challenge as challenge
from . import map_reading as records
from .clearance_challenge_run import freeze, load_protocol


ARM_NAMES = {
    "luna_map": "Luna low · map only",
    "luna_clearance": "Luna low · map + clearance",
    "astra_map": "Astra medium · map only",
    "astra_clearance": "Astra medium · map + clearance",
    "always_separate": "Always separate",
    "geometry_rule": "Exact geometry rule",
}


def _wilson(correct, count):
    """Descriptive two-sided 95% Wilson interval for the observed rate."""
    z = 1.959963984540054
    proportion = correct / count
    denominator = 1 + z ** 2 / count
    center = (proportion + z ** 2 / (2 * count)) / denominator
    margin = z * sqrt((proportion * (1 - proportion) + z ** 2 / (4 * count)) / count) / denominator
    return {"correct": correct, "count": count, "rate": proportion,
            "wilson_95": [max(0., center - margin), min(1., center + margin)]}


def classify_metrics(frame_ids, key, judgments):
    truth = {frame_id: key[frame_id]["truth"] == "intersects" for frame_id in frame_ids}
    positives = sum(truth.values())
    negatives = len(truth) - positives
    false_positives = [frame for frame, actual in truth.items() if judgments[frame] and not actual]
    misses = [frame for frame, actual in truth.items() if not judgments[frame] and actual]
    tp, tn = positives - len(misses), negatives - len(false_positives)
    return {
        "true_positives": tp, "true_negatives": tn, "false_positives": false_positives, "misses": misses,
        "sensitivity": _wilson(tp, positives), "specificity": _wilson(tn, negatives),
        "accuracy": _wilson(tp + tn, len(truth)), "balanced_accuracy": (tp / positives + tn / negatives) / 2,
    }


def _paired(metric_by_group, groups_by_site):
    # Exact enumerated nonparametric bootstrap. Each bootstrap draw resamples
    # the two paired groups within each site (2^4 = 16 ordered possibilities).
    distributions = [list(product(groups, repeat=len(groups))) for groups in groups_by_site.values()]
    means = [fmean(metric_by_group[g] for block in draw for g in block) for draw in product(*distributions)]
    lower, upper = np.quantile(means, [0.025, 0.975]).tolist()
    return {"mean": fmean(metric_by_group.values()), "bootstrap_percentile_95": [lower, upper],
            "per_group": metric_by_group, "bootstrap_ordered_draws": len(means)}


def summarize(protocol, keys, frozen):
    judgments, resources = {}, {}
    for arm in challenge.ARMS:
        attempts = [group[arm] for group in frozen.values()]
        judgments[arm] = {frame: value for attempt in attempts for frame, value in attempt["labels"].items()}
        usage = {kind: [row["usage"][kind] for row in attempts]
                 for kind in ("input_tokens", "output_tokens", "reasoning_tokens", "cached_input_tokens")}
        costs = [attempt["estimated_cost_usd"] for attempt in attempts]
        times = [attempt["elapsed_s"] for attempt in attempts]
        resources[arm] = {"calls": len(attempts), "actual_models": sorted({attempt["model"] for attempt in attempts}),
                          "estimated_cost_usd": sum(costs) if None not in costs else None,
                          "per_request_estimated_cost_usd": costs, "per_request_elapsed_s": times,
                          "mean_elapsed_s": fmean(times) if None not in times else None,
                          "tokens": {kind: sum(values) if None not in values else None for kind, values in usage.items()}}
    exact = {frame: key["clearance_km"] <= 0 for frame, key in keys.items()}
    judgments.update(always_separate=dict.fromkeys(keys, False), geometry_rule=exact)
    subsets = {"all": list(keys)}
    group_by_site = {}
    for group, frame_ids in protocol["groups"].items():
        sites = {keys[frame]["boundary_id"] for frame in frame_ids}
        site, = sites
        group_by_site.setdefault(site, []).append(group)
    for field in ("boundary_id", "center_side", "band"):
        for value in dict.fromkeys(row[field] for row in keys.values()):
            subsets[value] = [frame for frame, row in keys.items() if row[field] == value]
    metrics = {arm: {name: classify_metrics(subset, keys, result) for name, subset in subsets.items()}
               for arm, result in judgments.items()}
    grouped = {arm: {group: classify_metrics(frame_ids, keys, judgments[arm])
                     for group, frame_ids in protocol["groups"].items()} for arm in challenge.ARMS}
    effects = {
        "luna_clearance_minus_map": {"luna_clearance": 1, "luna_map": -1},
        "astra_clearance_minus_map": {"astra_clearance": 1, "astra_map": -1},
        "astra_minus_luna_map": {"astra_map": 1, "luna_map": -1},
        "astra_minus_luna_clearance": {"astra_clearance": 1, "luna_clearance": -1},
        "astra_minus_luna_clearance_gain": {"astra_clearance": 1, "astra_map": -1,
                                          "luna_clearance": -1, "luna_map": 1},
    }
    paired = {}
    for name, contrast in effects.items():
        paired[name] = {}
        for field in ("balanced_accuracy", "sensitivity", "specificity"):
            values = {group: sum(weight * (grouped[arm][group][field] if field == "balanced_accuracy"
                                           else grouped[arm][group][field]["rate"]) for arm, weight in contrast.items())
                      for group in protocol["groups"]}
            paired[name][field] = _paired(values, group_by_site)
    return {"judgments": judgments, "metrics": metrics, "group_metrics": grouped, "paired": paired,
            "fair_coin_expected_balanced_accuracy": 0.5,
            "resource_use": resources, "protocol_request_count": protocol["request_count_ceiling"]}


def _percent(rate):
    return f"{rate:.1%}"


def _fraction(metric):
    lo, hi = metric["wilson_95"]
    return f"{metric['correct']}/{metric['count']} ({_percent(metric['rate'])}, {_percent(lo)}–{_percent(hi)})"


def _point_change(value):
    return f"{100 * value:+.1f}"


def _dollars(value):
    return f"${value:.4f}" if value is not None else "unavailable"


def _seconds(value):
    return f"{value:.1f} s" if value is not None else "unavailable"


def report(protocol, keys, result):
    metrics, resources, effects = (result[name] for name in ("metrics", "resource_use", "paired"))
    total_cost = sum(row["estimated_cost_usd"] for row in resources.values() if row["estimated_cost_usd"] is not None)
    all_priced = all(row["estimated_cost_usd"] is not None for row in resources.values())
    completed_calls = sum(row["calls"] for row in resources.values())
    scale = protocol["scale"]
    ambiguous_km = scale["ambiguous_at_most_px"] / scale["pixels_per_km"]
    near_km = scale["near_at_most_px"] / scale["pixels_per_km"]
    lines = ["# Forecast-region clearance challenge", "", (
        f"The four conditions classified all {protocol['bank_size']} regions in {completed_calls} single-request SDK turns. "
        f"Luna low scored {metrics['luna_map']['all']['accuracy']['correct']}/24 with maps alone and "
        f"{metrics['luna_clearance']['all']['accuracy']['correct']}/24 with signed clearance. "
        f"Astra medium scored {metrics['astra_map']['all']['accuracy']['correct']}/24 with maps alone and "
        f"{metrics['astra_clearance']['all']['accuracy']['correct']}/24 with signed clearance. "
        "The map-only scores were at the ceiling of the selected bank."
    ), "", "## Bank and evidence", "", (
        "The bank used 24 distinct archived Bluebird 0.4.0 simulation runs at Gander–Shanwick and New York Oceanic East–Santa Maria. "
        "Each one had one heading-aligned FlowATC ellipse generated from three simulated reports 60 seconds apart through issue "
        "and projected for the following 600 seconds with source seed 17 and its source-calibrated radius. "
        "The fixed clock grid spanned 840 to 1880 seconds in 20-second increments. The bank deliberately selected one case per "
        "site, forecast-center side, target class and clearance band. Its 12 intersections and 12 gaps do not estimate prevalence. "
        "All selected ellipses came from the simulator and frozen model with no translations or synthetic visual cases."
    ), "", (
        "The target is geometric intersection of the closed region with the visible meridian. The score is based on absolute "
        "center-to-meridian distance less the projected east semiaxis. A negative value indicates overlap, zero indicates "
        "tangency, and a positive value indicates a gap. The calculator arm received that same signed scalar in kilometres "
        "for every frame, so applying its documented sign rule suffices to recover the label. The map-only arm received the same "
        "PNG bytes in the same order. The strict schema required a binary decision keyed to each region’s issue frame. "
        "Only that frame was visible, and scoring used the independently checked geometric labels."
    ), "", (
        f"The unchanged 1716×1161 renderer projects {scale['pixels_per_km']:.3f} pixels per kilometre horizontally. "
        f"Ambiguous means at most {scale['ambiguous_at_most_px']:.2f} native pixels ({ambiguous_km:.3f} km) of absolute clearance. "
        "That threshold combines half the two plotted stroke widths with one raster pixel. "
        f"Near means strictly above that threshold and at most {scale['near_at_most_px']} pixels ({near_km:.3f} km). "
        "Far means above the near limit. Native pixels describe the submitted raster before any provider scaling. "
        "These bands do not account for dashed-stroke phase, mark overlap or model-dependent visual preprocessing."
    ), "", "## Classification results", "", (
        "Sensitivity, specificity and accuracy show counts and descriptive 95% Wilson intervals. "
        "Balanced accuracy averages sensitivity and specificity. These coincide with ordinary accuracy on this balanced bank. "
        "A fair coin has 50% expected balanced accuracy. The always-separate and exact geometry rules are shown below."
    ), "",
        "| Configuration | Sensitivity | Specificity | Overall accuracy | Balanced accuracy | False positives | Misses |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ARM_NAMES:
        row = metrics[arm]["all"]
        lines.append(f"| {ARM_NAMES[arm]} | {_fraction(row['sensitivity'])} | {_fraction(row['specificity'])} | "
                     f"{_fraction(row['accuracy'])} | {_percent(row['balanced_accuracy'])} | "
                     f"{len(row['false_positives'])} | {len(row['misses'])} |")

    subsets = [*challenge.BANDS, *challenge.SIDES, *challenge.frames.BOUNDARIES]
    names = {"gander_shanwick": "Gander–Shanwick", "new_york_santa_maria": "New York Oceanic East–Santa Maria"}
    lines.extend(("", "Each cell below gives correctly classified intersections / true intersections and correctly classified gaps / true gaps.", "",
                  "| Subset | Luna low map | Luna low + clearance | Astra medium map | Astra medium + clearance |",
                  "|---|---:|---:|---:|---:|"))
    for subset in subsets:
        cells = []
        for arm in challenge.ARMS:
            row = metrics[arm][subset]
            cells.append(f"{row['sensitivity']['correct']}/{row['sensitivity']['count']} · "
                         f"{row['specificity']['correct']}/{row['specificity']['count']}")
        lines.append(f"| {names.get(subset, subset.capitalize())} | {' | '.join(cells)} |")

    effect_names = {"luna_clearance_minus_map": "Luna low, clearance gain",
                    "astra_clearance_minus_map": "Astra medium, clearance gain",
                    "astra_minus_luna_map": "Astra medium − Luna low, map only",
                    "astra_minus_luna_clearance": "Astra medium − Luna low, with clearance",
                    "astra_minus_luna_clearance_gain": "Astra medium − Luna low, difference in clearance gains"}
    lines.extend(("", "## Paired comparisons", "", (
        "Differences are percentage points. The intervals enumerate all 16 paired group resamples from the two groups per site. "
        "The groups are the API request units. With four groups and no repeated model draws, both these intervals and the "
        "per-label Wilson intervals describe uncertainty on this small selected bank. The all-zero bootstrap intervals "
        "follow from the zero observed differences in every group and have limited inferential value. "
        "Model family and reasoning effort differed together."
    ), "", "| Paired contrast | Balanced accuracy change | Sensitivity change | Specificity change |", "|---|---:|---:|---:|"))
    for name, label in effect_names.items():
        cells = []
        for field in ("balanced_accuracy", "sensitivity", "specificity"):
            row = effects[name][field]
            low, high = row["bootstrap_percentile_95"]
            cells.append(f"{_point_change(row['mean'])} [{_point_change(low)}, {_point_change(high)}]")
        lines.append(f"| {label} | {' | '.join(cells)} |")

    lines.extend(("", "## Case checks and errors", ""))
    for category, field in (("False crossings", "false_positives"), ("Missed intersections", "misses")):
        if not any(metrics[arm]["all"][field] for arm in challenge.ARMS):
            continue
        for arm in challenge.ARMS:
            label = ARM_NAMES[arm]
            cases = metrics[arm]["all"][field]
            details = ", ".join(f"[{frame}](frames/{frame}.png) ({keys[frame]['clearance_km']:+.3f} km, {keys[frame]['band']})"
                                for frame in cases)
            lines.append(f"- {label} — {category.lower()} {details or 'none'}.")
    for truth in challenge.CLASSES:
        frame, key = min(((frame, row) for frame, row in keys.items() if row["truth"] == truth),
                         key=lambda pair: abs(pair[1]["clearance_km"]))
        descriptor = "overlap" if truth == "intersects" else "gap"
        labels = result["judgments"]
        map_answers = ", ".join(f"{family.capitalize()} {'intersection' if labels[f'{family}_map'][frame] else 'separation'}"
                                for family in challenge.MODELS)
        site = names[key["boundary_id"]]
        lines.append(f"- The closest {descriptor} had signed clearance {key['clearance_km']:+.3f} km at {site}. "
                     f"From the map alone, the decisions were {map_answers}. [{frame}](frames/{frame}.png)")
    lines.extend(("", "The complete case-by-case judgments and source identities are in the JSON files. Exact tangency, "
                  "centering on the meridian, reflection, coordinate translation, latitude scaling and future-state poisoning "
                  "are checked in the test suite. Tangency and centered examples are synthetic software checks.", "",
                  "## API use and offline replay", "", (
                      f"The {completed_calls} verified SDK calls had "
                      f"{'an estimated total cost' if all_priced else 'a known estimated subtotal'} of {_dollars(total_cost)}. "
                      "Elapsed times are per-request SDK times including the OpenAI turn. Requested model names were "
                      "`gpt-6-luna` at low effort and `gpt-6.2-astra` at medium effort. The table gives the "
                      "provider-reported model identifiers."
                  ), "",
                  "| Configuration | Provider model | Calls | Estimated cost | Mean elapsed time | Input tokens | Output tokens |",
                  "|---|---|---:|---:|---:|---:|---:|"))
    for arm, row in resources.items():
        lines.append(f"| {ARM_NAMES[arm]} | {', '.join(row['actual_models'])} | {row['calls']} | "
                     f"{_dollars(row['estimated_cost_usd'])} | {_seconds(row['mean_elapsed_s'])} | "
                     f"{row['tokens']['input_tokens']} | {row['tokens']['output_tokens']} |")
    lines.extend(("", "The protocol records ordered image hashes, request schemas, prompts and scale thresholds. Each saved "
                  "receipt contains the request binding, provider IDs, usage and output. The replay validates all 16 receipts and "
                  "reconstructs the same sealed judgments without opening a connection. Replay from the repository root with "
                  "`.venv-visual-agents/bin/python -m forecast_agents.clearance_challenge_run replay`. Substitute `score` to "
                  "recompute the metrics and report offline.", "",
                  "[Protocol](protocol.json) · [Cases](cases.json) · [Geometry keys](keys.json) · "
                  "[Sealed responses](frozen_responses.json) · [Full results](results.json)", ""))
    return "\n".join(lines)


def score(out):
    protocol, keys = load_protocol(out)
    # Revalidate the receipts from disk before reading their labels into a score.
    if not (out / "frozen_responses.json").exists():
        raise ValueError("Seal all completed runs before scoring")
    frozen = freeze(out)
    result = summarize(protocol, keys, frozen)
    records.commit(out / "results.json", result)
    text = report(protocol, keys, result)
    path = out / "REPORT.md"
    if path.exists() and path.read_text() != text:
        raise ValueError("The frozen report differs from the offline replay")
    path.write_text(text)
    return result
