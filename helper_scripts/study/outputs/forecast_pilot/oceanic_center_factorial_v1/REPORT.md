# Forecast center and residual method on the 2025 North Atlantic transfer cohort

This retrospective ablation crossed two velocity centers with empirical residual resampling and conditional flow. We used all 1,286 previously scored Santa Maria–Shanwick windows across 74 UTC issue days. Every arm received the elapsed time of the next recorded report, with a median query of 6.57 min. The ablation protocol was frozen before scoring the new arms. [Ablation protocol](protocol.json) · [2025 confirmation](../oceanic_confirmation_2025/REPORT.md)

We estimated the center using either the slope between the last two reports or least-squares velocity from all three reports. Both extrapolations started from the latest measured position. We kept the heading axis defined by the last two reports fixed across all arms and retained the same history and elapsed-time features for both flow fits. Both residual methods used 273 Gander–Shanwick development windows. We fit each center's residuals separately and reused the frozen sample and training seeds. The three conditional-flow seeds contributed equally to reported scores.

## Forecast scores

Position error is the distance from the predictive mean to the recorded position. The energy score evaluates the distribution of forecast draws. Lower values indicate better accuracy for both measures. The 73-window Gander–Shanwick calibration set supplied a fixed 80%-nominal disk per arm and seed. Area is averaged across seeds.

| Forecast | Position error (km) | Energy score (km) | Coverage | Disk area (km²) |
| --- | ---: | ---: | ---: | ---: |
| Two-report velocity | 5.62 | 5.62 | 95.9% | 1,845 |
| Three-report velocity | 8.01 | 8.01 | 94.7% | 2,444 |
| Two-report empirical resampling | 5.35 | 4.30 | 95.2% | 1,498 |
| Three-report empirical resampling | 7.53 | 5.81 | 94.4% | 2,391 |
| Two-report conditional flow | 5.97 | 4.78 | 95.6% | 1,700 |
| Three-report conditional flow | 7.08 | 5.56 | 94.6% | 1,832 |

## Paired contrasts

Each difference averages the matched windows. Brackets give 95% percentile intervals from 4,000 resamples of paired UTC target issue days. Area differences use the fixed source calibration. Positive position and energy differences indicate higher error for the first term. The interaction subtracts the flow-minus-empirical difference with the two-report center from the same difference with the three-report center.

| Contrast | Position error (km) | Energy score (km) | Coverage (percentage points) | Disk area (km²) |
| --- | ---: | ---: | ---: | ---: |
| Flow − empirical, two reports | +0.62 [+0.44, +0.79] | +0.48 [+0.34, +0.60] | +0.4 [-0.2, +1.0] | +202 |
| Flow − empirical, three reports | -0.45 [-0.78, -0.13] | -0.25 [-0.49, -0.03] | +0.2 [-0.8, +1.2] | -559 |
| Flow − velocity, two reports | +0.35 [+0.13, +0.56] | -0.84 [-1.09, -0.61] | -0.3 [-0.8, +0.3] | -144 |
| Flow − velocity, three reports | -0.93 [-1.31, -0.57] | -2.45 [-2.87, -2.05] | -0.1 [-0.9, +0.8] | -612 |
| Empirical − velocity, two reports | -0.27 [-0.44, -0.10] | -1.32 [-1.53, -1.12] | -0.7 [-1.2, -0.2] | -346 |
| Empirical − velocity, three reports | -0.48 [-0.73, -0.24] | -2.21 [-2.50, -1.92] | -0.3 [-1.1, +0.5] | -53 |
| Three − two reports, velocity | +2.39 [+2.12, +2.69] | +2.39 [+2.12, +2.69] | -1.2 [-1.9, -0.5] | +600 |
| Three − two reports, empirical | +2.18 [+1.90, +2.47] | +1.50 [+1.30, +1.72] | -0.8 [-1.6, +0.0] | +893 |
| Three − two reports, flow | +1.11 [+0.97, +1.26] | +0.78 [+0.67, +0.89] | -1.0 [-1.5, -0.4] | +132 |
| Flow − empirical interaction, three minus two reports | -1.07 [-1.36, -0.80] | -0.72 [-0.95, -0.52] | -0.2 [-1.2, +0.8] | -761 |

Empirical resampling scored lower on position error and energy with the two-report center. Conditional flow had lower mean errors with the three-report center. The interaction intervals lay below zero under both UTC-day and crossed day–aircraft resampling. The three-report flow advantage was sensitive to aircraft recurrence because its crossed-resampling intervals included zero. All three methods had lower observed errors with the two-report center. Two-report empirical resampling had the lowest pooled errors and smallest calibrated disk. [Independent audit](audit/REPORT.md)

The archived comparison of three-report flow with two-report empirical resampling had differences of +1.73 km in position error and +1.26 km in energy score. Comparing flow to empirical at the two-report center accounts for +0.62 km and +0.48 km, respectively. Switching flow from the two-report to the three-report center accounts for the remaining +1.11 km and +0.78 km. This decomposition describes the shared 2025 cohort and its report-time queries.

## Reproduction

The two-report velocity, two-report empirical and three-report flow arms reproduced the archived target and calibration draws, calibrated radii, metrics and original paired contrasts. The largest absolute difference across archived draws and radii was 0 m. Reproduce from the repository root with `python scripts/score_oceanic_center_factorial.py`. The scorer checks checksums for the frozen protocol, code and source inputs before running.

[Machine-readable results](results.json) · [Target and calibration draws](forecasts.npz) · [Per-window scores](per_case.npz)
