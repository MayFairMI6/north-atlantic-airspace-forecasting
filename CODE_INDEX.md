# Code index

## December submission reading order

| SUBSTANTIVE | What to inspect | PROCEDURAL |
|---|---|---|
| [Fresh profiles](forecast_agents/budget_profiles.py) · [issue and outcome gates](forecast_agents/budget_inputs.py) | Rebuild the 24 simulated profiles, verify equal pre-issue tracks and require frozen choices before releasing future positions. | [Failure recovery](forecast_agents/budget_recovery.py) |
| [Agent choices](forecast_agents/budget_decisions.py) · [weights](forecast_agents/budget_estimators.py) | Trace a selection from ordered maps and proposals to direction, wind, joint and geometric weights. | [Estimator tests](forecast_agents/test_budget_estimators.py) |
| [Profile comparisons](forecast_agents/budget_evaluation.py) · [independent audit](forecast_agents/check_weighting.py) · [receipt and geometry audit](forecast_agents/budget_receipts.py) | Reconstruct signed effects, verify every live decision, and resample profiles within each site and composition. | [Scoring tests](forecast_agents/test_budget_evaluation.py) |
| [Atlantic comparison](scripts/score_oceanic_center_factorial.py) · [fit variation](scripts/atlantic_fit_variation.py) | Cross the two velocity estimates with empirical errors and conditional flow. | [Smoke test](scripts/smoke_north_atlantic.py) |
| [Training](scripts/benchmark_sfo_flow_tiny.py) · [native scoring](scripts/score_sfo_flow_tiny.py) | Block-causal attention, noise-to-future training, nested integration and horizontal errors. | [Archive acquisition](scripts/acquire_sfo_independent_adsb.py) |
| [Windows](scripts/prepare_sfo_independent_windows.py) · [matched endpoint scoring](scripts/score_sfo_matched.py) | Geofence, aircraft and date split, interpolation and scoring on identical verified positions. | [Results text](scripts/report_sfo_matched.py) |
| [Visual review](forecast_agents/mixed_panel_routing.py) · [three choices](forecast_agents/three_scenario_selection.py) | Independent proposals, exact clearance, selective advice and hidden outcome separation. | [Local concurrency](forecast_agents/concurrency.py) |
| [Triplet audit](forecast_agents/audit_three_scenarios.py) · [pair audit](forecast_agents/mixed_panel_archive_check.py) | Enumerate subsets and reconstruct panel losses. | [One-command check](scripts/check_release_studies.py) |


**SUBSTANTIVE** code implements a method, experimental control or evaluation used for a study result. **PROCEDURAL** code supports acquisition, packaging, tests or replays. The archived 2D source keeps its original bytes. A separate [annotated reading copy](docs/forecast_flow_pilot_annotated.py) explains the conditioning and integration.

