# North Atlantic study completion ledger

Status checked December 5, 2026. The published study is [release/north-atlantic-2026-12-05 at 2407e5b](https://github.com/MayFairMI6/aircraft-video-context-compaction/tree/2407e5bc2511c360e53681a9274ec60bf4df7962). The earlier November release records a different edition.

## Open for submission

| Item | Evidence and closing action |
|---|---|
| Grader access | The repository is private. The authenticated owner can open it. On December 5 GitHub listed only the owner as a collaborator. Verify the designated grader can read the release. If repository access cannot be arranged, use the permitted full repository archive. The manuscript source ZIP is a separate evidence package. |
| Canvas submission and receipt | The ledger has no recorded Canvas receipt. Submit the [report PDF](https://github.com/MayFairMI6/aircraft-video-context-compaction/blob/2407e5bc2511c360e53681a9274ec60bf4df7962/report/north_atlantic/Venkatesan_report.pdf) and the [verified release link](https://github.com/MayFairMI6/aircraft-video-context-compaction/tree/release/north-atlantic-2026-12-05), or the permitted archive, by **Friday, December 11, 2026 at 11:59 p.m. Eastern**. Retain the confirmation with the release commit. |

## Complete

| Item | Evidence |
|---|---|
| Implementation and baseline | [MODEL TRAINING reading copy](code_reading/SUBSTANTIVE_training_atlantic_flow.py) and [frozen training source](../scripts/run_oceanic_report_forecasts.py#L40). The compact network was trained on source data. Velocity and historical residual resampling are the controls. |
| Recorded results and failure analysis | [Matched velocity/residual factorial](../outputs/forecast_pilot/oceanic_center_factorial_v1/REPORT.md) and [independent audit](../outputs/forecast_pilot/oceanic_center_factorial_v1/audit/REPORT.md). The original and crossed methods were checked on 1,286 windows and for sensitivity to repeated dates and aircraft. |
| Agent and map experiments | [Verified-memory comparison](../outputs/forecast_pilot/atlantic_experience_ablation_v1/REPORT.md), [map reading](../outputs/forecast_pilot/atlantic_visual_reading_v1/REPORT.md) and [consultation decisions](../outputs/forecast_pilot/atlantic_visual_decisions_v1/scoring/REPORT.md). Both authorized replacement requests completed; their two interrupted originals have unknown billing status. That uncertainty affects cost accounting only. |
| Report and release | [Paper](../report/north_atlantic/Venkatesan_report.pdf), [source and supporting files](../report/north_atlantic/Venkatesan_report.zip), external references, contribution table and AI declaration. Six body pages plus one references/disclosure page. The source ZIP was rebuilt and the visual audit was verified offline. |
| Fresh install and headline reproduction | A fresh GitHub checkout of commit 2407e5b and a new Apple Silicon Python 3.12.13 environment installed the pinned requirements and passed the dependency check and smoke test. All five files from the full factorial scorer matched their release copies byte for byte. |

## Open research questions

- **Human decision benefit.** Test whether researchers choose more representative scenarios or make decisions faster with advice. Compare a map alone, a direction- and wind-balanced rule, and the same interface with specialist advice. Log acceptance, override, time and paired selection loss on held-out profiles.
- **Spatial advice.** Compare advisor performance with and without a deterministic region–boundary intersection check **before** commitment. Include cases in which the analyst can plausibly skip advice. The existing study checked claims after decisions and every optional turn consulted.
- **Independent fixed-horizon forecasts.** Obtain a denser, time-aligned position source at a boundary sharing neither source authority. The [completed feasibility screen](../outputs/forecast_pilot/oceanic_center_factorial_v1/fixed_horizon_status.md) still has only 10 eligible ten-minute windows at New York Oceanic East–Santa Maria and zero at Reykjavik–Bodø against the 50-window minimum.
- **Conditional benchmark claims.** Reproducing a published Bay Area FlowATC table row would require its exact data/preprocessing and a matching model evaluation. A calibrated boundary-crossing probability claim would require independent timed outcomes including both crossings and noncrossings. Controller handoffs and conflict risk would require their own labels and evaluation.
- **Exploratory backlog.** A local scenario ranker, optimized specialist prompts, further fine-tuning or GPU scaling on GAIVI are possible extensions after collecting independent training profiles. Earlier airport, video/dialogue-memory and aligned-footage work belongs to its own scope. None of those lines is required to submit the current report.
