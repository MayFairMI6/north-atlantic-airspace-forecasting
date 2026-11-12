"""Score paired test point forecasts and a train-only median in seconds.

Supply the preflight target JSONL and a predictions JSONL with case_id, arm
(recent_b4 or feature_change_b4), and predicted_remaining_seconds. Use exactly
one prediction per test departure and arm. Each departure has equal weight.
"""
import argparse
import json
from pathlib import Path
from statistics import mean, median

from shared_visual_memory import read_rows
from taxi_out_preflight import ARMS, SPLITS, nonnegative_seconds, required_text


def score_predictions(targets, predictions):
    train, test = [], {}
    flights, session_splits, data_kinds = set(), {}, set()
    for row in targets:
        case_id = required_text(row, "case_id")
        flight_id = required_text(row, "flight_id")
        split = required_text(row, "split")
        session = required_text(row, "source_group")
        if case_id != flight_id or flight_id in flights:
            raise ValueError("Targets must have exactly one case per departure across all splits")
        if split not in SPLITS or session_splits.setdefault(session, split) != split:
            raise ValueError("Targets require valid, session-disjoint splits")
        synthetic = row.get("synthetic")
        if type(synthetic) is not bool:
            raise ValueError("Targets require an explicit synthetic flag")
        data_kinds.add(synthetic)
        flights.add(flight_id)
        remaining = nonnegative_seconds(row, "remaining_seconds")
        if remaining == 0:
            raise ValueError("Targets require positive remaining time")
        if split == "train":
            train.append(remaining)
        elif split == "test":
            test[case_id] = (required_text(row, "airport"), remaining)
    if not train or not test:
        raise ValueError("Scoring requires distinct train and test departures")
    if len(data_kinds) != 1:
        raise ValueError("Keep synthetic and reviewed departures in separate scoring runs")

    paired = {}
    for row in predictions:
        case_id = required_text(row, "case_id")
        arm = required_text(row, "arm")
        if case_id not in test or arm not in ARMS or (case_id, arm) in paired:
            raise ValueError("Predictions require unique test departure/arm pairs")
        paired[case_id, arm] = nonnegative_seconds(row, "predicted_remaining_seconds")
    if len(paired) != len(test) * len(ARMS):
        raise ValueError("Predictions must cover every test departure in both arms")

    naive = median(train)
    recent_arm, selected_arm = ARMS
    errors, by_airport = [], {}
    for case_id, (airport, truth) in test.items():
        recent = abs(paired[case_id, recent_arm] - truth)
        selected = abs(paired[case_id, selected_arm] - truth)
        departure = (recent, selected, abs(naive - truth), selected - recent)
        errors.append(departure)
        by_airport.setdefault(airport, []).append(departure)

    def aggregate(values):
        recent, selected, naive, delta = map(mean, zip(*values))
        return dict(departures=len(values), mae_seconds={recent_arm: recent, selected_arm: selected,
                                                        "train_median": naive},
                    paired_selected_minus_recent_mae_seconds=delta)

    return dict(synthetic=data_kinds.pop(), train_departures=len(train),
                train_median_seconds=naive, overall=aggregate(errors),
                by_airport={airport: aggregate(values) for airport, values in by_airport.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--targets", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    args = parser.parse_args()
    try:
        scores = score_predictions(read_rows(args.targets), read_rows(args.predictions))
    except (KeyError, OSError, TypeError, ValueError, OverflowError) as exc:
        parser.exit(2, f"Taxi-out scoring failed: {exc}\n")
    print(json.dumps(scores, indent=2))


if __name__ == "__main__":
    main()
