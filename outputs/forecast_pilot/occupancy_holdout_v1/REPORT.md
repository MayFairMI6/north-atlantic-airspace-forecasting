# Frozen JFK occupancy check and Heathrow transfer

[FlowATC](https://arxiv.org/html/2609.16528#S3.SS3) remains the anchor. This run evaluates the three frozen JFK history policies without further training. The protocol fixes the date blocks by project records before scoring. JFK test (115 arrivals, 123 departures) and Heathrow test (363 departures) each use six source dates spanning August 8–18, 2022. These dates previously appeared in the Frankfurt study. We found no earlier use at the evaluated airports. All three new cohorts, including the 175 JFK flights reserved for calibration, are disjoint by flight ID. The Heathrow cohort excludes flight IDs present in the JFK cohorts.

The latest two observations are shared across policies. Forecasts use the original checkpoints, original seeded sampler and 20 paths. Deterministic constant velocity uses the last observed pair. The probabilistic constant-velocity control adds 20 training residual paths selected within the same phase. Recent, evenly spaced and change-selected checkpoints each use one frozen training seed.

## Results

Lower scores and errors are better. Three-dimensional average displacement error (ADE) scores the mean forecast. Whole-path energy scores the ensemble over six three-dimensional forecast states. Coverage is the fraction of actual positions falling in cells containing at least 80% of forecast draws at +30 seconds, including ties, on the 100 m grid. The region can contain more than 80% of the draws. Brier score measures the full distribution of probability over cells, rather than the region hit alone.

| Cohort | Forecast | 3D ADE (m) | Path energy (m) | +30 s Brier | +30 s coverage | Mean region area (km²) |
|---|---|---:|---:|---:|---:|---:|
| JFK arrivals | Constant velocity | 203.1 | — | — | — | — |
| JFK arrivals | Constant velocity + residuals | 197.8 | 432.4 | 1.015 | 45.2% | 0.143 |
| JFK arrivals | Recent | 155.2 | 323.3 | 1.016 | 42.6% | 0.138 |
| JFK arrivals | Evenly spaced | 160.2 | 337.4 | 1.008 | 42.6% | 0.133 |
| JFK arrivals | Change-selected | 177.2 | 372.2 | 1.019 | 38.3% | 0.155 |
| JFK departures | Constant velocity | 641.2 | — | — | — | — |
| JFK departures | Constant velocity + residuals | 690.0 | 1,461.0 | 1.049 | 2.4% | 0.197 |
| JFK departures | Recent | 544.7 | 1,267.4 | 1.055 | 4.9% | 0.179 |
| JFK departures | Evenly spaced | 568.9 | 1,357.5 | 1.054 | 8.9% | 0.176 |
| JFK departures | Change-selected | 605.6 | 1,454.6 | 1.056 | 8.9% | 0.172 |
| Heathrow departures | Constant velocity | 358.9 | — | — | — | — |
| Heathrow departures | Constant velocity + residuals | 576.0 | 1,278.3 | 1.049 | 2.5% | 0.198 |
| Heathrow departures | Recent | 452.0 | 1,119.0 | 1.059 | 5.0% | 0.175 |
| Heathrow departures | Evenly spaced | 559.1 | 1,397.9 | 1.065 | 2.2% | 0.170 |
| Heathrow departures | Change-selected | 521.4 | 1,304.0 | 1.068 | 3.3% | 0.163 |

Recent beats constant velocity on JFK 3D mean error by 47.9 m for arrivals and 96.5 m for departures. The paired flight-bootstrap intervals are 25.1–71.6 m and 45.1–149.1 m lower, respectively. At Heathrow the comparison reverses: the recent mean is 93.0 m worse, with a paired interval of 71.2–114.4 m worse. These intervals resample flights within the available cohort and do not account for training-seed variation or possible date dependence. Recent has the lowest pooled whole-path energy at both airports, but the baseline with training residuals scores better in departure cell Brier at +30 seconds. None of the displayed departure ensembles provides close to 80% empirical coverage. On the 200 m grid, recent improves from 4.9% to 21.1% at JFK and from 5.0% to 12.4% at Heathrow.

As a descriptive check, the median horizontal endpoint miss of the recent mean was 800 m for JFK departures and 717 m for Heathrow departures. The median radius containing 80% of individual endpoints around the forecast mean was 514 m and 540 m, respectively. The median closest-draw miss was 334 m and 376 m. These summaries indicate both inadequate spread and substantial displacement of the ensemble; wider regions should be judged alongside footprint and proper scores.

## Decision

The result supports keeping recent history as the JFK replay default and retaining constant velocity as the Heathrow point reference. The coverage failure warrants testing a validation-only spread correction if selected by the user. Compare coverage, region area and proper scores together. A mean-preserving correction can change occupancy but cannot repair Heathrow's point-forecast deficit. The 175 JFK calibration inputs span July 26 through August 6 and were assembled without running forecasts on them. The August 8–18 block is now inspected. A method or tuning objective selected after this audit requires a further untouched block for confirmation. Do not label the map as calibrated based on these results.

## Reproduce

From the project root:

```sh
PYTHONPATH=tmp/amelia-zero-shot-runtime:tmp/international-surface-runtime \
  .venv/bin/python scripts/evaluate_occupancy_holdout.py \
  --protocol outputs/forecast_pilot/occupancy_holdout_v1/protocol.json \
  --out outputs/forecast_pilot/occupancy_holdout_v1
```

[Protocol](protocol.json) · [Machine-readable scores](results.json)
