# Direction-weighted scenario selection in the North Atlantic

The holdout comprised 24 fresh Bluebird simulation profiles at the Gander–Shanwick and New York Oceanic East–Santa Maria boundaries. Each boundary contributed eight profiles with a 2:2 eastbound-to-westbound aircraft ratio and two profiles each with 3:1 and 1:3 ratios. Each aircraft contributed a steady-wind and a gust case to its eight-case panel. The simulator used report clocks from recorded development histories.

The target for each profile was the mean of the eight signed flow interactions. Each interaction subtracted the straight-flight long-minus-short report-gap error from the corresponding long-minus-short error during a turn. Forecast errors and selection loss use horizontal distances. Selection loss is the absolute gap between the subset estimate and the eight-case mean, in metres.

The choice freeze contains 432 decisions across 2 complete rounds for the single agent, specialist team and selective Astra arms. The specialist team received the independent proposals and Luna map reading. On routed profiles the selective analyst also received Astra's independent map reading. On unrouted profiles it reused the team selection. Routing, visual readings and issue evidence stayed fixed across scenario budgets and decision rounds.

## Primary comparison

For the selective arm's first-round three-case selections, direction weighting yielded a mean error of 10.63 m. Equal weighting of the same selections yielded 88.50 m. The paired difference was -77.87 [-82.98, -72.12] m. Across 24 profiles, direction weighting reduced error on 24, increased it on 0 and tied on 0.

Averaging two rounds within each profile gave 10.63 m with direction weighting and 88.03 m with equal weighting. The paired difference was -77.40 [-82.12, -72.00] m. Round two on its own yielded -76.93 [-82.29, -71.03] m.

Bracketed values are 95% percentile intervals from 10,000 paired profile resamples with seed 1211. Each draw preserved the profile count within each boundary and within its balanced and asymmetric roster groups. Weighted-minus-equal and all other paired contrasts favor the first condition when negative. Secondary and subgroup intervals are descriptive and use the same bootstrap procedure.

| Boundary or roster group | Profiles | Round one difference [95% interval] (m) | Both rounds (m) |
|---|---:|---:|---:|
| Gander–Shanwick | 12 | -88.13 [-96.64, -77.87] | -87.08 [-94.66, -77.32] |
| New York Oceanic East–Santa Maria | 12 | -67.62 [-73.05, -62.29] | -67.73 [-72.69, -62.86] |
| 2:2 | 16 | -95.88 [-101.32, -89.56] | -94.29 [-99.60, -87.61] |
| 3:1 | 4 | -38.28 [-53.87, -22.69] | -42.43 [-53.89, -30.98] |
| 1:3 | 4 | -45.44 [-50.62, -40.27] | -44.82 [-45.00, -44.63] |
| Balanced | 16 | -95.88 [-101.32, -89.56] | -94.29 [-99.60, -87.61] |
| Asymmetric | 8 | -41.86 [-51.23, -29.58] | -43.63 [-51.12, -33.76] |

## Frozen controls and advisory effect

The comparator at each budget was selected on previously scored development panels. The table compares that frozen issue-time comparator with the selective arm's direction-weighted choices. The routed-only rows compare the selective and specialist team responses on the profiles eligible for Astra review. These rows include the variability of the final analyst's response.

