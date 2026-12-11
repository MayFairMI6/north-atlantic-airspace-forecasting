# Continuous horizontal prediction regions

[FlowATC](https://arxiv.org/html/2609.16528#S3.SS3) remains the anchor. The departure map stayed sparse after ensemble widening. A continuous disk answers a more direct question: how far from the point prediction must a region extend to cover approximately 80% of future positions? The disk is an empirical location region and assigns no probability to individual cells.

## Frozen method

For each phase and five-second horizon, calibrate one radius separately around the raw recent-history flow mean and two-point constant velocity. Calculate Euclidean horizontal errors on the calibration flights. Choose the ordered error with rank ⌈0.8(n+1)⌉, using the split-conformal construction. Freeze radii before the six new September dates are scored. JFK radii use the 175 reserved July 26–August 6 flights. Heathrow uses the frozen JFK departure radii for transfer, plus a separately labeled sensitivity using radii estimated from the 363 inspected August 8–18 Heathrow departures. [Split conformal method](https://arxiv.org/abs/1604.04173)

The forecast model, paths, and means stay fixed. At each horizon, compare hits and area for continuous disks and the original 100 m grid. The old grid region is a union of occupied cells containing at least 80% of sampled paths, including ties. The disk has a nominal calibration target for observed positions. These are distinct quantities. Coverage is measured at each horizon separately. Ordered dates and flight-level dependence preclude asserting a finite-sample guarantee for this deployment.

## Independent September results

The six new source dates span September 1–11, 2022. The test cohorts were disjoint by flight ID from known development and prior evaluation flights and from one another. The acquired data hashes matched the source manifest. All model weights and fitted radii were frozen before scoring.

| Airport and phase | Flights | Raw grid coverage / area | JFK-fit flow disk coverage / area | JFK-fit constant-velocity disk coverage / area |
|---|---:|---:|---:|---:|
| JFK arrivals | 113 | 54.0% / 0.137 km² | 77.0% / 0.238 km² | 77.0% / 0.324 km² |
| JFK departures | 115 | 10.4% / 0.180 km² | 80.0% / 3.254 km² | 89.6% / 14.413 km² |
| Heathrow departures | 362 | 3.0% / 0.174 km² | 49.7% / 3.254 km² | 96.4% / 14.413 km² |

All values are at +30 seconds. The JFK flow departure disk radius is 1.02 km and the constant-velocity radius is 2.14 km. The flow disk used about 77% less area than the constant-velocity disk at JFK, with 9.6 percentage points less coverage. Across the six dates, JFK flow departure coverage varied from 61.9% to 90.0% at +30 seconds and was 53.9% at +5 seconds and 67.8% at +20 seconds when pooled by horizon. This is a single-horizon result rather than evidence of reliable coverage throughout the timeline.

A Heathrow-local calibration on the earlier August block gives the flow disk 85.9% coverage using 8.180 km² and constant velocity 81.8% using 5.372 km². The two probability-region sizes reflect different point forecast accuracy: on fresh Heathrow departures the horizontal mean endpoint error was 1,090 m for JFK flow and 711 m for constant velocity. The calibration neither modifies those point forecasts nor adds density within the region.

## Replay decision

Keep the raw ensemble map in the offline replay and label cell shares as uncalibrated. Report the fresh +30 s grid coverage separately from the original example's cohort metrics. Keep the circles as a research comparison. Their footprint, time-dependent coverage and transfer failure preclude using them as a default decision region. The research result is that a continuous region can deliver the target coverage on the JFK departure endpoint at a much larger footprint, while locally calibrated constant velocity is a strong Heathrow reference.

## Reproduce locally

```sh
PYTHONPATH=tmp/amelia-zero-shot-runtime:tmp/international-surface-runtime \
  .venv/bin/python scripts/evaluate_occupancy_prediction_regions.py \
  --stage fit --out outputs/forecast_pilot/occupancy_regions_v1
PYTHONPATH=tmp/amelia-zero-shot-runtime:tmp/international-surface-runtime \
  .venv/bin/python scripts/evaluate_occupancy_prediction_regions.py \
  --stage test --out outputs/forecast_pilot/occupancy_regions_v1
```

[Protocol](protocol.json) · [Frozen radii](fit.json) · [September scores](test_results.json) · [Archive provenance](source_manifest.json)