| Classification | Files | Role |
| --- | --- | --- |
| SUBSTANTIVE | [forecast_jfk_3d.py](scripts/forecast_jfk_3d.py), [forecast_flow_pilot.py](scripts/forecast_flow_pilot.py), [build_prefix_eligible_jfk.py](scripts/build_prefix_eligible_jfk.py) | Cohort building, prefix-only input, chronology, CV reference, compact fit and point metrics |
| SUBSTANTIVE | [run_jfk_terminal_history.py](scripts/run_jfk_terminal_history.py), [run_jfk_random_history.py](scripts/run_jfk_random_history.py), [run_jfk_hybrid.py](scripts/run_jfk_hybrid.py) | Six-of-twelve selection, random sampling controls and frozen recent prediction |
| SUBSTANTIVE | [run_jfk_flowatc_benchmark.py](scripts/run_jfk_flowatc_benchmark.py) | Block-causal model, matched fitting and sampling, path-level evaluation |
| SUBSTANTIVE | [build_jfk_corridor_cohorts.py](scripts/build_jfk_corridor_cohorts.py), [run_jfk_corridor_forecasts.py](scripts/run_jfk_corridor_forecasts.py) | Prefix-only empirical corridor assignment, date gates, matched geometry ablation and calibrated coverage |
| SUBSTANTIVE | [check_jfk_corridor_bluebird.py](scripts/check_jfk_corridor_bluebird.py), [build_jfk_corridor_replay.py](scripts/build_jfk_corridor_replay.py) | Seeded straight and turning controls, Bluebird geometry verification and held-out forecast display checks |
| SUBSTANTIVE | [run_jfk_weather_scenarios.py](scripts/run_jfk_weather_scenarios.py) | Concurrent JFK approach and initial-climb scenarios, atmospheric disturbance inputs and paired trajectory diagnostics |
| SUBSTANTIVE | [build_atlantic_crossings.py](scripts/build_atlantic_crossings.py), [run_atlantic_crossings.py](scripts/run_atlantic_crossings.py) | Prefix-only meridian triggers, chronological en-route cohorts, wind ablation, crossing-time scoring and calibrated regions |
| SUBSTANTIVE | [atlantic_bluebird.py](scripts/atlantic_bluebird.py), [audit_atlantic_adsc.py](scripts/audit_atlantic_adsc.py) | Bluebird mean-wind baseline, concurrent synthetic crossings and oceanic report cadence |
| SUBSTANTIVE | [audit_atlantic_airspace.py](scripts/audit_atlantic_airspace.py) | Published oceanic and delegated airspace outline membership for the recorded benchmark |
| SUBSTANTIVE | [audit_gander_shanwick_crossings.py](scripts/audit_gander_shanwick_crossings.py), [run_oceanic_report_forecasts.py](scripts/run_oceanic_report_forecasts.py) | Bracketed crossing-time evaluation and conditional flow forecasts at irregular report times |
| SUBSTANTIVE | [build_nat_boundary_layers.py](scripts/build_nat_boundary_layers.py), [simulate_gander_shanwick.py](scripts/simulate_gander_shanwick.py) | Versioned oceanic and sovereignty overlays, geographic origin verification, and paired Bluebird boundary runs |
| SUBSTANTIVE | [audit_oceanic_transfer_coverage.py](scripts/audit_oceanic_transfer_coverage.py), [run_oceanic_transfer.py](scripts/run_oceanic_transfer.py) | Date-separated second-boundary screening, empirical uncertainty baseline, local and zero-shot flow comparison |
| SUBSTANTIVE | [confirm_oceanic_transfer_2025.py](scripts/confirm_oceanic_transfer_2025.py) | Frozen 2025 cohort construction, source-only calibration checks, matched forecasting metrics and interval crossing audit |
| SUBSTANTIVE | [screen_independent_oceanic_horizons.py](scripts/screen_independent_oceanic_horizons.py) | Independent-boundary geometry audit, fixed-horizon observation checks, and interval crossing counts |
| SUBSTANTIVE | [simulate_oceanic_twin_cadence.py](scripts/simulate_oceanic_twin_cadence.py), [score_oceanic_twin_cadence.py](scripts/score_oceanic_twin_cadence.py) | Paired simulator profiles, matched pre-cutoff histories, unchanged source draws and calibration, and cadence effects by profile |
| PROCEDURAL | [export_oceanic_twin_replay.py](scripts/export_oceanic_twin_replay.py), [Unity replay source](unity/NorthAtlanticReplay/Assets/Scripts) | Verification report and time-indexed geometry export, offline playback, visibility controls, and in-player checks |
| SUBSTANTIVE | [audit_jfk_occupancy.py](scripts/audit_jfk_occupancy.py), [evaluate_occupancy_holdout.py](scripts/evaluate_occupancy_holdout.py), [fit_occupancy_spread.py](scripts/fit_occupancy_spread.py), [evaluate_occupancy_prediction_regions.py](scripts/evaluate_occupancy_prediction_regions.py) | Per-cell and whole-path scoring, August transfer, frozen region calibration and September evaluation |
| SUBSTANTIVE | [replay_bluebird_tracks.py](scripts/replay_bluebird_tracks.py), [audit_bluebird_replay_variation.py](scripts/audit_bluebird_replay_variation.py) | Cutoff-only simulation forecasts, projected horizontal and pressure-altitude checks |
| SUBSTANTIVE | [results.py](flowatc/results.py), [execution.py](flowatc/execution.py) | Archive-based score verification and model execution on preserved chronological windows |
| SUBSTANTIVE | [Frozen 2D source](outputs/forecast_pilot/run_584141/code_snapshot/forecast_flow_pilot.py), [build_forecast_windows.py](scripts/build_forecast_windows.py), [audit_forecast_pilot.py](scripts/audit_forecast_pilot.py) | Earlier pilot's model and controls, original window assembly, independent causal and metric audit |
| PROCEDURAL | [acquire_prc_sources.py](scripts/acquire_prc_sources.py), [prepare_forecast_pilot.py](scripts/prepare_forecast_pilot.py), [gaivi_forecast_pilot.sbatch](scripts/gaivi_forecast_pilot.sbatch) | Data acquisition and historical cluster job launcher |
| PROCEDURAL | [fetch_atlantic_era5.py](scripts/fetch_atlantic_era5.py) | Retrieve and verify pressure-level wind subsets by archive time |
| PROCEDURAL | [export_reproduction_inputs.py](scripts/export_reproduction_inputs.py), [export_bluebird_states.py](scripts/export_bluebird_states.py), [package_airspace_replay.py](scripts/package_airspace_replay.py) | Export and archive verification |
| SUBSTANTIVE | [build_airspace_replay_data.py](scripts/build_airspace_replay_data.py), [plots.js](outputs/forecast_pilot/airspace_replay_v1/plots.js), [app.js](outputs/forecast_pilot/airspace_replay_v1/app.js) | Shared occupancy export, unit-aware plotting and outcome visibility |
| PROCEDURAL | [\_\_init\_\_.py](flowatc/__init__.py), [\_\_main\_\_.py](flowatc/__main__.py), [test_reproduction.py](tests/test_reproduction.py) | Command-line entry, rendered output and regression checks |
