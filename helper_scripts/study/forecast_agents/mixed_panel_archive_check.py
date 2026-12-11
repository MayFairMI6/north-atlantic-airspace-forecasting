"""SUBSTANTIVE. Recalculate selection losses from stored error cells without a simulator."""

import argparse
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path


ARMS = ("luna_only", "selective_astra")
TOLERANCE_KM = Fraction("1e-12")


def read(path):
    return json.loads(path.read_text(), parse_float=Fraction)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def mean(values):
    values = tuple(values)
    return sum(values) / len(values)


def recalculate(folder):
    freeze_path = folder / "frozen_choices.json"
    freeze = read(freeze_path)
    reported = read(folder / "results.json")
    freeze_sha256 = digest(freeze_path)
    if freeze_sha256 != reported["choice_freeze_sha256"]:
        raise ValueError("Results do not identify the archived choice freeze")
    if [row["case_id"] for row in reported["profiles"]] != freeze["profile_order"]:
        raise ValueError("Results do not contain the eight archived profiles in order")

    results = []
    max_interaction_error = max_loss_error = Fraction(0)
    for record in reported["profiles"]:
        case_id = record["case_id"]
        panel_path = folder / "unblinded_panels" / f"{case_id}.json"
        panel_sha256 = digest(panel_path)
        if panel_sha256 != record["panel_sha256"]:
            raise ValueError(f"Results do not identify the archived panel {case_id}")
        panel = read(panel_path)
        interactions, winds = {}, {}
        for candidate in panel["candidates"]:
            candidate_id = candidate["candidate_id"]
            cell = candidate["flow_cell_horizontal_error_km"]
            interaction = cell["turn_long"] - cell["turn_short"] - cell["straight_long"] + cell["straight_short"]
            discrepancy = abs(interaction - candidate["signed_flow_gap_turn_interaction_km"])
            max_interaction_error = max(max_interaction_error, discrepancy)
            interactions[candidate_id] = interaction
            winds[candidate_id] = candidate["wind"]
        if len(interactions) != len(panel["candidates"]) or len(interactions) != 8:
            raise ValueError(f"Expected eight distinct candidate rows for {case_id}")
        center = mean(interactions.values())

        def loss(pair):
            if len(pair) != 2 or len(set(pair)) != 2:
                raise ValueError(f"Expected two distinct candidates for {case_id}")
            return abs(mean(interactions[candidate_id] for candidate_id in pair) - center)

        losses = {}
        for arm in ARMS:
            pair = freeze["profiles"][case_id]["final"][arm]["pair"]
            losses[arm] = loss(pair)
            discrepancy = abs(losses[arm] - record["arms"][arm]["score"]["loss_km"])
            max_loss_error = max(max_loss_error, discrepancy)
        all_pairs = tuple(combinations(interactions, 2))
        all_pair_losses = [loss(pair) for pair in all_pairs]
        cross_wind_losses = [loss((first, second)) for first, second in all_pairs if winds[first] != winds[second]]
        if len(cross_wind_losses) != 16 or len(all_pair_losses) != 28:
            raise ValueError(f"The pair inventory or wind mix is invalid for {case_id}")
        results.append({"case_id": case_id, "panel_sha256": panel_sha256, "arm_loss_km": losses,
                        "paired_difference_km": losses[ARMS[1]] - losses[ARMS[0]],
                        "baselines_km": {"any_pair": mean(all_pair_losses), "cross_wind": mean(cross_wind_losses),
                                         "oracle": min(all_pair_losses)}})

    if max(max_interaction_error, max_loss_error) > TOLERANCE_KM:
        raise ValueError("Recalculation from archived cells exceeds the rounding tolerance")
    differences = [row["paired_difference_km"] for row in results]
    return {"method": "Exact rational arithmetic on stored decimal error cells, with rounded JSON output.",
            "choice_freeze_sha256": freeze_sha256, "profiles": results,
            "archive_tolerance_km": TOLERANCE_KM, "maximum_interaction_discrepancy_km": max_interaction_error,
            "maximum_selected_loss_discrepancy_km": max_loss_error,
            "mean_loss_km": {arm: mean(row["arm_loss_km"][arm] for row in results) for arm in ARMS},
            "paired_mean_difference_km": mean(differences),
            "profile_loss_direction": {"lower": sum(value < 0 for value in differences),
                                       "higher": sum(value > 0 for value in differences),
                                       "tied": sum(value == 0 for value in differences)},
            "mean_baseline_loss_km": {name: mean(row["baselines_km"][name] for row in results)
                                      for name in results[0]["baselines_km"]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study_folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(recalculate(args.study_folder), indent=2, default=float, allow_nan=False))


if __name__ == "__main__":
    main()
