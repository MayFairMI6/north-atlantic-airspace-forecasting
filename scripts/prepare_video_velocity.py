"""Prepare paired visual CFM sweeps with one common four-position track."""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np

from shared_visual_memory import digest, read_rows, write_rows
from variable_velocity_baseline import predict

RIDGE_GRID = (0.0, 0.001, 0.01, 0.1, 1.0, 10.0, 100.0)


def errors(prediction, truth):
    distances = np.linalg.norm(prediction - truth, axis=-1)
    return {"mean_ADE_px": float(distances.mean()), "mean_FDE_px": float(distances[:, -1].mean()),
            "n": len(truth)}


def forecast(cases, ridge):
    return np.stack([predict(c["positions"], c["observed_offsets"], c["future_offsets"], ridge, time_scale=3)
                     for c in cases])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("Use a fresh output directory")
    args.out.mkdir(parents=True, exist_ok=True)
    shared = args.root / "outputs/shared_memory_budget"
    visual = args.root / "outputs/visual_forecast_pilot"
    original = json.loads((shared / "protocol.json").read_text())
    status = json.loads((shared / "manifest_status.json").read_text())
    assert digest(shared / "inference_manifest.jsonl") == status["manifest_sha256"]
    assert digest(shared / "forecast_targets.jsonl") == status["targets_sha256"]
    assert digest(visual / "labels.json") == status["labels_sha256"]
    sources = {c["name"]: c for c in json.loads((visual / "sources.json").read_text())}
    labels = {c["name"]: np.array(c["points"]) for c in json.loads((visual / "labels.json").read_text())}
    prior = {c["case_id"]: c for c in read_rows(shared / "forecast_targets.jsonl")}
    cases = []
    for row in read_rows(shared / "inference_manifest.jsonl"):
        if row["arm"] != "current_only":
            continue
        clip, case_id = row["clip"], row["case_id"]
        cutoff = row["current"][-1]["index"]
        times = np.array([f["seconds"] for f in sources[clip]["frames"]])
        observed = labels[clip][cutoff - 3:cutoff + 1]
        truth = labels[clip][cutoff + 1:cutoff + 4]
        offsets = times[cutoff - 3:cutoff + 1] - times[cutoff]
        future_offsets = times[cutoff + 1:cutoff + 4] - times[cutoff]
        assert len(observed) == 4 and np.all(offsets <= 0)
        assert times[cutoff] == row["query_time"]
        np.testing.assert_allclose(observed[-2:], prior[case_id]["observed_positions"])
        np.testing.assert_allclose(truth, prior[case_id]["truth"])
        numeric = np.r_[observed[-1] / [640, 360], ((observed - observed[-1]) / 32).ravel(), offsets / 3]
        cases.append(dict(case_id=case_id, clip=clip, split=row["split"], positions=observed.tolist(),
                          observed_offsets=offsets.tolist(), future_offsets=future_offsets.tolist(),
                          truth=truth.tolist(), numeric=numeric.tolist()))
    protocol = dict(status="Frozen before new training on previously inspected development sources",
                    original_protocol_sha256=digest(shared / "protocol.json"),
                    common_positions="Four latest annotated image-plane points at actual observed times",
                    common_numeric_features="14 values: final point, four relative points, four relative times",
                    references=["smoothed_constant_velocity", "regularized_constant_acceleration"],
                    fit="Anchored at latest position, using all four observations. Times normalized by 3 seconds.",
                    ridge_grid=list(RIDGE_GRID), selection="Minimum Toronto validation mean ADE. Ties prefer stronger shrinkage.",
                    visual_conditions="The original seven frame inputs plus track-only. Identical in both reference sweeps.",
                    training=original["training"],
                    limits="Same inspected Heathrow clip and weak point labels. Acceleration is in image coordinates.",
                    source_code={name: digest(args.root / "scripts" / name) for name in
                                 ["prepare_video_velocity.py", "variable_velocity_baseline.py", "shared_budget_forecast.py"]},
                    paid_calls=0)
    (args.out / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n")
    validation = [c for c in cases if c["split"] == "validation"]
    truth = np.array([c["truth"] for c in validation])
    losses = {ridge: errors(forecast(validation, ridge), truth)["mean_ADE_px"] for ridge in RIDGE_GRID}
    chosen = min(losses, key=lambda ridge: (losses[ridge], -ridge))
    test = [c for c in cases if c["split"] == "test"]
    truth = np.array([c["truth"] for c in test])
    baselines = {"selected_ridge": chosen, "validation_ADE_by_ridge": losses,
                 "old_two_position_cv": errors(np.array([prior[c["case_id"]]["cv"] for c in test]), truth),
                 "four_position_linear": errors(forecast(test, None), truth),
                 "four_position_acceleration": errors(forecast(test, chosen), truth)}
    (args.out / "baselines.json").write_text(json.dumps(baselines, indent=2) + "\n")
    for kind, ridge in [("smoothed_constant_velocity", None), ("regularized_constant_acceleration", chosen)]:
        folder = args.out / kind
        folder.mkdir()
        targets = []
        for case, reference in zip(cases, forecast(cases, ridge)):
            targets.append(dict(case, reference=reference.tolist(), residual=((case["truth"] - reference) / 32).tolist()))
        write_rows(folder / "forecast_targets.jsonl", targets)
        shutil.copyfile(shared / "inference_manifest.jsonl", folder / "inference_manifest.jsonl")
        updated = dict(status, targets_sha256=digest(folder / "forecast_targets.jsonl"))
        (folder / "manifest_status.json").write_text(json.dumps(updated, indent=2) + "\n")
        run_protocol = dict(protocol, reference_kind=kind, selected_ridge=ridge)
        (folder / "protocol.json").write_text(json.dumps(run_protocol, indent=2) + "\n")
    print(json.dumps(baselines, indent=2))


if __name__ == "__main__":
    main()
