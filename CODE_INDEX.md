# Code index

**SUBSTANTIVE** code implements a method, experimental control or evaluation used for a study result. **PROCEDURAL** code supports acquisition, packaging, tests or replays. The archived 2D source keeps its original bytes. A separate [annotated reading copy](docs/forecast_flow_pilot_annotated.py) explains the conditioning and integration.

| Classification | Files | Role |
| --- | --- | --- |
| SUBSTANTIVE | [forecast_jfk_3d.py](scripts/forecast_jfk_3d.py), [forecast_flow_pilot.py](scripts/forecast_flow_pilot.py), [build_prefix_eligible_jfk.py](scripts/build_prefix_eligible_jfk.py) | Cohort building, prefix-only input, chronology, CV reference, compact fit and point metrics |
| SUBSTANTIVE | [run_jfk_terminal_history.py](scripts/run_jfk_terminal_history.py), [run_jfk_random_history.py](scripts/run_jfk_random_history.py), [run_jfk_hybrid.py](scripts/run_jfk_hybrid.py) | Six-of-twelve selection, random sampling controls and frozen recent prediction |
| SUBSTANTIVE | [run_jfk_flowatc_benchmark.py](scripts/run_jfk_flowatc_benchmark.py) | Block-causal model, matched fitting and sampling, path-level evaluation |
| SUBSTANTIVE | [audit_jfk_occupancy.py](scripts/audit_jfk_occupancy.py), [evaluate_occupancy_holdout.py](scripts/evaluate_occupancy_holdout.py), [fit_occupancy_spread.py](scripts/fit_occupancy_spread.py), [evaluate_occupancy_prediction_regions.py](scripts/evaluate_occupancy_prediction_regions.py) | Per-cell and whole-path scoring, August transfer, frozen region calibration and September evaluation |
| SUBSTANTIVE | [replay_bluebird_tracks.py](scripts/replay_bluebird_tracks.py), [audit_bluebird_replay_variation.py](scripts/audit_bluebird_replay_variation.py) | Cutoff-only simulation forecasts, projected horizontal and pressure-altitude checks |
| SUBSTANTIVE | [results.py](flowatc/results.py), [execution.py](flowatc/execution.py) | Archive-based score verification and model execution on preserved chronological windows |
| SUBSTANTIVE | [Frozen 2D source](outputs/forecast_pilot/run_584141/code_snapshot/forecast_flow_pilot.py), [build_forecast_windows.py](scripts/build_forecast_windows.py), [audit_forecast_pilot.py](scripts/audit_forecast_pilot.py) | Earlier pilot's model and controls, original window assembly, independent causal and metric audit |
| PROCEDURAL | [acquire_prc_sources.py](scripts/acquire_prc_sources.py), [prepare_forecast_pilot.py](scripts/prepare_forecast_pilot.py), [gaivi_forecast_pilot.sbatch](scripts/gaivi_forecast_pilot.sbatch) | Data acquisition and historical cluster job launcher |
| PROCEDURAL | [export_reproduction_inputs.py](scripts/export_reproduction_inputs.py), [export_bluebird_states.py](scripts/export_bluebird_states.py), [package_airspace_replay.py](scripts/package_airspace_replay.py) | Export and archive verification |
| SUBSTANTIVE | [build_airspace_replay_data.py](scripts/build_airspace_replay_data.py), [plots.js](outputs/forecast_pilot/airspace_replay_v1/plots.js), [app.js](outputs/forecast_pilot/airspace_replay_v1/app.js) | Shared occupancy export, unit-aware plotting and outcome visibility |
| PROCEDURAL | [\_\_init\_\_.py](flowatc/__init__.py), [\_\_main\_\_.py](flowatc/__main__.py), [test_reproduction.py](tests/test_reproduction.py) | Command-line entry, rendered output and regression checks |
