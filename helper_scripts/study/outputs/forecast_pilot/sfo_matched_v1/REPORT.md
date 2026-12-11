# Bay Area matched 120-second forecast comparison

Six methods forecast the same horizontal position 120 seconds after the last report. The test covers 30,489 windows from 3,081 observed flight segments and 876 aircraft over 4 UTC dates. Three-report compact flow had the lowest mean-position error (3.754 km) and energy score (2.698 km).

Using a three-report slope changed pooled mean-position error by +86 m for bare velocity and by -10 m with compact flow. At the three-report center, compact flow changed mean-position error by -512 m and energy score by -418 m relative to historical resampling. Its disk was 25.95 km² smaller, with coverage differing by -0.18 percentage points.

For straight windows, two-report velocity averaged 1.710 km of mean-position error and three-report compact flow averaged 2.414 km. For turning windows, three-report compact flow averaged 5.797 km compared with 7.545 km for the matching velocity forecast. Turning coverage ranged from 47.8% to 54.9% under the pooled 80% calibration.

## Held-out endpoint results

| Method | Mean-position error (km) | Energy score (km) | Coverage | Disk area (km²) |
|---|---:|---:|---:|---:|
| Two-report velocity | 4.017 | 4.017 | 77.5% | 125.32 |
| Three-report velocity | 4.103 | 4.103 | 77.4% | 130.54 |
| Two-report historical residuals | 4.175 | 3.044 | 77.9% | 100.53 |
| Three-report historical residuals | 4.266 | 3.116 | 78.0% | 106.29 |
| Two-report compact flow | 3.764 | 2.704 | 77.9% | 81.47 |
| Three-report compact flow | 3.754 | 2.698 | 77.8% | 80.34 |

Each method uses a fixed disk radius calibrated to 80% coverage. Test coverage ranged from 77.4% to 78.0%.

## Paired differences

Each row subtracts the second method from the first on the same windows. Negative error and energy deltas favor the first method. Coverage reports percentage points. Brackets give 95% percentile intervals. For error, energy and coverage, resampling draws whole held-out UTC issue days and keeps the radius fixed. For area, it draws whole calibration flight segments and refits radii for both arms together. Area is constant across test windows. Calibration has 1 UTC issue day. The results file also includes calibration-day area intervals when available.

| Comparison | Mean-position error (km) | Energy score (km) | Coverage (percentage points) | Disk area (km²) |
|---|---:|---:|---:|---:|
| Three vs two reports, velocity | +0.0856 [+0.0765, +0.0962] | +0.0856 [+0.0765, +0.0962] | -0.06 [-0.09, -0.03] | +5.23 [+3.79, +9.66] |
| Three vs two reports, historical residuals | +0.0910 [+0.0827, +0.1006] | +0.0725 [+0.0653, +0.0802] | +0.04 [-0.08, +0.17] | +5.76 [+4.01, +7.74] |
| Three vs two reports, compact flow | -0.0102 [-0.0185, -0.0034] | -0.0057 [-0.0126, -0.0005] | -0.14 [-0.21, -0.08] | -1.13 [-1.94, +0.92] |
| Historical residuals vs velocity, two reports | +0.1579 [+0.1306, +0.1837] | -0.9737 [-1.0155, -0.9340] | +0.49 [+0.24, +0.70] | -24.78 [-30.52, -17.99] |
| Historical residuals vs velocity, three reports | +0.1632 [+0.1346, +0.1905] | -0.9869 [-1.0303, -0.9456] | +0.58 [+0.30, +0.73] | -24.25 [-32.26, -18.60] |
| Compact flow vs velocity, two reports | -0.2532 [-0.3065, -0.2165] | -1.3134 [-1.3788, -1.2627] | +0.48 [+0.09, +0.85] | -43.85 [-52.22, -35.31] |
| Compact flow vs velocity, three reports | -0.3490 [-0.4084, -0.3091] | -1.4047 [-1.4781, -1.3504] | +0.40 [-0.02, +0.78] | -50.20 [-60.77, -42.05] |
| Compact flow vs historical residuals, two reports | -0.4111 [-0.4433, -0.3908] | -0.3397 [-0.3662, -0.3236] | -0.01 [-0.23, +0.17] | -19.06 [-23.95, -14.90] |
| Compact flow vs historical residuals, three reports | -0.5122 [-0.5462, -0.4898] | -0.4178 [-0.4479, -0.3995] | -0.18 [-0.59, +0.07] | -25.95 [-31.07, -21.19] |
| Interaction, three vs two reports on the flow–historical difference | -0.1012 [-0.1044, -0.0976] | -0.0781 [-0.0817, -0.0751] | -0.18 [-0.36, -0.01] | -6.89 [-8.69, -4.11] |

