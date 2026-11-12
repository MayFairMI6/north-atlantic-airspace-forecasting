# Four-frame forecasting replay and audit

## Result

A local CPU replay of GAIVI run 584920 regenerated all four metrics for each of eight saved CFM arms and both constant-velocity point metrics. The replay checked the archived training runner and the selector against the frozen protocol hashes, verified four original video and 88 extracted-frame checksums, and rebuilt all 336 manifest rows and 48 target records from the cached features, timestamps and labels. A separate audit re-decoded all 88 frames from the source videos and matched the saved images pixel for pixel. Both calculations matched the saved scores. [Frozen protocol](protocol.json) · [Saved predictions and result log](run_584920/) · [Source inventory](../visual_forecast_pilot/sources.json)

| Condition | Historical frames | Current image frames | Mean ADE (px) | Mean FDE (px) |
|---|---:|---:|---:|---:|
| Track-only CFM | 0 | 0 | 5.61 | 7.09 |
| Two-point constant velocity | 0 | 0 | 6.99 | 10.06 |
| Recent B4 | 4 | 2 | 7.28 | 9.15 |
| Feature-change B4 | 4 | 2 | 7.65 | 10.31 |
| Spaced B4 | 4 | 2 | 9.33 | 10.67 |
| Current-only CFM | 0 | 2 | 11.89 | 17.93 |

Every row uses the same two latest annotated positions. For each window the 20 sampled trajectories are averaged first. ADE averages Euclidean error over the three horizons and all windows. FDE uses only the last horizon, approximately 3 seconds after cutoff. A pixel is one unit in the 640 × 360 resized image. Best-of-20 and marginal energy describe different properties. [Metric and sampling code](run_584920/code_snapshot/shared_budget_forecast.py)

Recent B4 had the lowest mean ADE and FDE among visual arms. It had lower FDE than constant velocity and higher ADE. Track-only CFM had the lowest ADE and FDE overall. Recent and feature change each won seven windows on ADE. The mean difference (recent minus feature change) was −0.366 px, and leaving out one window at a time gave differences from −0.722 to +0.175 px. The policies retained different histories for 13 of 14 test windows. These are descriptive checks on overlapping windows, so the range is a sensitivity check rather than a confidence interval.

## What was held fixed

- For each matched B4 window, the candidate prefix, cutoff, two current frame IDs and timestamps, numerical conditioning, reference trajectory and evaluation horizons were identical. Four slots changed only through the historical frame policy. Track-only masks all six image slots. Both numeric controls use the same past positions.
- Each CFM arm trained its own 61,350-parameter model with the same architecture, initialization seed, 1,000 steps, AdamW settings and validation checkpoint rule. The audit verified the recorded checkpoint selection against each validation-loss history. These are matched training runs with independently fitted weights.
- The selector uses only the observed prefix. Feature change ranks adjacent historical ResNet18 embedding distances. The archived forward function reads the image features, relative times, masks and four numeric inputs. Test target values are used for scoring and the target tensor supplies the sample count. The replay and source inspection found no direct use of future target values as model input.
- The retained frame count measures what reaches the forecaster. Feature-change ranking can require encoding the eligible prefix, so this comparison does not measure video acquisition or encoding savings.

## Failure case

In `heathrow_006` the cutoff was 16.016 s. Both policies received 15.015 and 16.016 s as current frames. Recent kept 11.011, 12.012, 13.013 and 14.014 s. Feature change swapped 11.011 s for 10.010 s. Both visual forecasts drifted right in image coordinates while the reference moved left. The final mean-forecast errors were 17.95 px (recent) and 21.29 px (feature change), versus 3.73 px (track-only) and 6.67 px (constant velocity). The case ADEs were 12.38, 13.45, 3.04 and 4.80 px respectively. Camera motion and weak labels are plausible contributors. The comparison cannot attribute the failure to either one. [Failure figure](heathrow_006_failure.png) · [Case trace and inputs](../../CODE_WALKTHROUGH.md)

## Verification boundary

The 20 training windows come from Taipei and Dubai, 14 validation windows from Toronto, and 14 test windows from a single previously inspected Heathrow RAF C-17 recording. The coordinates come from Lucas–Kanade candidates after assistant visual review. The 8 px label scale was assumed and has no measured agreement study. One model seed and one evaluation recording support a development observation. A fresh, source-grouped evaluation would be needed for a retention benefit claim.

The historical runner is archived with the results. The live runner has subsequent variable-velocity changes. This replay used the saved samples rather than generating new samples from the checkpoints. Local checks gave eight passes and one skip for the PyTorch-specific mask test. The original run log records the GPU tests. The read-only replay needs the existing local source files and the project NumPy environment. Clean-checkout training and the course smoke test are separate packaging tasks.

## Replay command

Run from the project folder. Omit `--case` for just the verification and aggregate metrics.

```sh
.venv/bin/python scripts/report_shared_budget.py \
  --data outputs/shared_memory_budget \
  --run outputs/shared_memory_budget/run_584920 \
  --verify-only --case heathrow_006
```

Output is JSON on standard output. The command does not write result artifacts or require a GPU, account or API key. [Replay implementation](../../scripts/report_shared_budget.py)
