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

Use the directory prepared by `prepare_study.py` to run individual files. Research scripts there retain the paths expected by imports, archived commands and data manifests. The [source map](source_paths.json) lists each file on this branch and its execution path. The helper starts from the verified study revision and carries over edits you have made to those files. Historical experiments and the complete evidence archive are on the [study branch](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/tree/submission/atlantic-weighting-2026-12-11).

The research copies name the numerical choices near the top of each module. To reproduce an existing hash-verified experiment, use `prepare_study.py --archived`.
