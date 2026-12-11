# Native-time Flow Tiny scoring

The comparison uses all 56,478 held-out windows from the independent May 2026 Bay Area archive. Each window has 43 recorded history reports and 43 recorded future reports. The model receives the last 43 reports and their relative times. The evaluator supplies the native future-report times as the requested forecast grid, matching the paper's timestamp-conditioned comparison. This estimates accuracy conditional on the report schedule. The separate fixed-lead forecasting study uses 120 seconds selected at issue time. [FlowATC paper, sections 3, 4.1 and 6.1](https://arxiv.org/html/2609.16528v1)

Use the 2,000-update EMA checkpoint and its training-only feature scaling. Generate 20 standard Gaussian initial states per window from a stream keyed to the window identifier. Integrate all states from time zero to one using 20 left-endpoint Euler steps. Use prefixes of 1, 5 and 20 draws from that same set. Compute the Euclidean distance in horizontal meters at each of the 43 requested times. Average those distances for each draw's ADE, and take the last distance for its FDE. Compute each minimum independently within the applicable prefix before averaging across windows. Constant velocity propagates the last position and reported horizontal velocity to the same grid. It has one deterministic prediction per window, so its ADE and FDE apply to all three draw counts. The scoring targets are horizontal displacement columns from Table 3.

The early panel consists of 2,048 test windows. Allocate quotas in proportion to available windows on each date, using largest-remainder rounding. Within each date, rank windows by SHA-256 of `bay-area-flow-tiny-early-v1/` followed by their ID and take the first quota. The selection uses dates and IDs only. Run these windows first with the full evaluation settings and reuse their results in the all-window summary. Report window-level SEM to match the presentation in the paper, aircraft-clustered SEM to account for repeated windows from the same aircraft, and date-specific means to show variation across the four held-out dates.

The scoring manifest binds chunks to a dataset and checkpoint hash, the exact code, versions, device, batch size, chunk size, and draw protocol. Chunks persist the test row offsets and eight horizontal scores per window and are written atomically. The scorer verifies row IDs, shapes, and finite scores before reusing completed chunks. Resuming the same command continues from the last completed chunk and reproduces the same random streams, preserving score-key alignment.

Use the archived score chunks to check all held-out rows and repeat one forecast per test date on CPU. Run from the project root after installing `requirements.txt`.

```sh
python scripts/prepare_sfo_independent_windows.py
python scripts/audit_sfo_native_scores.py
```

To run the complete forecast evaluation again on Apple Silicon, use a new scoring directory for the current run. The results and progress are written under that directory.

```sh
python scripts/score_sfo_flow_tiny.py \
  --mode score --checkpoint-step 2000 --device mps --batch 4 --chunk 256 --panel all \
  --output local-results/bay-area-native
```

The included score directory is `outputs/forecast_pilot/sfo_anchor_v1/native_time_scoring`. Its early-panel and complete results are saved as `early_panel_results.json` and `all_heldout_results.json`. The all-window result is written after coverage and uniqueness checks pass.
