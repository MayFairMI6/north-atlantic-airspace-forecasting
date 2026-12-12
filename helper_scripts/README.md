# Helper scripts

The [research code](../README.md#research-code) implements the forecasts, geometry and scenario-selection experiment. This directory collects the tools used to acquire inputs, run checks and package the evidence.

| Task | Entry points |
|---|---|
| Prepare a runnable checkout | [Prepare study](prepare_study.py) |
| Check installation and reported results | [Smoke test](scripts/smoke_north_atlantic.py) · [Study checks](scripts/check_release_studies.py) |
| Fetch recorded inputs | [Bay Area ADS-B](scripts/acquire_sfo_independent_adsb.py) · [Atlantic winds](scripts/fetch_atlantic_era5.py) |
| Replay agent calls and manage concurrency | [SDK transport](forecast_agents/visual_sdk.py) · [Concurrency limit](forecast_agents/concurrency.py) · [Failure recovery](forecast_agents/budget_recovery.py) |
| Export simulator data and build reports | [Bluebird state export](scripts/export_bluebird_states.py) · [Atlantic replay export](scripts/export_oceanic_twin_replay.py) · [Bay Area report](scripts/report_sfo_anchor.py) |
| Inspect tests | [Estimator tests](forecast_agents/test_budget_estimators.py) · [Evaluation tests](forecast_agents/test_budget_evaluation.py) · [Map geometry tests](forecast_agents/test_geometry_router.py) |

For the submitted results, run the commands in the [root README](../README.md#run-it) from [study/](study/). That directory preserves the original imports, configuration, data and hashes. To try a changed source file, run `prepare_study.py` with a new destination. It copies the bundled study and applies the source files listed in the [source map](source_paths.json). Use `--archived` for byte-for-byte reproduction, or the default for experiments with the named constants. A replay that checks the original source hashes belongs in the archived copy. Both paths work from the ZIP without GitHub access.

[Full reproduction guide](study/docs/REPRODUCING.md) · [Data provenance](study/docs/data.md) · [LaTeX source](study/report/north_atlantic/Venkatesan_report.tex)

For the paired wind-information test, see [the scorer](../forecasting/score_wind_pairs.py), [target generation](study/scripts/simulate_wind_reversals.py), and [the independent audit](study/scripts/audit_wind_pairs.py). The current manuscript is available as [a PDF](../Venkatesan_report.pdf) and [LaTeX](study/report/north_atlantic/Venkatesan_report.tex). ZIPs are from the previous edition.
