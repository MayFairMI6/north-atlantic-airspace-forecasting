"""Recompute saved development metrics and write the shared-budget handoff report."""
import argparse
import json
from pathlib import Path

import numpy as np

from shared_visual_memory import build_manifest, digest, read_rows


def verify_inputs(data, run, root, results, references):
    """Replay the frozen manifest and targets from the local source inputs."""
    protocol = json.loads((data / "protocol.json").read_text())
    status = json.loads((data / "manifest_status.json").read_text())
    visual = root / "outputs/visual_forecast_pilot"
    features_path = visual / "run_584634/frozen_features.npz"
    labels_path = visual / "labels.json"
    assert results["manifest_sha256"] == status["manifest_sha256"]
    for path, key in [
        (data / "inference_manifest.jsonl", "manifest_sha256"),
        (data / "forecast_targets.jsonl", "targets_sha256"),
        (features_path, "features_sha256"),
        (labels_path, "labels_sha256"),
    ]:
        assert digest(path) == status[key], f"Unexpected checksum: {path}"
    for path in [run / "code_snapshot/shared_budget_forecast.py",
                 Path(__file__).with_name("shared_visual_memory.py")]:
        assert digest(path) == protocol["script_sha256"][path.name], f"Unexpected checksum: {path}"
    assert results["steps"] == protocol["training"]["steps"]
    assert results["seed"] in protocol["training"]["seeds"]

    clips = json.loads((visual / "sources.json").read_text())
    labels = {clip["name"]: clip for clip in json.loads(labels_path.read_text())}
    for clip in clips:
        for entry, file_key, hash_key in [(clip, "source_file", "source_sha256")] + [
            (frame, "file", "sha256") for frame in clip["frames"]
        ]:
            path = root / entry[file_key]
            assert digest(path) == entry[hash_key], f"Unexpected checksum: {path}"
    with np.load(features_path, allow_pickle=False) as cache:
        rows, targets, _ = build_manifest(clips, labels, cache)
    assert rows == read_rows(data / "inference_manifest.jsonl")
    assert len(targets) == len(references) == status["forecast_cases"]
    for target in targets:
        stored = references[target["case_id"]]
        assert (target["clip"], target["split"]) == (stored["clip"], stored["split"])
        for key in ("observed_positions", "numeric", "truth", "cv", "residual"):
            np.testing.assert_allclose(target[key], stored[key], rtol=0, atol=1e-12)
    test_cases = {case_id for case_id, row in references.items() if row["split"] == "test"}
    assert len(test_cases) == status["cases_by_split"]["test"]
    assert set(results["arms"]) == {"track_only", *status["conditions"]}
    for arm in results["arms"].values():
        assert arm["counts"] == status["cases_by_split"]
        best = min(arm["history"], key=lambda row: row["validation_loss"])
        assert arm["best_step"] == best["step"] and arm["validation_loss"] == best["validation_loss"]

    b4 = {arm: {row["case_id"]: row for row in rows if row["arm"] == arm}
          for arm in ("recent_b4", "feature_change_b4", "spaced_b4")}
    for case_id, recent in b4["recent_b4"].items():
        for policy in ("feature_change_b4", "spaced_b4"):
            other = b4[policy][case_id]
            assert recent["current"] == other["current"] and recent["query_time"] == other["query_time"]
            assert len(recent["history"]) == len(other["history"]) == 4
    return dict(source_videos=len(clips), source_frames=sum(len(c["frames"]) for c in clips),
                manifest_rows=len(rows), forecast_cases=len(targets), split_counts=status["cases_by_split"],
                b4_matched_cases=len(b4["recent_b4"]),
                b4_recent_vs_feature_different_test_histories=sum(
                    b4["recent_b4"][k]["history"] != b4["feature_change_b4"][k]["history"]
                    for k in test_cases)), b4