The issue-day intervals summarize variation across 4 dates. The machine-readable results also include paired flight-segment and aircraft resampling intervals and all individual UTC issue-day differences. Several windows can share observations, and a physical flight can be represented by more than one archive segment. The mean and uncertainty here use a window-weighted statistic. [Paired results and run receipt](results.json)

### Equal weight per aircraft

Average the matched window differences within each of the 876 aircraft, then give each aircraft one equal vote. The bootstrap resamples whole aircraft and keeps the calibrated radii fixed. Under this weighting, compact flow retained the error and energy advantage over historical resampling, while its disks covered a smaller share of the endpoints. [Equal-aircraft estimates and intervals](aircraft_weighted_sensitivity.json)

| Comparison | Mean-position error (km) | Energy score (km) | Coverage (percentage points) |
|---|---:|---:|---:|
| Compact flow vs historical residuals, two reports | -0.4388 [-0.4750, -0.4048] | -0.3526 [-0.3823, -0.3229] | -1.01 [-1.52, -0.52] |
| Compact flow vs historical residuals, three reports | -0.5390 [-0.5792, -0.5013] | -0.4302 [-0.4640, -0.3975] | -1.42 [-2.02, -0.85] |
| Interaction, three vs two reports on the flow–historical difference | -0.1002 [-0.1057, -0.0948] | -0.0776 [-0.0818, -0.0736] | -0.41 [-0.80, -0.06] |

## Straight and turning motion

On observed motion after issue, measure the sum of the two absolute heading changes between the 0–40, 40–80 and 80–120 second chords. Straight means at most 10° and turning means at least 30°. Shorter than 100 m chords or gaps that prevent verification at 40 or 80 seconds leave the window unclassified. These strata are retrospective diagnostics. The fit, forecast and disk radius use no stratum labels.

### Straight motion

10,567 windows across 2,504 observed flight segments.

| Method | Mean-position error (km) | Energy score (km) | Coverage |
|---|---:|---:|---:|
| Two-report velocity | 1.710 | 1.710 | 96.9% |
| Three-report velocity | 1.783 | 1.783 | 96.6% |
| Two-report historical residuals | 2.552 | 1.672 | 94.3% |
| Three-report historical residuals | 2.614 | 1.732 | 94.3% |
| Two-report compact flow | 2.419 | 1.621 | 92.3% |
| Three-report compact flow | 2.414 | 1.626 | 92.4% |

Selected paired contrasts with UTC issue-day intervals.

| Comparison | Mean-position error (km) | Energy score (km) | Coverage (percentage points) |
|---|---:|---:|---:|
| Three vs two reports, velocity | +0.0731 [+0.0644, +0.0886] | +0.0731 [+0.0644, +0.0886] | -0.28 [-0.34, -0.23] |
| Compact flow vs velocity, three reports | +0.6307 [+0.5468, +0.6825] | -0.1565 [-0.2288, -0.1102] | -4.24 [-4.58, -3.91] |
| Compact flow vs historical residuals, two reports | -0.1329 [-0.1561, -0.1090] | -0.0512 [-0.0672, -0.0388] | -1.99 [-2.19, -1.79] |
| Compact flow vs historical residuals, three reports | -0.2000 [-0.2232, -0.1774] | -0.1058 [-0.1259, -0.0930] | -1.93 [-2.23, -1.68] |

### Turning motion

8,202 windows across 1,979 observed flight segments.

| Method | Mean-position error (km) | Energy score (km) | Coverage |
|---|---:|---:|---:|
| Two-report velocity | 7.455 | 7.455 | 47.8% |
| Three-report velocity | 7.545 | 7.545 | 48.3% |
| Two-report historical residuals | 6.494 | 5.108 | 53.4% |
| Three-report historical residuals | 6.607 | 5.186 | 54.0% |
| Two-report compact flow | 5.809 | 4.450 | 54.9% |
| Three-report compact flow | 5.797 | 4.433 | 54.5% |

Selected paired contrasts with UTC issue-day intervals.

| Comparison | Mean-position error (km) | Energy score (km) | Coverage (percentage points) |
|---|---:|---:|---:|
| Three vs two reports, velocity | +0.0904 [+0.0826, +0.0997] | +0.0904 [+0.0826, +0.0997] | +0.52 [+0.38, +0.64] |
| Compact flow vs velocity, three reports | -1.7488 [-1.7940, -1.7247] | -3.1122 [-3.2084, -3.0472] | +6.18 [+5.94, +6.37] |
| Compact flow vs historical residuals, two reports | -0.6851 [-0.7271, -0.6535] | -0.6573 [-0.7052, -0.6292] | +1.51 [+0.97, +2.05] |
| Compact flow vs historical residuals, three reports | -0.8105 [-0.8544, -0.7757] | -0.7526 [-0.8036, -0.7210] | +0.49 [-0.37, +1.34] |

### Intermediate motion

5,272 windows across 2,058 observed flight segments.