| k | Paired comparison | Profiles | Round one difference [95% interval] (m) | Both rounds (m) |
|---:|---|---:|---:|---:|
| 2 | Selective direction minus Direction balanced, equal weights | 24 | -36.17 [-50.69, -12.55] | -33.42 [-49.75, -9.01] |
| 2 | Team minus single, equal weights | 24 | -92.04 [-144.69, -40.01] | -71.73 [-113.24, -33.69] |
| 2 | Selective minus team, equal weights | 24 | +0.11 [+0.00, +0.31] | +5.43 [+0.00, +16.19] |
| 2 | Selective minus team, routed only, equal weights | 4 | +0.66 [+0.00, +1.83] | +32.59 [+32.27, +33.18] |
| 2 | Team minus single, direction weights | 24 | -105.52 [-163.90, -49.99] | -84.62 [-137.77, -37.16] |
| 2 | Selective minus team, direction weights | 24 | +0.11 [+0.00, +0.31] | +5.43 [+0.00, +16.19] |
| 2 | Selective minus team, routed only, direction weights | 4 | +0.66 [+0.00, +1.83] | +32.59 [+32.27, +33.18] |
| 3 | Selective direction minus Direction balanced, direction weights | 24 | +0.11 [-2.63, +3.53] | +0.11 [-1.71, +2.03] |
| 3 | Team minus single, equal weights | 24 | -3.03 [-7.84, +2.07] | -3.65 [-7.30, -0.10] |
| 3 | Selective minus team, equal weights | 24 | +1.45 [+0.00, +3.92] | +0.72 [+0.00, +1.96] |
| 3 | Selective minus team, routed only, equal weights | 4 | +8.67 [+7.41, +11.19] | +4.34 [+3.71, +5.59] |
| 3 | Team minus single, direction weights | 24 | +0.54 [-4.28, +5.88] | +0.58 [-1.52, +2.57] |
| 3 | Selective minus team, direction weights | 24 | +0.89 [-0.36, +3.21] | +0.45 [-0.18, +1.61] |
| 3 | Selective minus team, routed only, direction weights | 4 | +5.34 [+3.19, +6.42] | +2.67 [+1.60, +3.21] |
| 4 | Selective direction minus Direction balanced, equal weights | 24 | +1.59 [-0.48, +3.72] | +0.93 [-0.55, +2.34] |
| 4 | Team minus single, equal weights | 24 | +2.00 [+0.36, +3.85] | -9.16 [-19.09, -0.30] |
| 4 | Selective minus team, equal weights | 24 | -0.09 [-0.28, +0.00] | +0.01 [-0.14, +0.16] |
| 4 | Selective minus team, routed only, equal weights | 4 | -0.55 [-1.66, +0.00] | +0.05 [-0.83, +0.97] |
| 4 | Team minus single, direction weights | 24 | +1.67 [+0.29, +3.20] | +0.49 [-0.82, +1.86] |
| 4 | Selective minus team, direction weights | 24 | -0.09 [-0.28, +0.00] | +0.01 [-0.14, +0.16] |
| 4 | Selective minus team, routed only, direction weights | 4 | -0.55 [-1.66, +0.00] | +0.05 [-0.83, +0.97] |

Direction, wind and joint calibration use the panel's known composition. Where exact calibration is infeasible on the selected subset, the estimator uses direction weights if feasible and equal weights otherwise. Geometry weights use issue-time nearest representatives. Counts of every applied fallback are available per frozen decision and per enumerated control set.

## Budget and selection stability

| k | Arm | Equal loss (m) | Direction loss (m) | Wind loss (m) | Joint loss (m) | Geometry loss (m) | Both headings | Both winds | Direction fallback | Exact repeat matches |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | Single agent | 139.63 | 107.74 | 139.63 | 107.74 | 107.74 | 34/48 | 44/48 | 14/48 | 3/24 |
| 2 | Specialist team | 67.89 | 23.12 | 67.89 | 23.12 | 23.12 | 46/48 | 48/48 | 2/48 | 10/24 |
| 2 | Selective Astra | 73.32 | 28.56 | 73.32 | 28.56 | 28.56 | 45/48 | 48/48 | 3/48 | 10/24 |
| 3 | Single agent | 90.96 | 9.60 | 103.56 | 11.91 | 9.72 | 48/48 | 46/48 | 0/48 | 5/24 |
| 3 | Specialist team | 87.31 | 10.18 | 108.77 | 11.34 | 10.11 | 48/48 | 48/48 | 0/48 | 5/24 |
| 3 | Selective Astra | 88.03 | 10.63 | 109.53 | 12.00 | 10.55 | 48/48 | 48/48 | 0/48 | 4/24 |
| 4 | Single agent | 20.71 | 8.03 | 20.71 | 8.04 | 8.72 | 48/48 | 48/48 | 0/48 | 12/24 |
| 4 | Specialist team | 11.55 | 8.52 | 11.55 | 8.52 | 8.76 | 48/48 | 48/48 | 0/48 | 12/24 |
| 4 | Selective Astra | 11.55 | 8.53 | 11.55 | 8.53 | 8.88 | 48/48 | 48/48 | 0/48 | 10/24 |

