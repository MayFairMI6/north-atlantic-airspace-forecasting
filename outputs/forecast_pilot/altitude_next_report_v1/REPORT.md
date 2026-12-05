# Pressure altitude at the next oceanic report

Holding the last recorded pressure altitude gave a mean absolute error of **75.60 ft**, compared with **167.02 ft** for extending the vertical rate from the last two reports. The paired difference was **+91.42 ft** for vertical-rate extrapolation (95% UTC issue-day bootstrap interval **+54.56 to +153.07 ft**). Holding altitude had lower mean error in all four horizon bands. Among the 58 windows where the next report changed by at least 500 ft, the methods had similar mean errors and the paired interval spanned zero.

The comparison used the same 1,286 matched windows on 74 UTC issue days as the Santa Maria–Shanwick horizontal benchmark. The archived reports span January 16 through April 23, 2025 UTC. Cohort eligibility includes the 28,500–42,000 ft pressure-altitude filter and the shared-boundary approach in the frozen protocol. This is a retrospective score at the first subsequent eligible report in the same session. Its observed elapsed time was supplied equally to both methods. Observed horizons ranged from 1 second to 29.89 minutes, with a median of 6.57 minutes. [Frozen cohort](../oceanic_confirmation_2025/cohort.json) · [Protocol](../oceanic_confirmation_2025/protocol.json) · [OpenSky archive](https://doi.org/10.5281/zenodo.15272131)

Both baselines start at the latest recorded pressure altitude. The first holds that value. The second divides the altitude change between the last two observations by their actual separation in seconds and extends the resulting vertical rate to the query time. The observed next altitude is used for scoring and for the retrospective subgroup. Predictions are unbounded, with no fitting or clipping. Errors are absolute differences in feet.

| Windows | Count | Issue days | Hold MAE (ft) | Rate MAE (ft) | Rate − hold (ft) | Paired 95% interval (ft) |
|---|---:|---:|---:|---:|---:|---:|
| All | 1,286 | 74 | 75.60 | 167.02 | +91.42 | +54.56 to +153.07 |
| Observed change ≥500 ft | 58 | 30 | 1,563.31 | 1,564.87 | +1.56 | −166.84 to +264.53 |
| Observed change <500 ft | 1,228 | 74 | 5.33 | 101.00 | +95.67 | +58.45 to +158.69 |
| At most 5 min | 526 | 48 | 32.64 | 57.16 | +24.52 | +15.23 to +34.21 |
| Over 5 through 10 min | 467 | 57 | 90.17 | 154.53 | +64.37 | +32.69 to +108.00 |
| Over 10 through 15 min | 206 | 57 | 121.36 | 253.63 | +132.27 | +80.35 to +187.96 |
| Over 15 through 30 min | 87 | 41 | 148.78 | 693.19 | +544.41 | +114.98 to +1,449.08 |

Each interval uses 4,000 bootstrap draws of the UTC issue days represented in its row. A draw resamples whole days and averages the paired error differences across the resulting windows. Aircraft can contribute on multiple issue days, so the intervals account for within-day dependence. They retain the assumption of independent date blocks.

The median error across all windows was 4.00 ft for holding altitude and 4.60 ft for extrapolation. The respective 95th-percentile errors were 108.00 ft and 1,010.90 ft. The largest extrapolation error was 28,880 ft. That window extended a rate estimated over 3.70 minutes to a query 21.74 minutes ahead, even though the next observed altitude differed from the last by 72 ft. That case illustrates how an unbounded rate can magnify a short-term altitude change over a longer report gap.

The 500 ft threshold identifies a change after the next report arrives. Its results describe those observed windows and do not identify a group a forecaster can select at issue time. This comparison concerns sparse, eligible records near one boundary, at the archived query times and within the cohort's cruise-altitude range.

Run `python scripts/score_oceanic_altitude.py` with NumPy from the repository root. The script checks the saved cohort inputs against the original manifest and writes the aggregate results, per-horizon summaries, and largest-error diagnostic. [Scoring script](../../../scripts/score_oceanic_altitude.py) · [Machine-readable results](results.json) · [Summary table CSV](altitude_summary.csv)