| Method | Mean-position error (km) | Energy score (km) | Coverage |
|---|---:|---:|---:|
| Two-report velocity | 3.969 | 3.969 | 80.4% |
| Three-report velocity | 4.074 | 4.074 | 80.2% |
| Two-report historical residuals | 4.295 | 3.022 | 77.2% |
| Three-report historical residuals | 4.404 | 3.107 | 77.3% |
| Two-report compact flow | 3.809 | 2.609 | 77.8% |
| Three-report compact flow | 3.797 | 2.605 | 77.8% |

### Unclassified motion

6,448 windows across 1,804 observed flight segments.

| Method | Mean-position error (km) | Energy score (km) | Coverage |
|---|---:|---:|---:|
| Two-report velocity | 3.466 | 3.466 | 80.9% |
| Three-report velocity | 3.551 | 3.551 | 80.7% |
| Two-report historical residuals | 3.789 | 2.683 | 83.0% |
| Three-report historical residuals | 3.884 | 2.759 | 82.4% |
| Two-report compact flow | 3.332 | 2.334 | 83.7% |
| Three-report compact flow | 3.317 | 2.325 | 83.6% |


## Data and scoring

The public ADS-B archive provided 43 observed reports and 43 subsequent reports per source window in the Bay Area geofence. The shared forecast prefix consists of the final three observed reports, with the last two used by the two-report slope. Development retained 27,482 of 51,916 archive windows, calibration retained 6,139 of 11,194, and test retained 30,489 of 56,478. The complete timestamp spans, aircraft addresses and observed flight segments are disjoint by partition. Held-out windows by UTC date were 2026-05-12 (7,062), 2026-05-13 (7,132), 2026-05-14 (8,502), 2026-05-15 (7,793). [Archive protocol](../sfo_independent_v1/data_protocol.md) · [Data manifest](../sfo_independent_v1/data_manifest.json)

An exact native report supplied 57 test endpoints. Linear interpolation between consecutive post-issue reports supplied 30,432, with a maximum permitted bracket of 12 seconds. The observed median, 90th percentile and maximum interpolation brackets were 5.40, 9.77 and 12.00 seconds. Verification depends on later report availability, so all estimates describe the verified subset of the archived windows. The source cohort covers airspace near SFO and does not identify airport arrivals or departures.

The two-report center extends the last horizontal displacement divided by elapsed time. The three-report center extends the least-squares slope from the last three timed positions. Both slopes start at the last observed position. A common along-heading and cross-heading frame is defined by the last observed segment. An independent projected-coordinate slope calculation agreed to 1.46e-11 m across the checked real windows. [Scorer](../../../scripts/score_sfo_matched.py)

Historical residuals sample development offsets around the chosen velocity center in the common frame. Compact flow fits the same development offsets as a function of two elapsed times and three horizontal displacements from the common prefix. Its two hidden layers have width 64. Each velocity center has three locally fitted networks, with 900 updates and 32 endpoint draws per seed using 20 Euler steps. Both probabilistic methods have 96 draws per forecast. The same archive indices and Gaussian base noise are reused across the respective two- and three-report arms. The conditional flow uses the small network employed in the Atlantic comparison and was fitted from scratch on Bay Area data. The published FlowATC benchmark uses a separate architecture and full-path scoring. [Compact flow implementation](../../../scripts/run_oceanic_report_forecasts.py) · [FlowATC paper](https://arxiv.org/html/2609.16528v1)

Mean-position error is the distance from the average of the forecast draws to the verified endpoint. The energy score subtracts half of the mean pairwise draw distance from the mean distance to the endpoint. The pairwise mean includes the diagonal, as in the empirical-distribution score. The bare velocity arms are point forecasts, so both quantities coincide. The 80% region is a disk centered on the forecast mean. Its radius is the 4,912th smallest of 6,139 calibration mean-position errors, and its area is π times radius squared. Observed flight and day dependence limits the interpretation of nominal coverage. [Energy score](https://doi.org/10.1198/016214506000001437) · [Protocol](protocol.json)

## Reproduce

Run these commands from the project root after installing `requirements.txt`. Check the saved per-window scores and paired differences offline.

```sh
python scripts/audit_sfo_matched.py --scores-only
```

Rebuild the windows from the included ADS-B extracts, refit the compact flow and generate the endpoint draws locally. The full audit recalculates scores from those draws and checks a subset of the interpolated targets against the rebuilt windows.

```sh
python scripts/prepare_sfo_independent_windows.py
python scripts/score_sfo_matched.py --output local-results/bay-area-matched
python scripts/score_sfo_aircraft_sensitivity.py --directory local-results/bay-area-matched
python scripts/audit_sfo_matched.py --directory local-results/bay-area-matched
python scripts/report_sfo_matched.py --directory local-results/bay-area-matched
```

[Run receipt and input hashes](results.json) · [Per-window scores](test_window_scores.csv) · [Fitted flow weights](flow_weights.pt) · [Independent score audit](audit.json)
