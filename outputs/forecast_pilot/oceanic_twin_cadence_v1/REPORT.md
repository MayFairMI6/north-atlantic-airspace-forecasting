# Fixed-horizon forecasting under simulated oceanic reporting gaps

The study compares three forecasts anchored in [FlowATC](https://arxiv.org/abs/2609.16528) across two simulated North Atlantic boundaries. The [frozen protocol](protocol.json) specifies eight route, speed and starting-distance profiles per boundary, each run under steady wind and paired seeded gusts. This produced **32 Bluebird runs** and **1152 matched forecast windows**.

At minute 20, each method received the same three observed states at one-, five- or ten-minute spacing. Scoring used the exact simulator positions at +5, +10 and +15 minutes. Each boundary, cadence and horizon has 64 windows from eight profiles, with four aircraft and two weather runs per profile. The forecast target is horizontal position. Region coverage uses the saved Gander–Shanwick 80% calibration radii from the original irregular-query benchmark. All fitting and calibration used recorded Gander–Shanwick inputs. [Source and checksums](source_manifest.json)

Position error is the distance from the prediction mean to the simulator position. The energy score measures the distribution of endpoint draws against that same position. Both are lower-is-better. Flow metrics average three frozen model seeds. Area is the mean area of the source-calibrated disks. Geographic crossing times fall between 1391.9 and 1924.6 seconds on the simulation clock. [All metrics and paired intervals](results.json)

Constant velocity led on position error in 15 of 18 simulated comparisons. Heading-aligned flow led on energy score in 11 of 18. At New York Oceanic East–Santa Maria and a +10-minute horizon, moving from one- to ten-minute reports raised flow's mean position error from 9.49 km to 10.06 km and lowered coverage from 86.5% to 81.8% at the same region area. These scenario results complement the [recorded next-report comparison](../oceanic_confirmation_2025/REPORT.md), where transferred residual resampling led on energy score.

## Gander–Shanwick

| Report interval | Forecast time | Method | Position error | Energy score | Coverage | Region area |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 1 min | +5 min | Constant velocity | 1.37 km | 1.37 km | 100.0% | 1,845 km² |
| 1 min | +5 min | Residual resampling | 2.14 km | 1.87 km | 100.0% | 1,498 km² |
| 1 min | +5 min | Heading-aligned flow | 2.78 km | 2.51 km | 100.0% | 1,832 km² |
| 1 min | +10 min | Constant velocity | 9.29 km | 9.29 km | 81.2% | 1,845 km² |
| 1 min | +10 min | Residual resampling | 10.50 km | 8.72 km | 81.2% | 1,498 km² |
| 1 min | +10 min | Heading-aligned flow | 9.77 km | 7.86 km | 84.4% | 1,832 km² |
| 1 min | +15 min | Constant velocity | 22.17 km | 22.17 km | 68.8% | 1,845 km² |
| 1 min | +15 min | Residual resampling | 23.71 km | 19.69 km | 57.8% | 1,498 km² |
| 1 min | +15 min | Heading-aligned flow | 21.46 km | 17.33 km | 68.8% | 1,832 km² |
| 5 min | +5 min | Constant velocity | 1.77 km | 1.77 km | 100.0% | 1,845 km² |
| 5 min | +5 min | Residual resampling | 2.21 km | 1.90 km | 100.0% | 1,498 km² |
| 5 min | +5 min | Heading-aligned flow | 2.51 km | 2.43 km | 100.0% | 1,832 km² |
| 5 min | +10 min | Constant velocity | 9.93 km | 9.93 km | 81.2% | 1,845 km² |
| 5 min | +10 min | Residual resampling | 10.89 km | 8.94 km | 81.2% | 1,498 km² |
| 5 min | +10 min | Heading-aligned flow | 10.48 km | 8.59 km | 81.8% | 1,832 km² |
| 5 min | +15 min | Constant velocity | 22.87 km | 22.87 km | 68.8% | 1,845 km² |
| 5 min | +15 min | Residual resampling | 24.47 km | 19.94 km | 57.8% | 1,498 km² |
| 5 min | +15 min | Heading-aligned flow | 23.66 km | 18.91 km | 66.7% | 1,832 km² |
| 10 min | +5 min | Constant velocity | 2.29 km | 2.29 km | 100.0% | 1,845 km² |
| 10 min | +5 min | Residual resampling | 2.71 km | 2.15 km | 100.0% | 1,498 km² |
| 10 min | +5 min | Heading-aligned flow | 2.28 km | 2.19 km | 100.0% | 1,832 km² |
| 10 min | +10 min | Constant velocity | 10.74 km | 10.74 km | 81.2% | 1,845 km² |
| 10 min | +10 min | Residual resampling | 11.50 km | 9.36 km | 81.2% | 1,498 km² |
| 10 min | +10 min | Heading-aligned flow | 11.07 km | 9.16 km | 81.2% | 1,832 km² |
| 10 min | +15 min | Constant velocity | 23.75 km | 23.75 km | 68.8% | 1,845 km² |
| 10 min | +15 min | Residual resampling | 25.25 km | 20.64 km | 62.5% | 1,498 km² |
| 10 min | +15 min | Heading-aligned flow | 25.28 km | 20.62 km | 66.1% | 1,832 km² |

## New York Oceanic East–Santa Maria

| Report interval | Forecast time | Method | Position error | Energy score | Coverage | Region area |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 1 min | +5 min | Constant velocity | 1.10 km | 1.10 km | 100.0% | 1,845 km² |
| 1 min | +5 min | Residual resampling | 2.07 km | 1.89 km | 100.0% | 1,498 km² |
| 1 min | +5 min | Heading-aligned flow | 2.79 km | 2.52 km | 100.0% | 1,832 km² |
| 1 min | +10 min | Constant velocity | 8.53 km | 8.53 km | 81.2% | 1,845 km² |
| 1 min | +10 min | Residual resampling | 10.45 km | 8.60 km | 81.2% | 1,498 km² |
| 1 min | +10 min | Heading-aligned flow | 9.49 km | 7.68 km | 86.5% | 1,832 km² |
| 1 min | +15 min | Constant velocity | 20.98 km | 20.98 km | 62.5% | 1,845 km² |
| 1 min | +15 min | Residual resampling | 23.10 km | 19.09 km | 57.8% | 1,498 km² |
| 1 min | +15 min | Heading-aligned flow | 19.87 km | 16.16 km | 68.2% | 1,832 km² |
| 5 min | +5 min | Constant velocity | 1.31 km | 1.31 km | 100.0% | 1,845 km² |
| 5 min | +5 min | Residual resampling | 2.25 km | 1.93 km | 100.0% | 1,498 km² |
| 5 min | +5 min | Heading-aligned flow | 2.40 km | 2.31 km | 100.0% | 1,832 km² |
| 5 min | +10 min | Constant velocity | 8.87 km | 8.87 km | 81.2% | 1,845 km² |
| 5 min | +10 min | Residual resampling | 10.43 km | 8.77 km | 81.2% | 1,498 km² |
| 5 min | +10 min | Heading-aligned flow | 9.43 km | 7.89 km | 83.3% | 1,832 km² |
| 5 min | +15 min | Constant velocity | 21.36 km | 21.36 km | 64.1% | 1,845 km² |
| 5 min | +15 min | Residual resampling | 23.45 km | 19.26 km | 59.4% | 1,498 km² |
| 5 min | +15 min | Heading-aligned flow | 21.96 km | 18.07 km | 65.6% | 1,832 km² |
| 10 min | +5 min | Constant velocity | 1.59 km | 1.59 km | 100.0% | 1,845 km² |
| 10 min | +5 min | Residual resampling | 2.37 km | 1.94 km | 100.0% | 1,498 km² |
| 10 min | +5 min | Heading-aligned flow | 2.28 km | 2.22 km | 100.0% | 1,832 km² |
| 10 min | +10 min | Constant velocity | 9.31 km | 9.31 km | 81.2% | 1,845 km² |
| 10 min | +10 min | Residual resampling | 10.61 km | 8.78 km | 81.2% | 1,498 km² |
| 10 min | +10 min | Heading-aligned flow | 10.06 km | 8.42 km | 81.8% | 1,832 km² |
| 10 min | +15 min | Constant velocity | 21.84 km | 21.84 km | 68.8% | 1,845 km² |
| 10 min | +15 min | Residual resampling | 23.89 km | 19.62 km | 57.8% | 1,498 km² |
| 10 min | +15 min | Heading-aligned flow | 24.01 km | 19.96 km | 59.9% | 1,832 km² |

## Effect of reporting cadence

Paired changes in mean horizontal position error are relative to one-minute reporting on the same aircraft and runs. The range shows the smallest and largest profile mean change under ten-minute reporting. The full results also include energy-score and coverage deltas, weather slices, and 95% descriptive intervals from resampling whole scenario profiles. These intervals summarize variation within the scripted scenario design.

| Boundary | Forecast time | Method | Change at 5 min | Change at 10 min | 10 min profile range |
| --- | --- | --- | ---: | ---: | ---: |
| Gander–Shanwick | +5 min | Constant velocity | +0.41 km | +0.93 km | +0.83 to +1.00 km |
| Gander–Shanwick | +5 min | Residual resampling | +0.07 km | +0.57 km | -0.17 to +1.05 km |
| Gander–Shanwick | +5 min | Heading-aligned flow | -0.27 km | -0.50 km | -0.92 to +0.30 km |
| Gander–Shanwick | +10 min | Constant velocity | +0.64 km | +1.46 km | +0.23 to +2.01 km |
| Gander–Shanwick | +10 min | Residual resampling | +0.38 km | +1.00 km | -0.16 to +2.81 km |
| Gander–Shanwick | +10 min | Heading-aligned flow | +0.71 km | +1.30 km | +0.13 to +3.82 km |
| Gander–Shanwick | +15 min | Constant velocity | +0.70 km | +1.58 km | +0.27 to +3.02 km |
| Gander–Shanwick | +15 min | Residual resampling | +0.76 km | +1.54 km | -0.96 to +4.43 km |
| Gander–Shanwick | +15 min | Heading-aligned flow | +2.20 km | +3.82 km | +0.71 to +6.72 km |
| New York Oceanic East–Santa Maria | +5 min | Constant velocity | +0.21 km | +0.49 km | +0.41 to +0.55 km |
| New York Oceanic East–Santa Maria | +5 min | Residual resampling | +0.18 km | +0.30 km | -0.29 to +0.82 km |
| New York Oceanic East–Santa Maria | +5 min | Heading-aligned flow | -0.39 km | -0.51 km | -1.15 to +0.24 km |
| New York Oceanic East–Santa Maria | +10 min | Constant velocity | +0.34 km | +0.78 km | +0.13 to +1.10 km |
| New York Oceanic East–Santa Maria | +10 min | Residual resampling | -0.02 km | +0.16 km | -1.23 to +1.18 km |
| New York Oceanic East–Santa Maria | +10 min | Heading-aligned flow | -0.06 km | +0.56 km | -0.82 to +2.93 km |
| New York Oceanic East–Santa Maria | +15 min | Constant velocity | +0.38 km | +0.86 km | +0.12 to +1.65 km |
| New York Oceanic East–Santa Maria | +15 min | Residual resampling | +0.34 km | +0.79 km | -0.57 to +2.40 km |
| New York Oceanic East–Santa Maria | +15 min | Heading-aligned flow | +2.08 km | +4.14 km | -0.19 to +8.60 km |

## Reproduction

From the repository root, use the Bluebird environment for simulation and the pinned PyTorch environment for scoring and export. Copy the three saved inputs `states.npz`, `forecasts.npz`, and `source_manifest.json` to a fresh directory for a verification run. The saved-input route rebuilds the table and Unity data without running Bluebird or fitting a model.

```sh
python scripts/simulate_oceanic_twin_cadence.py <out>
python scripts/score_oceanic_twin_cadence.py <out>
python scripts/export_oceanic_twin_replay.py <out>
```

For the saved-input route add `--from-saved` to the scoring command, then run the export command. The [replay data](replay.json) use profile 0 at New York Oceanic East–Santa Maria under gusts and five-minute reporting. The real-data feasibility result is in the [independent-boundary audit](../oceanic_independent_fixed_horizon_v1/REPORT.md).
