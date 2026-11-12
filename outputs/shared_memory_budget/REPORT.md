# Shared visual-memory budget: implementation and development result

GAIVI job584920 completed0:0 on NVIDIA TITAN RTX;27 seconds Slurm elapsed. Program runtime 17.92s. No paid API calls or tuning. FlowATC remains primary; forecasting and grounded-QA adapters now share one causal retained-frame manifest. Instructor scope acceptance remains pending.

## What was actually run

The forecaster was trained separately for eight arms with matched initialization, seed17,1,000 steps and 61,350 parameters. Six fixed slots represent up to four historical frames plus two common current frames. Padding is masked after projection. All arms receive the same latest two annotated positions. The track-only ablation masks every image slot. Seven visual conditions are the common B=0 reference and recent/spaced/feature-change selection at B=2 and4. Feature-change selection is not a semantic event detector. Training is20 overlapping windows from Taipei/Dubai, validation14 from Toronto and evaluation14 from Heathrow.

This is **previously inspected development evidence**, with weak camera-relative cockpit-point labels, one seed and one evaluation recording (C-17). The uncertainty assumption is8pixels, not measured annotation agreement. No calibrated aircraft-surface or broad transfer claim follows.

## Results

| Condition | Historical-frame budget | Mean ADE(px) | Mean FDE(px) |
|---|---:|---:|---:|
| Constant velocity | n/a | 6.99 | 10.06 |
| track_only | 0 | 5.61 | 7.09 |
| current_only | 0 | 11.89 | 17.93 |
| recent_b2 | 2 | 7.73 | 10.34 |
| spaced_b2 | 2 | 9.46 | 15.76 |
| feature_change_b2 | 2 | 12.99 | 21.29 |
| recent_b4 | 4 | 7.28 | 9.15 |
| spaced_b4 | 4 | 9.33 | 10.67 |
| feature_change_b4 | 4 | 7.65 | 10.31 |

Recent history had lower mean ADE and FDE than feature-change selection at both budgets. Every visual arm had higher mean ADE than constant velocity. Recent B4 had lower mean FDE than constant velocity, while track-only CFM had the lowest mean ADE and FDE overall. Source coverage, overlapping windows, weak labels and one seed limit interpretation. Best-of-20 and marginal 2D energy measure different properties. The [four-frame audit](FOUR_FRAME_AUDIT.md) gives the replay command and case-level sensitivity.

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
