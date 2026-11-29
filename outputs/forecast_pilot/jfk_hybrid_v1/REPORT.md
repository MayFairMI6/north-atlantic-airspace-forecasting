# Horizontal flow and kinematic altitude at JFK

FlowATC remains the forecasting anchor. This study reuses the project's trained 3D residual flow model and replaces only its altitude point forecast. The original 119 test flights reproduce exactly from the frozen checkpoint. The fresh test uses 162 unique flights on four previously unused EUROCONTROL source dates in June 2022, with no flight IDs shared with the original train, validation or test sets. Training, checkpoint and window eligibility stayed fixed for the primary replication. [FlowATC](https://arxiv.org/abs/2609.16528) · [EUROCONTROL data](https://ansperformance.eu/study/data-challenge/dc2024/data.html) · [Protocol and pinned archive URLs](protocol.json)

The fixed hybrid uses the mean of the original flow draws for east and north. It extrapolates altitude at a constant rate fit over six recent observations and anchored at the cutoff. A second hybrid uses the last two altitude observations. The validation-selected rule chooses an altitude method by phase using vertical ADE on the original validation flights. It selected smoothed CV for arrivals (8.82 m versus 21.29 m for flow) and flow for departures (27.14 m versus 30.54 m for two-point CV and 37.25 m for smoothed CV). The rule requires the phase to be known at inference. In this dataset phase comes from the airport origin/destination and a matching pre-cutoff motion screen.

## Results

ADE in metres across +5 to +30 seconds. CV denotes the two-point baseline. Smoothed CV uses the same horizontal extrapolation and the six-point altitude slope. The fixed hybrid uses that same altitude slope.

| Cohort | Phase | Method | Horizontal | Vertical | 3D |
|---|---|---|---:|---:|---:|
| Original | Arrivals (58) | CV | 158.43 | 16.84 | 161.16 |
| | | Smoothed CV | 158.43 | 8.58 | 159.23 |
| | | Full flow | 122.64 | 18.97 | 125.93 |
| | | Fixed hybrid | 122.64 | 8.58 | 123.45 |
| Original | Departures (61) | CV | 633.90 | 28.50 | 635.82 |
| | | Smoothed CV | 633.90 | 30.52 | 635.95 |
| | | Full flow | 233.71 | 30.39 | 238.64 |
| | | Fixed hybrid | 233.71 | 30.52 | 239.03 |
| Fresh | Arrivals (77) | CV | 147.59 | 18.41 | 150.91 |
| | | Smoothed CV | 147.59 | 12.45 | 149.32 |
| | | Full flow | 114.55 | 20.84 | 118.45 |
| | | Fixed hybrid | 114.55 | 12.45 | 116.43 |
| Fresh | Departures (85) | CV | 496.60 | 34.16 | 501.34 |
| | | Smoothed CV | 496.60 | 45.43 | 504.24 |
| | | Full flow | 267.19 | 30.16 | 271.31 |
| | | Fixed hybrid | 267.19 | 45.43 | 276.74 |

The fixed hybrid beats both CV controls in 3D ADE for both phases and cohorts. On fresh arrivals it improves on full flow by 2.02 m (paired flight-bootstrap 95% interval for the improvement 0.86–3.09 m), with improvement on all four fresh source days and at +5, +15 and +30 s. On fresh departures it raises 3D ADE by 5.42 m (2.88–8.23 m), worsening on all four source days. The penalty grows from effectively zero at +5 s to 11.72 m at +30 s. The two-point-altitude hybrid yields 272.59 m departure 3D ADE on fresh dates. The validation-selected rule has 116.43 m arrival and 271.31 m departure 3D ADE on fresh dates. Its pooled 3D ADE is 197.70 m versus 198.66 m for full flow and 200.54 m for the fixed hybrid.

## Implementation follow-up

The frozen trigger called for a dedicated horizontal-output flow model if the fixed hybrid improved fresh 3D ADE in either phase. The exploratory model uses full observed position conditioning, 12 horizontal residual outputs, the same 1,500 training steps and the original validation split. Its 22,924 parameters compare with 24,466 in the joint model. It uses smoothed CV for altitude. On fresh arrivals it improves 3D ADE to 106.59 m versus 116.43 m for the fixed hybrid, an improvement of 9.84 m (1.17–19.08 m), with gains on three of four source days. Fresh departure error rises to 299.25 m versus 276.74 m. This model was evaluated after the replication triggered it and uses one seed. Its two-axis objective and output size also differ.

The replay verified axis replacement, the frozen rule, disjoint flight IDs, and all headline scores from saved arrays. Confidence intervals resample flights. Per-day results group by archive source date because some cutoff timestamps fall on the next UTC calendar day. The study covers one airport, one archive and one seed per learned model.

## Remaining experiments

1. Replicate the dedicated horizontal model and the validation-selected altitude rule across training seeds and a third JFK date block. Freeze dates and checkpoints before scoring. Advance the dedicated model for arrivals only if its 3D gain repeats across seeds and days. Retain joint flow for departures as the comparison.
2. Check where constant-rate altitude fails, using pre-cutoff vertical-rate variability and levelling tendency. Compare a causal vertical gate or regularized acceleration baseline with the phase rule. Advance a gate only after validation selection and an untouched-date test shows a gain over the phase rule.
3. Check airport-labeled terminal coverage for Heathrow and Schiphol in the same archive. If coverage supports both phases across independent dates, test the frozen JFK model and altitude rule against CV and local full flow before any airport adaptation. Report by phase, airport and horizon. If zero-shot gains weaken, test local adaptation on a separate support period.

[Results with paired intervals, date and horizon breakdowns](results.json) · [Experiment code](../../../scripts/run_jfk_hybrid.py)