Across three-case selective decisions, the selected slots included 70 eastbound, 74 westbound, 71 steady-wind and 73 gust cases.

Mean losses average both rounds within profile. Exact repeat matches count identical candidate sets regardless of the order returned. The results also give mean repeat Jaccard overlap and absolute repeat loss changes.

The following paired effects measure the selective arm's change when adding a scenario, with each budget chosen independently.

| Budget change | Estimator | Round one difference [95% interval] (m) | Both rounds (m) |
|---|---|---:|---:|
| 3 minus 2 scenarios | Equal | +14.96 [-6.99, +30.06] | +14.71 [-8.30, +29.27] |
| 3 minus 2 scenarios | Direction | -15.18 [-38.32, -0.72] | -17.93 [-43.03, -1.68] |
| 4 minus 3 scenarios | Equal | -73.26 [-84.50, -59.43] | -76.48 [-82.90, -69.42] |
| 4 minus 3 scenarios | Direction | -1.44 [-5.95, +2.14] | -2.10 [-4.46, +0.24] |

| k | Routed profiles | Routed choices changed | Unrouted choices changed | Uniform equal loss (m) | Equal-weight hindsight (m) |
|---:|---:|---:|---:|---:|---:|
| 2 | 4/24 | 3/8 | 0/40 | 153.19 | 45.63 |
| 3 | 4/24 | 2/8 | 0/40 | 129.02 | 66.97 |
| 4 | 4/24 | 2/8 | 0/40 | 81.43 | 1.11 |

Uniform loss integrates all candidate sets at the given budget. Hindsight chooses the equal-weight set with the smallest realized loss after observing all eight outcomes. The results contain all 25 control selector–estimator combinations at each budget, candidate counts by heading and wind regime, and paired budget changes for every arm.

## Large errors and weighting harms

Largest errors below refer to the selective arm's three-case direction estimates. The profile means use all sealed rounds. The change column compares direction and equal estimates of the same sets.

| Profile | Eastbound:westbound | Direction loss (m) | Direction minus equal (m) |
|---|---:|---:|---:|
| budget_gander_04 | 2:2 | 31.05 | -104.69 |
| budget_gander_08 | 2:2 | 19.97 | -70.17 |
| budget_santa_maria_08 | 2:2 | 17.62 | -86.91 |
| budget_gander_11 | 3:1 | 15.86 | -19.57 |
| budget_santa_maria_03 | 2:2 | 14.23 | -99.33 |

Direction calibration was infeasible in 0/48 selective triple choices. The results identify those selections and retain the individual case interactions, weighted estimates and panel means.

The experiment measures the accuracy of a subset estimate within these fixed simulated panels and a fixed model and reporting setup. The small asymmetric subgroups and shared map readings limit what the repeat analyses establish.

The frozen call ledger records 628 provider calls at an estimated $1.4551 USD.

With Python 3.12 and NumPy installed, run `python -m forecast_agents.budget_evaluation` from the repository root to regenerate the score and report offline.

[Study protocol](protocol.json) · [Estimator protocol](estimator_protocol.json) · [Choice freeze](frozen_choices.json) · [Outcome release](outcome_manifest.json) · [Results](results.json)


## Exact finite-menu controls

The five- and six-case budgets use statistical controls only. Every value below averages absolute loss over eligible sets before averaging profiles. The geometry selector uses nearest-representative weights.

| Cases | All sets | Uniform (m) | Direction-balanced, equal (m) | Direction-balanced, weighted (m) | Geometry (m) |
|---:|---:|---:|---:|---:|---:|
| 2 | 28 | 153.19 | 61.98 | 40.41 | 62.16 |
| 3 | 56 | 129.02 | 88.68 | 10.52 | 8.17 |
| 4 | 70 | 81.43 | 7.60 | 7.60 | 7.71 |
| 5 | 56 | 77.41 | 53.21 | 6.07 | 4.96 |
| 6 | 28 | 51.06 | 20.66 | 4.41 | 3.44 |

[Geometry derivations](../../../docs/SCENARIO_GEOMETRY.md) · [Usage and timing](decision_audit.json)
