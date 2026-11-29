# Data and experiment artifacts

## Recorded aircraft

Sun, Junzi, Enrico Spinielli, Xavier Olive and Martin Strohmeier. *Dataset for EUROCONTROL PRC 2024 Data Challenge on Aircraft Take-off Weight Estimation*, version 2 (2025), 4TU.ResearchData. The archive is distributed under CC BY 4.0. The small trajectory subsets in this repository were filtered by the study's airport, phase and cutoff rules, interpolated to five-second intervals, converted to local east/north/altitude metres and centered on each observed cutoff. They exclude weights and callsigns. Flight-list IDs support matching and disjointness checks. [Dataset and license](https://doi.org/10.4121/8cb8484b-dbe7-4750-8b87-a5b1dbc621b4.v2) · [Data paper](https://doi.org/10.59490/joas.2025.8252)

| Cohort | Dates (2022, UTC) | Use |
| --- | --- | --- |
| Original JFK | May 3–19, May 22–26, May 29–June 2 | Train, validation and test on 6, 3 and 3 dates |
| Later JFK | June 4, 6, 8, 10 | Test, also used in prior project experiments |
| JFK region calibration | July 26, 28, 30 and August 2, 4, 6 | 175 reserved flights, fit radii |
| August holdout | August 8, 10, 12, 14, 16, 18 | Frozen JFK methods evaluated at JFK and Heathrow |
| Heathrow calibration sensitivity | Same six August dates | Reuse inspected Heathrow results to fit local radii for the sensitivity analysis |
| September test | September 1, 3, 5, 7, 9, 11 | Later JFK and Heathrow coverage and area evaluation |

## Artifact inventory

Paths below are relative to [the experiment archive](../outputs/forecast_pilot/). The [file manifest](../outputs/forecast_pilot/reproduction_inputs/manifest.json) records size and SHA-256 checks for the scoring inputs.

| Location | Contents |
| --- | --- |
| `jfk_3d_v1/` | Original coverage manifest, seed-17 recent-history checkpoint and test draws |
| `jfk_terminal_history_v1/` | Archived original and later point forecasts for the five policies and shared CV controls, four additional policy checkpoints and their validation records |
| `jfk_flowatc_benchmark_v1/` | Protocol, 12 original checkpoints and per-seed draws on the two scored cohorts |
| `occupancy_holdout_v1/` | Archived August per-flight paths and observations at JFK and Heathrow, plus the reserved JFK calibration windows |
| `occupancy_regions_v1/` | Protocol, exact frozen radii, archived September scores and source download metadata |
| `reproduction_inputs/` | Later export of cutoff-centered windows for the four JFK terminal blocks, individual results from the original frozen recent model on the calibration and September blocks, and raw Bluebird states |
| `bluebird_replay_v1/`, `bluebird_variation_v1/` | Two frozen replay fixtures and matching time, separation and full-state validation records for all 20 runs |
| `run_584141/` | Earlier 2D pilot's raw test draws, result metadata and the byte-preserved run source |
| `airspace_replay_v1/` | Existing offline browser viewer and bundled display data |

The July and September per-flight results were generated again with the archived checkpoint and sampler. The export verified input coverage and hashes and matched the archived radii plus every published September score before writing the compact files. The Bluebird export simulated every case again and required the full recorded-state hash to match. [Aircraft export](../scripts/export_reproduction_inputs.py) · [Bluebird export](../scripts/export_bluebird_states.py)

## Optional reconstruction from the raw sources

The compact run commands in the README work offline after installation. To rebuild the PRC windows, install the pinned PyArrow environment and acquire the 34 exact daily files and the flight list from [the source manifest](prc_sources.json):

```sh
python -m pip install -r requirements-raw.txt
python scripts/acquire_prc_sources.py
```

The script streams each public file and projects the six columns in the manifest to Zstandard-compressed Parquet, then checks the projected SHA-256. It processes one date at a time. The full transfer is several dozen GB, with roughly 8 GB retained in `data/private/international_surface_transfer_v1/raw/`. Availability and transfer speed depend on the host. If downloading the sources elsewhere, put the projected files in that directory and run `python scripts/acquire_prc_sources.py --verify-only`. Select individual dates with repeated `--date YYYY-MM-DD` flags. The flight list is always included. The benchmark and the policy-specific runner can use different output directories, so archived results stay available for comparisons.

```sh
mkdir -p local-results/terminal local-results/benchmark-raw local-results/holdout local-results/regions
cp outputs/forecast_pilot/jfk_flowatc_benchmark_v1/protocol.json local-results/benchmark-raw/
cp outputs/forecast_pilot/occupancy_regions_v1/protocol.json local-results/regions/
python scripts/run_jfk_terminal_history.py --out local-results/terminal
python scripts/run_jfk_flowatc_benchmark.py --out local-results/benchmark-raw
python scripts/evaluate_occupancy_holdout.py --protocol outputs/forecast_pilot/occupancy_holdout_v1/protocol.json --out local-results/holdout
python scripts/evaluate_occupancy_prediction_regions.py --stage fit --out local-results/regions
python scripts/evaluate_occupancy_prediction_regions.py --stage test --out local-results/regions
```

The region runner reads the frozen holdout artifacts when constructing its calibration and exclusion sets. Original source windows are reloaded for September forecasts. To rebuild the compact per-flight artifacts as well, run `mkdir -p local-results/compact` followed by `python scripts/export_reproduction_inputs.py "$PWD" "$PWD/local-results/compact"`. The archive hashes apply to the recorded source files and packaged artifacts. Retraining can vary across machines and CPU libraries.

## Bluebird

The original simulator checks used Bluebird DT 0.4.0 from upstream commit `d25de6ced993f0e3e1b0a9e07d3b57d9fdd38959`, Python 3.12.13, NumPy 2.5.4 and pyproj 3.7.2. The headline command uses saved simulator states. To resimulate, use a separate environment for Bluebird's PyArrow version range. The repository contains the interface and audit scripts. Upstream supplies the AGPL-3.0-or-later simulator. [Bluebird upstream commit](https://github.com/project-bluebird/BluebirdATC/tree/d25de6ced993f0e3e1b0a9e07d3b57d9fdd38959)

```sh
python3.12 -m venv .venv-bluebird
.venv-bluebird/bin/python -m pip install -r requirements-bluebird.txt
PYTHONHASHSEED=11 .venv-bluebird/bin/python scripts/audit_bluebird_replay_variation.py --out local-results/bluebird.json
```

The simulator audit checks states at 5 s intervals, with cutoffs at 300, 585 and 900 s. It checks two seeded fixtures exactly, verifies the time and distance calculations across all simulated states, and records digests of all trajectories. Upstream wheel and platform changes can differ at the last digits of geodesic calculations. A recorded forecast is evaluated against a future aircraft position. A simulator forecast is evaluated against a simulated state.
