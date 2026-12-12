# Wind information on matched North Atlantic crossings

The same four aircraft, reporting histories, routes and gust seeds were used in both truth branches of each of the 32 archived Bluebird runs. At minute 20 the horizontal background wind either stayed at (18, −4) m/s or reversed to (−18, 4) m/s. Positions are scored ten minutes later. These are 128 paired simulated aircraft cases in 16 boundary–profile groups, not 128 independent wind events.

The synthetic warning announces (−9, 2) m/s at issue. With no warning the issued wind remains (18, −4). The kinematic update shifts each frozen track forecast by the change in expected wind integrated over 600 seconds, or (−16.2, +3.6) km on warning. The baseline extrapolation already includes ground motion under the original wind. The model weights, simulator wind used for its internal forecasts, and pre-issue aircraft positions are fixed. The post-issue reversal changes the wind actually applied to aircraft dynamics.

| Actual wind / issued signal | Flow: persistence → issued (km) | Constant velocity: persistence → issued (km) | Wind-vector error: persistence → issued (m/s) |
|---|---:|---:|---:|
| Unchanged / quiet | 9.95 → 9.95 | 9.40 → 9.40 | 0.17 → 0.17 |
| Unchanged / warning | 9.95 → 21.66 | 9.40 → 21.56 | 0.17 → 27.70 |
| Reversal / quiet | 24.76 → 24.76 | 24.66 → 24.66 | 36.84 → 36.84 |
| Reversal / warning | 24.76 → 12.81 | 24.66 → 12.56 | 36.84 → 9.18 |

Each cell is evaluated on all paired cases. For the registered illustrative mixture (equal reversal prevalence, 75% sensitivity and 75% specificity), ten-minute flow error fell from 17.36 to 14.34 km. The paired reduction was 3.017 km (95% interval 2.805–3.187, resampling the eight profiles per boundary). Constant velocity fell from 17.03 to 14.01 km. The issued wind-vector error averaged 11.57 m/s versus 18.50 m/s for persistence. The flow endpoint reduction was 2.34 km eastbound and 3.69 km westbound.

The corresponding flow error changes at 50%, 75% and 100% symmetric warning accuracy were −0.060, −3.017 and −5.974 km. The flow break-even was 49.49% for this fixed reversal size and equal prevalence (constant velocity: 50.12%). A warning's accuracy and magnitude were imposed in this controlled experiment. The small differences between methods do not establish a flow-specific benefit. The wind-error scores describe the simulated ten-minute mean wind; they provide no estimate of operational meteorological skill.

**Verification.** The full baseline paths, all 601 issue-inclusive frames, and gust realizations passed byte checks. Every reversal had diverged horizontally on the first update following issue. An independent scorer reconstructed all four cells, primary profile intervals, directions, boundaries, wind regimes and break-even statistics. Computing point error on the WGS84 ellipsoid gave reductions of 3.031 km for flow and 3.032 km for constant velocity.

From the study root, use `python scripts/score_wind_pairs.py` for the full results, `python tests/test_wind_pairs.py` for the scoring fixtures, and `python scripts/audit_wind_pairs.py` for independent verification. To regenerate targets use `"$BLUEBIRD_PYTHON" scripts/simulate_wind_reversals.py` in the environment pinned by requirements-bluebird.txt.

[Registered protocol](protocol.json) · [Simulation receipt](simulation_receipt.json) · [Detailed scores](results.json) · [Independent audit](audit.json) · [Weather-conditioned trajectory prediction, Hodgkin et al.](https://arxiv.org/abs/2601.03152)
