"""SUBSTANTIVE. Replay the fresh Bluebird outcome panels from the pinned simulator and compare them with the archive.

``budget_inputs outcomes`` writes the released panels into the study archive and
refuses to overwrite them. This script reruns the same simulations into a separate
directory, so nothing archived is touched, and reports how far each regenerated
panel lands from the recorded one:

* whether the regenerated panel file is byte-identical to the archived file
  (its SHA-256 matches ``outcome_manifest.json``);
* the largest absolute difference in any of the four horizontal-error cells and in
  the signed gap-by-turn interaction, in metres;
* when all 24 profiles are replayed, the k=3 headline losses of Table 4 recomputed
  from the regenerated outcomes and the sealed choices.

Requirements: the visual environment (forecast_agents/visual_sdk_requirements.txt)
for this script and a separate interpreter with the pinned simulator
(requirements-bluebird.txt, Bluebird commit d25de6c) named by ``BLUEBIRD_PYTHON``.

Run from the study directory:

    python -m forecast_agents.replay_bluebird_panels --cases budget_gander_01 budget_santa_maria_01
    python -m forecast_agents.replay_bluebird_panels --workers 3          # all 24 profiles

``--expected-only`` needs neither environment: it writes the archived outcomes that a
replay must reproduce (``expected_outcomes.json``) from the released panels.
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import fmean

OUT = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot/atlantic_weighting_v1"
EXPECTED = OUT.parent / "atlantic_bluebird_replay_v1"
CELLS = ("straight_short", "straight_long", "turn_short", "turn_long")
TOLERANCE_M = 1e-6
PUBLISHED_K3 = {"selective_equal": 88.50, "selective_direction": 10.63, "frozen_rule": 10.52}


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _digest_bytes(data):
    return sha256(data).hexdigest()


def interaction_m(cells):
    return 1000 * ((cells["turn_long"] - cells["turn_short"]) - (cells["straight_long"] - cells["straight_short"]))


def panel_outcomes(panel):
    return {row["candidate_id"]: {"cells_km": {key: row["flow_cell_horizontal_error_km"][key] for key in CELLS},
                                  "interaction_m": interaction_m(row["flow_cell_horizontal_error_km"])}
            for row in panel["candidates"]}


def k3_headline(outcomes_by_case, out=OUT):
    """Recompute the k=3 Table 4 rows from outcomes (m) and the sealed first-round choices."""
    from .check_weighting import subset_errors

    choices = _read(out / "frozen_choices.json")["decisions"]
    table = defaultdict(list)
    for case_id, outcomes in outcomes_by_case.items():
        menu = _read(out / "inputs" / case_id / "menu.json")["candidates"]
        direction = {row["candidate_id"]: row["initial_bearing_deg"] for row in menu}
        effect = {key: value["interaction_m"] for key, value in outcomes.items()}
        groups = list(combinations(sorted(effect), 3))
        east = sum(value == 90 for value in direction.values())
        imbalance = [abs(8 * sum(direction[i] == 90 for i in ids) - 3 * east) for ids in groups]
        weighted = [subset_errors(ids, direction, effect)[1] for ids in groups]
        table["frozen_rule"].append(fmean(loss for loss, gap in zip(weighted, imbalance) if gap == min(imbalance)))
        for row in choices:
            if (row["case_id"], row["budget"], row["round"], row["arm"]) == (case_id, 3, 1, "selective"):
                equal, direction_loss = subset_errors(row["selection"], direction, effect)
                table["selective_equal"].append(equal)
                table["selective_direction"].append(direction_loss)
    return {name: fmean(values) for name, values in table.items()}


def expected_outcomes(out=OUT):
    manifest = _read(out / "outcome_manifest.json")
    choices_path = out / "frozen_choices.json"
    if _digest_bytes(choices_path.read_bytes()) != manifest["choice_freeze_sha256"]:
        raise ValueError("The sealed choices do not match the outcome manifest")
    cases = {}
    for case_id in manifest["profile_order"]:
        relative = f"unblinded_panels/{case_id}.json"
        path = out / relative
        if _digest_bytes(path.read_bytes()) != manifest["panel_sha256"][relative]:
            raise ValueError(f"Archived panel differs from its manifest: {relative}")
        cases[case_id] = {"panel_sha256": manifest["panel_sha256"][relative],
                          "candidates": panel_outcomes(_read(path))}
    headline = k3_headline({case_id: row["candidates"] for case_id, row in cases.items()}, out)
    for name, value in PUBLISHED_K3.items():
        if round(headline[name], 2) != value:
            raise ValueError(f"Archived outcomes give {headline[name]:.4f} m for {name}, not the published {value}")
    return {"description": "Archived outcomes a Bluebird replay must reproduce. Cells in km, interactions in m.",
            "choice_freeze_sha256": manifest["choice_freeze_sha256"],
            "outcome_manifest_sha256": _digest_bytes((out / "outcome_manifest.json").read_bytes()),
            "simulator": "Bluebird bluebird-dt at d25de6ced993f0e3e1b0a9e07d3b57d9fdd38959",
            "profile_order": manifest["profile_order"], "k3_first_round_mean_loss_m": headline, "cases": cases}


def replay(case_ids, workers, destination, out=OUT):
    from . import budget_inputs
    from . import budget_profiles as profiles
    from . import map_reading as records

    expected = expected_outcomes(out)
    budget_inputs.verify_inputs(out)
    unknown = set(case_ids) - set(expected["profile_order"])
    if unknown:
        raise ValueError(f"Unknown profile IDs: {sorted(unknown)}")
    profiles.frozen.lab._frozen_model()
    profiles.frozen.lab._observed_offsets()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        panels = dict(zip(case_ids, pool.map(lambda case_id: profiles.stage_two(case_id).hidden_panel(case_id),
                                             case_ids), strict=True))
    destination.mkdir(parents=True, exist_ok=True)
    rows, fresh = {}, {}
    for case_id, panel in panels.items():
        path = destination / "panels" / f"{case_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.unlink()
        records.write(path, panel)
        archived = expected["cases"][case_id]
        outcomes = panel_outcomes(panel)
        fresh[case_id] = outcomes
        if outcomes.keys() != archived["candidates"].keys():
            raise ValueError(f"{case_id}: regenerated panel has different candidates")
        cell_diff = max(1000 * abs(outcomes[c]["cells_km"][k] - archived["candidates"][c]["cells_km"][k])
                        for c in outcomes for k in CELLS)
        interaction_diff = max(abs(outcomes[c]["interaction_m"] - archived["candidates"][c]["interaction_m"])
                               for c in outcomes)
        rows[case_id] = {"byte_identical": _digest_bytes(path.read_bytes()) == archived["panel_sha256"],
                         "max_cell_difference_m": cell_diff, "max_interaction_difference_m": interaction_diff,
                         "within_tolerance": max(cell_diff, interaction_diff) <= TOLERANCE_M}
    result = {"replayed_profiles": len(rows), "tolerance_m": TOLERANCE_M, "profiles": rows,
              "byte_identical": sum(row["byte_identical"] for row in rows.values()),
              "within_tolerance": sum(row["within_tolerance"] for row in rows.values())}
    if len(rows) == len(expected["profile_order"]):
        headline = k3_headline(fresh, out)
        result["k3_first_round_mean_loss_m"] = headline
        result["k3_difference_vs_archive_m"] = {key: headline[key] - expected["k3_first_round_mean_loss_m"][key]
                                                for key in headline}
    (destination / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", nargs="+", help="Profile IDs to replay (default: all 24)")
    parser.add_argument("--workers", type=int, default=3, choices=range(1, 9))
    parser.add_argument("--output", type=Path, default=Path("local-results/bluebird-replay"))
    parser.add_argument("--expected-only", action="store_true",
                        help="Write the archived outcomes a replay must match, without running the simulator")
    args = parser.parse_args()
    if args.expected_only:
        EXPECTED.mkdir(parents=True, exist_ok=True)
        content = expected_outcomes()
        (EXPECTED / "expected_outcomes.json").write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"profiles": len(content["cases"]),
                          "k3_first_round_mean_loss_m": content["k3_first_round_mean_loss_m"]}, indent=2))
        return 0
    case_ids = args.cases or _read(OUT / "outcome_manifest.json")["profile_order"]
    result = replay(case_ids, args.workers, args.output.resolve())
    print(json.dumps({key: value for key, value in result.items() if key != "profiles"}, indent=2))
    counts = Counter(row["within_tolerance"] for row in result["profiles"].values())
    print(f"{counts[True]} of {result['replayed_profiles']} profiles match the archive within {TOLERANCE_M} m.")
    return 0 if counts[False] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
