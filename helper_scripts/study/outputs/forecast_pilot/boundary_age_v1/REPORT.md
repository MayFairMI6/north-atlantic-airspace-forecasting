# Report age and fixed-time North Atlantic boundary forecasts

The benchmark scored **48/48 windows across all five arms**. The request archive contains 96/96 response files and 96 valid forecasts.

Two previously unused Bluebird profiles supplied 16 simulated endpoints, one profile per boundary with four aircraft and paired steady and gust conditions. Forecasts were issued at minute 20 and scored at minute 30. Latest reports were 0, 5 or 10 minutes old, with three reports spaced five minutes apart. The elapsed time from the newest report to the target was therefore 10, 15 or 20 minutes.

## Errors and disk coverage by report age

Every method in a comparison uses the same windows with valid scores from all five arms. The valid column gives each arm’s scoreable windows before matching. Boundary error is the absolute difference between forecast and observed signed distance from the boundary, in kilometres. The sign is positive toward the destination. Horizontal error is the distance between the forecast and observed positions. Disk coverage is the fraction of endpoints inside the forecast’s nominal 80% disk, including its rim. Disk area is π times radius squared. Larger disks can cover more endpoints even when their centers are less accurate. Flow metrics average three frozen model seeds within each window.

| Age (min) | Forecast | Valid / planned | Matched | Boundary error (km) | Horizontal error (km) | Inside 80% disk | Mean disk area (km²) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | Constant velocity | 16/16 | 16 | 3.23 | 19.62 | 50.0% | 1,844.6 |
| 0 | Residual resampling | 16/16 | 16 | 2.32 | 19.27 | 50.0% | 1,498.3 |
| 0 | Heading-aligned flow | 16/16 | 16 | 2.19 | 21.36 | 50.0% | 1,832.2 |
| 0 | Luna concise | 16/16 | 16 | 3.58 | 18.93 | 18.8% | 23.4 |
| 0 | Luna with two examples | 16/16 | 16 | 3.67 | 19.07 | 18.8% | 61.4 |
| 5 | Constant velocity | 16/16 | 16 | 3.01 | 20.72 | 50.0% | 1,844.6 |
| 5 | Residual resampling | 16/16 | 16 | 2.18 | 20.21 | 50.0% | 1,498.3 |
| 5 | Heading-aligned flow | 16/16 | 16 | 2.00 | 23.21 | 50.0% | 1,832.2 |
| 5 | Luna concise | 16/16 | 16 | 3.50 | 16.79 | 25.0% | 148.6 |
| 5 | Luna with two examples | 16/16 | 16 | 3.38 | 19.65 | 25.0% | 95.6 |
| 10 | Constant velocity | 16/16 | 16 | 2.69 | 22.20 | 50.0% | 1,844.6 |
| 10 | Residual resampling | 16/16 | 16 | 2.14 | 21.65 | 50.0% | 1,498.3 |
| 10 | Heading-aligned flow | 16/16 | 16 | 2.09 | 25.80 | 50.0% | 1,832.2 |
| 10 | Luna concise | 16/16 | 16 | 3.17 | 21.36 | 25.0% | 222.8 |
| 10 | Luna with two examples | 16/16 | 16 | 3.18 | 16.02 | 25.0% | 223.2 |
| All | Constant velocity | 48/48 | 48 | 2.98 | 20.85 | 50.0% | 1,844.6 |
| All | Residual resampling | 48/48 | 48 | 2.21 | 20.37 | 50.0% | 1,498.3 |
| All | Heading-aligned flow | 48/48 | 48 | 2.09 | 23.45 | 50.0% | 1,832.2 |
| All | Luna concise | 48/48 | 48 | 3.42 | 19.03 | 22.9% | 131.6 |
| All | Luna with two examples | 48/48 | 48 | 3.41 | 18.25 | 22.9% | 126.8 |

The smallest mean boundary error over the matched windows was 2.09 km for Heading-aligned flow. The smallest mean horizontal error was 18.25 km for Luna with two examples.

## Paired changes within each profile

Each change is the older report age minus the younger report age, matched on the same aircraft and weather. All methods use the same paired windows at both ages. The full summary includes 5-to-10-minute changes, method-specific matched counts, and signed error and side accuracy.

