# FlowATC’s Bay Area benchmark and an independent May evaluation

The May evaluation includes 56,478 held-out windows across 907 distinct aircraft and 4 dates. Each forecast uses 43 observations and predicts 43 future reports. The median final lead is 158.94 seconds. The published April evaluation used 63,016 held-out windows.

| Forecast | Published April mean path error (m) | Published April final error (m) | Independent May mean path error (m) | Independent May final error (m) |
|---|---:|---:|---:|---:|
| Constant velocity | 1,343.6 | 3,480.2 | 2,562.2 | 6,674.1 |
| Flow Tiny, 1 draw | 1,313.5 | 3,147.7 | 9,965.3 | 15,308.2 |
| Flow Tiny, 5 draws | 614.5 | 1,302.7 | 5,289.3 | 7,525.8 |
| Flow Tiny, 20 draws | 390.5 | 686.1 | 3,489.5 | 4,113.0 |

Each future draw is a complete path. At five and twenty draws, the retrospectively closest path determines each metric, and the path minimizing mean error may differ from the one minimizing final error. Constant velocity uses the last reported velocity and actual elapsed time. Compare methods within each pair of columns. The April and May cohorts differ in cadence, airborne eligibility, splits, and model training budget. The authors’ original April inputs and weights remain unavailable for exact verification.

[Published Table 3](https://arxiv.org/html/2609.16528v1) · [Independent training budget](protocol.md) · [Test dates and grouped uncertainty](native_time_scoring/all_heldout_results.json) · [Constant-velocity cross-check](constant_velocity_audit.json) · [Separate fixed two-minute endpoint experiment](../sfo_matched_v1/REPORT.md)
