# Selection gaps and paired comparison at three of eight cases

Run `python -m forecast_agents.selection_gaps` from the study directory. The script reads the sealed choices and released outcome panels, checks the Table 4 values and the published paired interval, and makes no model or provider calls.

## Best of all 56 triplets

For each of the 24 profiles I scored all 56 triplets with direction weights and kept the lowest loss. That triplet is picked after seeing the outcomes, so it is a reference, not a method anyone could use. Its mean loss is **0.55 m**. Allowing any of the five weightings lowers it to 0.41 m. The median direction-weighted triplet averages 12.80 m.

Rank counts how many of the 56 direction-weighted triplets beat a method on a profile, plus one. For methods that sample several triplets (uniform, rule, geometry), it is the expected rank.

| Method (first round) | Mean loss (m) | Gap to best (m) | Mean rank of 56 | Median rank | Profiles at best |
|---|---:|---:|---:|---:|---:|
| Uniform, equal | 129.02 | 128.47 | 47.2 | 49.5 | 0 |
| Frozen statistical rule | 10.52 | 9.96 | 22.4 | 24.5 | 0 |
| Single, direction | 9.20 | 8.64 | 20.5 | 23.0 | 2 |
| Team, direction | 9.74 | 9.18 | 20.8 | 22.5 | 0 |
| Selective, equal | 88.50 | 87.95 | 45.0 | 49.0 | 0 |
| Selective, direction | 10.63 | 10.08 | 21.4 | 22.5 | 0 |
| Geometric representatives | 8.17 | 7.61 | 18.0 | 17.8 | 0 |

Second round (fresh specialist proposals, same map readings):

| Method | Mean loss (m) | Gap to best (m) | Mean rank of 56 |
|---|---:|---:|---:|
| Single, direction | 10.01 | 9.46 | 21.2 |
| Team, direction | 10.63 | 10.08 | 23.9 |
| Selective, direction | 10.63 | 10.08 | 23.9 |

## Agents versus the frozen rule

Each profile contributes one paired difference (left minus right, metres). The interval resamples profiles within boundary and traffic mix (seed 1211, 10,000 draws), as in the paper. The sign test and the exact sign-flip test enumerate all outcomes under the null that the two methods are interchangeable within a profile.

| Comparison | Rounds | Mean diff. (m) | 95% interval (m) | Lower / higher | Sign test p | Sign-flip p |
|---|---|---:|---:|---:|---:|---:|
| Selective, direction − Frozen statistical rule | 1 | 0.11 | -2.63 to 3.53 | 13 / 11 | 0.839 | 0.954 |
| Team, direction − Frozen statistical rule | 1 | -0.78 | -3.91 to 2.83 | 13 / 11 | 0.839 | 0.686 |
| Single, direction − Frozen statistical rule | 1 | -1.32 | -3.87 to 1.20 | 12 / 12 | 1.000 | 0.342 |
| Geometric representatives − Frozen statistical rule | 1 | -2.35 | -4.23 to -0.36 | 16 / 8 | 0.152 | 0.042 |
| Selective, direction − Geometric representatives | 1 | 2.46 | -0.75 to 6.10 | 10 / 14 | 0.541 | 0.197 |
| Selective, direction − Frozen statistical rule | 1–2 | 0.11 | -1.71 to 2.03 | 14 / 10 | 0.541 | 0.915 |
| Team, direction − Frozen statistical rule | 1–2 | -0.33 | -2.70 to 1.96 | 13 / 11 | 0.839 | 0.806 |
| Single, direction − Frozen statistical rule | 1–2 | -0.91 | -2.46 to 0.72 | 14 / 10 | 0.541 | 0.316 |

The selective analyst and the rule differ by 0.11 m on average, but single profiles differ by a median of 3.78 m (largest 28.49 m) in either direction. The data do not separate the two methods.

## Per profile (first round)

| Profile | Mix | Best (m) | Rule (m) | Selective (m) | Selective rank | Geometry (m) |
|---|---|---:|---:|---:|---:|---:|
| budget_gander_01 | 2:2 | 0.14 | 12.45 | 0.48 | 2 | 5.90 |
| budget_gander_02 | 2:2 | 0.88 | 13.07 | 13.51 | 30 | 25.11 |
| budget_gander_03 | 2:2 | 0.00 | 6.93 | 2.81 | 13 | 1.64 |
| budget_gander_04 | 2:2 | 1.97 | 17.96 | 46.44 | 48 | 20.36 |
| budget_gander_05 | 2:2 | 0.64 | 7.67 | 4.27 | 11 | 4.26 |
| budget_gander_06 | 2:2 | 2.24 | 12.53 | 4.09 | 11 | 6.16 |
| budget_gander_07 | 2:2 | 0.10 | 10.92 | 2.52 | 8 | 10.86 |
| budget_gander_08 | 2:2 | 0.15 | 13.60 | 17.38 | 32 | 12.37 |
| budget_gander_09 | 1:3 | 0.00 | 5.87 | 6.92 | 22 | 8.67 |
| budget_gander_10 | 1:3 | 0.30 | 9.26 | 6.10 | 12 | 9.55 |
| budget_gander_11 | 3:1 | 0.32 | 9.26 | 21.22 | 34 | 5.27 |
| budget_gander_12 | 3:1 | 0.01 | 10.19 | 13.97 | 28 | 9.65 |
| budget_santa_maria_01 | 2:2 | 0.12 | 7.76 | 12.06 | 36 | 1.64 |
| budget_santa_maria_02 | 2:2 | 0.17 | 9.32 | 6.35 | 20 | 3.17 |
| budget_santa_maria_03 | 2:2 | 0.43 | 21.10 | 27.07 | 30 | 5.87 |
| budget_santa_maria_04 | 2:2 | 0.05 | 7.61 | 7.23 | 23 | 1.49 |
| budget_santa_maria_05 | 2:2 | 0.00 | 10.99 | 5.53 | 11 | 12.61 |
| budget_santa_maria_06 | 2:2 | 2.32 | 9.16 | 12.41 | 30 | 4.20 |
| budget_santa_maria_07 | 2:2 | 0.06 | 12.53 | 6.27 | 14 | 3.22 |
| budget_santa_maria_08 | 2:2 | 0.45 | 13.61 | 12.33 | 23 | 17.14 |
| budget_santa_maria_09 | 1:3 | 0.03 | 8.97 | 2.36 | 6 | 4.68 |
| budget_santa_maria_10 | 1:3 | 0.14 | 6.53 | 9.72 | 28 | 7.94 |
| budget_santa_maria_11 | 3:1 | 2.49 | 10.30 | 7.99 | 17 | 8.39 |
| budget_santa_maria_12 | 3:1 | 0.21 | 4.81 | 6.00 | 24 | 5.83 |