| Boundary | Forecast | Age comparison (min) | Matched / planned | Δ boundary error (km) | Δ horizontal error (km) | Δ coverage (percentage points) | Δ disk area (km²) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Gander–Shanwick | Constant velocity | 5 vs 0 | 8/8 | -0.50 | +0.37 | +0.0 | +0.0 |
| Gander–Shanwick | Residual resampling | 5 vs 0 | 8/8 | -0.25 | +0.04 | +0.0 | +0.0 |
| Gander–Shanwick | Heading-aligned flow | 5 vs 0 | 8/8 | -0.39 | +1.59 | +0.0 | +0.0 |
| Gander–Shanwick | Luna concise | 5 vs 0 | 8/8 | -0.19 | -3.06 | +0.0 | +176.2 |
| Gander–Shanwick | Luna with two examples | 5 vs 0 | 8/8 | -0.71 | +0.15 | +0.0 | +45.9 |
| Gander–Shanwick | Constant velocity | 10 vs 0 | 8/8 | -0.89 | +0.93 | +0.0 | +0.0 |
| Gander–Shanwick | Residual resampling | 10 vs 0 | 8/8 | -0.53 | +0.44 | +0.0 | +0.0 |
| Gander–Shanwick | Heading-aligned flow | 10 vs 0 | 8/8 | -0.69 | +3.94 | +0.0 | +0.0 |
| Gander–Shanwick | Luna concise | 10 vs 0 | 8/8 | -0.54 | +3.95 | +0.0 | +338.5 |
| Gander–Shanwick | Luna with two examples | 10 vs 0 | 8/8 | -0.67 | -8.24 | +12.5 | +252.8 |
| New York Oceanic East–Santa Maria | Constant velocity | 5 vs 0 | 8/8 | +0.05 | +1.83 | +0.0 | +0.0 |
| New York Oceanic East–Santa Maria | Residual resampling | 5 vs 0 | 8/8 | -0.01 | +1.85 | +0.0 | +0.0 |
| New York Oceanic East–Santa Maria | Heading-aligned flow | 5 vs 0 | 8/8 | +0.02 | +2.12 | +0.0 | +0.0 |
| New York Oceanic East–Santa Maria | Luna concise | 5 vs 0 | 8/8 | +0.03 | -1.24 | +12.5 | +74.2 |
| New York Oceanic East–Santa Maria | Luna with two examples | 5 vs 0 | 8/8 | +0.13 | +1.01 | +12.5 | +22.5 |
| New York Oceanic East–Santa Maria | Constant velocity | 10 vs 0 | 8/8 | -0.18 | +4.23 | +0.0 | +0.0 |
| New York Oceanic East–Santa Maria | Residual resampling | 10 vs 0 | 8/8 | +0.17 | +4.32 | +0.0 | +0.0 |
| New York Oceanic East–Santa Maria | Heading-aligned flow | 10 vs 0 | 8/8 | +0.49 | +4.94 | +0.0 | +0.0 |
| New York Oceanic East–Santa Maria | Luna concise | 10 vs 0 | 8/8 | -0.29 | +0.90 | +12.5 | +60.2 |
| New York Oceanic East–Santa Maria | Luna with two examples | 10 vs 0 | 8/8 | -0.30 | +2.14 | +0.0 | +70.9 |

## Boundary, weather and direction comparisons

Values pool the three ages within a stratum and use windows valid for all five methods. The downloadable table has each stratum by age, including boundary-by-weather and boundary-by-direction slices. The full summary also has matched differences for every method pair.

| Stratum | Matched / planned | CV boundary error (km) | Residual boundary error (km) | Flow boundary error (km) | Concise boundary error (km) | Two-example boundary error (km) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Gander–Shanwick | 24/24 | 4.01 | 2.41 | 2.17 | 4.51 | 4.70 |
| New York Oceanic East–Santa Maria | 24/24 | 1.95 | 2.02 | 2.02 | 2.33 | 2.12 |
| Gusts | 24/24 | 2.92 | 2.23 | 2.06 | 3.43 | 3.53 |
| Steady | 24/24 | 3.04 | 2.19 | 2.13 | 3.41 | 3.29 |
| Eastbound | 24/24 | 4.95 | 2.38 | 2.04 | 5.26 | 5.40 |
| Westbound | 24/24 | 1.01 | 2.04 | 2.15 | 1.58 | 1.42 |

## Prompt selection and response failures

**Prompt selection is Luna with two examples.** The preset rule takes the higher valid count, then the lower mean horizontal error on common prompt windows. Concise returned 48 valid forecasts and two examples returned 48, with 48 paired forecasts. The paired mean horizontal errors were 19.03 km for concise and 18.25 km for two examples. The primary study outcome is absolute signed boundary-distance error.

The receipts record 96 attempts. Archived usage was 35,516 input tokens and 63,878 output tokens, including 60,530 reasoning tokens.

The estimated cost for returned usage was **$0.03549060** and the cumulative estimate including the two pilots was **$0.03907720** against the $1 cap. The ledger records 0 retries and 0 Google requests.

All attempts returned a valid forecast. The request and response IDs passed the recorded provenance checks.

## Retrospective accuracy failure

The concise prompt’s largest boundary error on the matched windows was **9.47 km** for E2 eastbound in steady wind at Gander–Shanwick with a 5-minute-old report. The predicted signed distance was +108.64 km and the observed distance was +99.17 km. Constant velocity had 6.49 km of boundary error on the same window. The observed endpoint lay outside the concise forecast’s 8.00 km disk.

## Scope and offline reproduction

For 16/16 simulated aircraft and weather runs, the observed endpoint was on the destination side at the target after being on the origin side at issue. On this design, a predict-destination rule has 100% side accuracy. The denominator for false crossing rate is zero. Both weather runs share a profile at each boundary, and every report age reuses the same endpoint. The comparisons describe these two profiles. Estimating performance or 80% disk calibration across new profiles and real flights requires independent observations that include crossings and noncrossings.

The per-window table includes the simulated flight level at the latest report minute. For flow, its radius column averages the three radii and its area column averages the three areas.

From the repository root, use the standard Python interpreter and the saved case, track, request, attempt and response files. The scoring command runs offline and uses the archived baseline forecast centers and radii.

```sh
python3 scripts/score_boundary_age.py
```

[Comparison table](boundary_summary.csv) · [Full summary and paired contrasts](summary.json) · [Per-window forecasts and observed flight levels](window_forecasts.csv) · [Window scores and response checksums](scores.json) · [Failures by request](failures.json)

The source benchmark directory also includes the cost and request ledger in `dispatch_ledger.json`.