def case_metrics(mean, errors):
    return dict(mean_forecast_px=mean.tolist(), per_step_error_px=errors.tolist(),
                mean_ADE_px=float(errors.mean()), mean_FDE_px=float(errors[-1]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--verify-only", action="store_true", help="Replay inputs and print audit JSON without writing files")
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                   help="Project root containing the local visual pilot inputs")
    p.add_argument("--case", help="Test case to trace in verify-only mode")
    args = p.parse_args()
    if args.case and not args.verify_only:
        p.error("--case requires --verify-only")
    results = json.loads((args.run / "results.json").read_text())
    protocol_hash = digest(args.data / "protocol.json")
    assert results["completed"] and results["protocol_sha256"] == protocol_hash
    references = {r["case_id"]: r for r in read_rows(args.data / "forecast_targets.jsonl")}
    test_ids = [key for key, row in references.items() if row["split"] == "test"]
    if args.case and args.case not in test_ids:
        p.error("--case must be a saved test case")
    if args.verify_only:
        input_checks, b4 = verify_inputs(args.data, args.run, args.root, results, references)
    case_index = test_ids.index(args.case) if args.case else None
    case_arms, ade_by_arm = {}, {}
    checks, table = [], []
    for name, record in results["arms"].items():
        with np.load(args.run / (name + "_predictions.npz"), allow_pickle=False) as z:
            predicted, truth, cv, cases = z["samples"], z["truth"], z["cv"], z["case_ids"]
        np.testing.assert_allclose(truth, [references[str(k)]["truth"] for k in cases])
        np.testing.assert_allclose(cv, [references[str(k)]["cv"] for k in cases])
        assert cases.tolist() == test_ids
        assert predicted.shape == (len(cases), 20, 3, 2)
        mean = predicted.mean(axis=1)
        errors = np.sqrt(((mean - truth) ** 2).sum(axis=-1))
        sample_errors = np.sqrt(((predicted - truth[:, None]) ** 2).sum(axis=-1))
        pair_sum = sum(np.sqrt(((predicted[:, i] - predicted[:, j]) ** 2).sum(-1)).mean()
                       for i in range(20) for j in range(20)) / 400
        recomputed = dict(mean_ADE_px=float(errors.mean()), mean_FDE_px=float(errors[:, -1].mean()),
                          minADE20_px=float(sample_errors.mean(-1).min(-1).mean()),
                          marginal_energy_px=float(sample_errors.mean() - .5 * pair_sum))
        for metric, value in recomputed.items():
            np.testing.assert_allclose(value, record["metrics"][metric], rtol=1e-6, atol=1e-6)
        assert len(cases) == record["metrics"]["n"] == 14
        ade_by_arm[name] = errors.mean(axis=1)
        if case_index is not None:
            case_arms[name] = case_metrics(mean[case_index], errors[case_index])
        checks.append(dict(arm=name, metrics_recomputed=recomputed, targets_and_cv_match=True))
        table.append(f"| {name} | {record['budget']} | {errors.mean():.2f} | {errors[:, -1].mean():.2f} |")
    assert len({v["parameters"] for v in results["arms"].values()}) == 1
    cv_errors = np.sqrt(((cv - truth) ** 2).sum(-1))
    np.testing.assert_allclose(cv_errors.mean(), results["cv"]["mean_ADE_px"])
    np.testing.assert_allclose(cv_errors[:, -1].mean(), results["cv"]["mean_FDE_px"])
    audit = dict(all_passed=True, arms=len(checks), checks=checks, cv_verified=True,
                 parameter_count=next(iter(results["arms"].values()))["parameters"],
                 review="Automated same-agent metric audit; not independent annotation validation")
    if args.verify_only:
        differences = ade_by_arm["recent_b4"] - ade_by_arm["feature_change_b4"]
        leave_one_out = (differences.sum() - differences) / (len(differences) - 1)
        audit.update(job_id=results["job_id"], inputs=input_checks,
                     cv_metrics=dict(mean_ADE_px=float(cv_errors.mean()), mean_FDE_px=float(cv_errors[:, -1].mean())),
                     recent_minus_feature_b4_ADE=dict(mean_px=float(differences.mean()),
                                                      recent_lower_windows=int((differences < 0).sum()),
                                                      leave_one_out_min_px=float(leave_one_out.min()),
                                                      leave_one_out_max_px=float(leave_one_out.max())))
        if case_index is not None:
            case_arms["constant_velocity"] = case_metrics(cv[case_index], cv_errors[case_index])
            audit["case"] = dict(target=references[args.case], b4_inputs={k: v[args.case] for k, v in b4.items()},
                                 forecasts=case_arms)
        print(json.dumps(audit, indent=2))
        return
    (args.data / "metric_verification.json").write_text(json.dumps(audit, indent=2) + "\n")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.2, 4.1))
    for policy, label in [("recent", "Recent"), ("spaced", "Spaced"), ("feature_change", "Feature change")]:
        values = [results["arms"]["current_only"]["metrics"]["mean_ADE_px"]] + [
            results["arms"][f"{policy}_b{b}"]["metrics"]["mean_ADE_px"] for b in [2, 4]]
        ax.plot([0, 2, 4], values, marker="o", label=label)
    ax.axhline(results["cv"]["mean_ADE_px"], color="black", linestyle="--", label="Constant velocity")
    ax.axhline(results["arms"]["track_only"]["metrics"]["mean_ADE_px"], color="gray", linestyle=":", label="Track-only CFM")
    ax.set(xlabel="Additional historical frames (two current frames fixed)", ylabel="Mean-forecast ADE (pixels)",
           title="Development-only visual memory budget comparison", xticks=[0, 2, 4])
    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=.2)
    fig.text(.5, .01, "One seed;14 overlapping windows;one Heathrow clip;weak image-plane labels;QA pending", ha="center", fontsize=8)
    fig.tight_layout(rect=[0, .04, 1, 1])
    fig.savefig(args.data / "results.png", dpi=180)
    fig.savefig(args.data / "results.svg")
    plt.close(fig)
    report = f"""# Shared visual-memory budget: implementation and development result

GAIVI job584920 completed0:0 on NVIDIA TITAN RTX;27 seconds Slurm elapsed. Program runtime {results['elapsed_seconds']:.2f}s. No paid API calls or tuning. FlowATC remains primary; forecasting and grounded-QA adapters now share one causal retained-frame manifest. Instructor scope acceptance remains pending.

## What was actually run

The forecaster was trained separately for eight arms with matched initialization, seed17,1,000 steps and {audit['parameter_count']:,} parameters. Six fixed slots represent up to four historical frames plus two common current frames. Padding is masked after projection. All arms receive the same latest two annotated positions. The track-only ablation masks every image slot. Seven visual conditions are the common B=0 reference and recent/spaced/feature-change selection at B=2 and4. Feature-change selection is not a semantic event detector. Training is20 overlapping windows from Taipei/Dubai, validation14 from Toronto and evaluation14 from Heathrow.

This is **previously inspected development evidence**, with weak camera-relative cockpit-point labels, one seed and one evaluation recording (C-17). The uncertainty assumption is8pixels, not measured annotation agreement. No calibrated aircraft-surface or broad transfer claim follows.

## Results

| Condition | Historical-frame budget | Mean ADE(px) | Mean FDE(px) |
|---|---:|---:|---:|
| Constant velocity | n/a | {results['cv']['mean_ADE_px']:.2f} | {results['cv']['mean_FDE_px']:.2f} |
""" + "\n".join(table) + """

Recent history had lower mean ADE and FDE than feature-change selection at both budgets. Every visual arm had higher mean ADE than constant velocity. Recent B4 had lower mean FDE than constant velocity, while track-only CFM had the lowest mean ADE and FDE overall. More recent history improved the development scores relative to current-only. Source coverage, overlapping windows, weak labels and one seed limit interpretation. The best-of-20 and marginal 2D energy scores measure different properties and do not establish operational calibration.

![Budget comparison](results.png)

## Video reasoning status and next gate

The frozen-Qwen adapter consumes exactly the same selected/current frame IDs and timestamps; it has no access to QA reference answers or persistent full dialogue. This adapter is implemented, but **no new delayed-event QA was evaluated**. The exporter found zero approved questions. qa_review_queue.jsonl contains48 blank development-case review records, not48 annotated questions. The proposal targets24 reviewed questions across at least six independent recording groups:12 validation,12 fresh evaluation. Existing source reuse cannot satisfy the fresh-evaluation gate by relabeling.

Review native video and annotate visible events, question/answer, supporting historical timestamps, camera motion, current-only solvability and independent approval. Retain only footage supporting the intended temporal/spatial question. The raw per-arm Qwen outputs will still need answer/evidence adjudication. Gemini tuning is optional and remains unready under the cumulative$5 gate.

## Checks and reproducibility

All six targeted tests passed on GAIVI; local data environment passed five and skipped the PyTorch-specific mask test. Tests cover matched budgets/current access, future perturbation invariance, masks/CV, QA target isolation and future-frame rejection. All four model metrics per arm were recomputed from saved samples; target/CV arrays match the separate target file; common parameter count verified. Source image hashes were checked while building the manifest. These are same-agent software checks, not independent human review.

Protocol and source code hashes: protocol.json. Shared inputs: inference_manifest.jsonl; targets: forecast_targets.jsonl. Results/checkpoints on GAIVI: /home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/outputs/shared_memory_budget/run_584920/. Local results/predictions: run_584920/. Old pilot results remain unchanged.

Reproduce the forecaster in the prepared GAIVI pilot directory:

```sh
../.venv/bin/python scripts/shared_budget_forecast.py --data outputs/shared_memory_budget --features outputs/run_584634/frozen_features.npz --out outputs/shared_memory_budget/new_run
```

Use a new output directory. scripts/gaivi_shared_budget.sbatch records the submitted cluster job. The final repository still needs clean-checkout installation/data access and a separately verified under10minute smoke command; this experiment alone does not establish that packaging requirement.
"""
    (args.data / "REPORT.md").write_text(report)
    print(json.dumps(dict(all_metrics_verified=True, arms=8, parameters=audit["parameter_count"])))


if __name__ == "__main__":
    main()
