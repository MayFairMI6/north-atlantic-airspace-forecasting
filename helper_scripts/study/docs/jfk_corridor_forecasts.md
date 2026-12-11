# JFK corridor forecasts

The forecast starts at the last measured position. Each arm has access to the six most recent positions at five-second intervals and predicts six more positions through 30 seconds. The deterministic baselines extrapolate from the latest pair. The two flow arms have the same 24,850 parameters, initial weights, training draws, sampling noise and two-point constant-velocity reference. The track-only arm receives zeros in the same three input slots that carry progress, signed cross-track offset and heading error for the corridor arm.

The deterministic corridor arm projects the two most recent horizontal positions onto the frozen empirical centerline and continues at their signed arc-length rate. It applies the resulting displacement to the last measured position. The corridor assignment and centerline are fixed cohort inputs. The centerline continuation uses development tracks. Every inference uses only the available observations and that static map prior.

Run from the repository root after installing `requirements.txt`. The committed cohort arrays let this command run independently of the original track archive. To regenerate the arrays, install `requirements-raw.txt` and run `python scripts/build_jfk_corridor_cohorts.py --stage test` with the projected daily archives and flight roster in `data/private/international_surface_transfer_v1/raw`. The [cohort manifest](../outputs/forecast_pilot/jfk_corridor_twin_v1/cohort_manifest.json) specifies the source filenames and checksums.

```sh
python scripts/run_jfk_corridor_forecasts.py
```

The runner reads and verifies the cohort archives and geometry in `outputs/forecast_pilot/jfk_corridor_twin_v1`. It restricts every split to corridors that pass all manifest gates. `forecast_protocol.json` fixes the model and scoring settings. `forecast_results.json` records archive hashes, split counts, model fits and scores per seed and corridor. The equal-corridor score averages the corridor means with one vote per corridor.

Point forecasts use the arithmetic mean of the draws. Horizontal ADE averages displacement across all six horizons, and FDE uses the 30-second displacement. Whole-path energy uses the Euclidean norm over the 12 horizontal coordinates. At each horizon the 80% disk radius uses the calibration-flight displacement at rank `ceil(0.8 × (n + 1))`, with a separate radius for each arm and seed. Test coverage measures the fraction of measured positions inside the disks at each horizon. Disk area is in square metres.

Leave-one-corridor-out runs when at least three corridors pass their gates. Each fold excludes the held-out corridor's flights from the model fit and disk calibration. Fixed geometry for that corridor still incorporates its development tracks. Each fold scores only the held-out corridor's test flights.

## Forecast file

`test_forecasts.npz` keeps the scored rows in cohort order. A leave-one-corridor-out fold uses the same layout in `test_forecasts_loo_<corridor>.npz`.

| Array | Shape and meaning |
| --- | --- |
| `track`, `date`, `phase`, `corridor`, `cutoff` | One value per flight. Dates identify UTC source partitions. Cutoffs are Unix seconds and can fall on the following UTC calendar day. |
| `origin_m` | `(flights, 3)` absolute east, north and barometric altitude in metres. East and north are relative to the airport reference point in the cohort geometry. |
| `history`, `truth` | `(flights, 6, 3)` observations and outcomes in metres relative to the cutoff position. |
| `history_times_s`, `horizons_s` | Six observation or prediction times in seconds relative to the cutoff. |
| `training_seeds` | Seed order for the learned arrays. |
| `constant_velocity`, `along_corridor` | `(1, flights, 1, 6, 3)` deterministic offsets in metres from the cutoff. |
| `track_only_flow`, `corridor_flow` | `(3, flights, 20, 6, 3)` sampled offsets in metres from the cutoff, in seed, flight, draw, horizon and coordinate order. |
| `<arm>_disk_radius_m` | `(seeds, 6)` horizontal disk radii in metres for the corresponding arm. Use the same seed index for the disk radius and the mean forecast. |

## Offline replay

Build the combined replay data from the original replay archive and the new forecast outputs. The second command bundles the interface and data into one offline file.

```sh
python scripts/build_jfk_corridor_replay.py \
  --base outputs/forecast_pilot/airspace_replay_v1/data.json \
  --source outputs/forecast_pilot/jfk_corridor_twin_v1 \
  --out outputs/forecast_pilot/jfk_corridor_twin_v1/replay/data.json
python scripts/package_airspace_replay.py \
  --source outputs/forecast_pilot/jfk_corridor_twin_v1/replay \
  --out /tmp/JFK_Corridor_Twin_Replay.html
```

With the dependencies in `requirements-bluebird.txt` installed, run the separate synthetic route check with `python scripts/check_jfk_corridor_bluebird.py --geometry outputs/forecast_pilot/jfk_corridor_twin_v1/corridor_geometry.json --out /tmp/jfk-corridor-bluebird.json`.
