# Independent audit of the 2025 forecast-center experiment

An independent reconstruction verified all six forecast arms and ten paired contrasts on the 1,286 frozen target windows. Both velocity centers and both empirical residual ensembles were reconstructed from the position archives. Both conditional flow arms were refit using independently reconstructed source labels and features with the frozen model and sampler. The largest absolute difference from the saved draws across all arms was below 5 × 10⁻¹⁰ m. The audit also reproduced the point errors, energy scores, coverage indicators, calibration radii, disk areas, source scales, UTC-day intervals and daily mean differences.

Each target window matched exactly one aircraft ICAO address across all four archived timestamps and three-dimensional positions. The 1,286 windows span 520 addresses and 74 UTC issue days. Of those addresses, 251 recur on multiple dates and 88 appear in the 2023 development or calibration set. The subset with addresses absent from both source sets contains 1,028 windows, 432 addresses and 68 days. [Matching receipt](aircraft_mapping.json)

## Sensitivity to repeated aircraft

Positive flow-minus-empirical differences mean higher errors for flow. The interaction is the three-report flow-minus-empirical difference minus the corresponding two-report difference. Each cell gives a paired mean difference and 95% percentile intervals in kilometres. One interval resamples whole aircraft. The other independently resamples both aircraft and days, weighting each observed window by the product of its two cluster counts. Both use 4,000 replicates. [Crossed bootstrap method](https://doi.org/10.1214/07-AOAS122)

| Target windows | Contrast | Score | Difference | Aircraft interval | Day and aircraft interval |
| --- | --- | --- | ---: | ---: | ---: |
| All 1,286 | Two-report flow minus empirical | Position | +0.625 | [+0.426, +0.831] | [+0.292, +0.970] |
| All 1,286 | Two-report flow minus empirical | Energy | +0.477 | [+0.334, +0.626] | [+0.243, +0.729] |
| All 1,286 | Three-report flow minus empirical | Position | −0.449 | [−0.784, −0.136] | [−1.073, +0.077] |
| All 1,286 | Three-report flow minus empirical | Energy | −0.247 | [−0.514, +0.001] | [−0.715, +0.148] |
| All 1,286 | Interaction | Position | −1.073 | [−1.384, −0.801] | [−1.648, −0.639] |
| All 1,286 | Interaction | Energy | −0.724 | [−0.960, −0.517] | [−1.175, −0.398] |
| 1,028 with addresses absent from both source sets | Two-report flow minus empirical | Position | +0.703 | [+0.479, +0.924] | [+0.340, +1.071] |
| 1,028 with addresses absent from both source sets | Two-report flow minus empirical | Energy | +0.525 | [+0.361, +0.690] | [+0.258, +0.796] |
| 1,028 with addresses absent from both source sets | Three-report flow minus empirical | Position | −0.296 | [−0.656, +0.040] | [−0.936, +0.247] |
| 1,028 with addresses absent from both source sets | Three-report flow minus empirical | Energy | −0.126 | [−0.411, +0.133] | [−0.621, +0.298] |
| 1,028 with addresses absent from both source sets | Interaction | Position | −0.999 | [−1.349, −0.704] | [−1.622, −0.543] |
| 1,028 with addresses absent from both source sets | Interaction | Energy | −0.650 | [−0.914, −0.428] | [−1.132, −0.307] |

The interaction and the two-report empirical advantage persisted for both scores across resampling schemes and on the subset with addresses absent from the source. The point estimates changed ranking at the three-report center, where the crossed intervals included zero in both cohorts. Every within-method comparison also favored the two-report center for both scores, with 95% crossed intervals above zero for three minus two reports. [All contrasts and intervals](independent_results.json)

The subset analysis uses fixed models and calibration, and it clusters archived aircraft addresses. These intervals describe sensitivity to target windows, dates and addresses within a retrospective transfer cohort. Both flow arms use the same three-report conditioning history, and every arm receives the elapsed time to the next recorded report, as specified by the frozen evaluation.

From the repository root, run `python scripts/audit_oceanic_center_factorial.py --rerun-flow` with the two checksum-pinned ADS-C archives or pass their paths via `--source-archive` and `--target-archive`. [Primary experiment](../REPORT.md)
