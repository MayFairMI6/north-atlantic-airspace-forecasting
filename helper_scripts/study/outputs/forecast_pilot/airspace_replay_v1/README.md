# Airspace replay data

The local `data.json` supplies the Bluebird-first viewer. [FlowATC](https://arxiv.org/abs/2609.16528) anchors the JFK forecasts. Bluebird uses the shared two-point constant-velocity calculation.

| View | What the export contains |
|---|---|
| Bluebird I-sector | The simulator's projected polygon, flight-level limits, two seeded encounters, AIR0/AIR1 history, deterministic forecasts, simulator outcomes, and separation at the sampled times. |
| Recorded JFK | One arrival and one departure from each previously inspected cohort. Within each phase and cohort, the example has the median ranked constant-velocity endpoint error, using the lower median for even counts. Each example includes retained indices, 20 paths and sparse grid counts per policy, the constant-velocity point forecast, and the recorded outcome. Cohort scores remain separate from the illustrated case. |

All positions are east, north, altitude in metres. Bluebird uses a shared projection and pressure altitude; JFK uses a local frame centered at the cutoff, with altitude relative to the cutoff. Positions and separation are recorded or evaluated every five seconds. Any future animation between them is display interpolation. Bluebird separation compares simultaneous samples and describes a scripted encounter. JFK cell counts sum to 20 at each forecast time and represent ensemble shares. Sparse cell centres are at each integer grid index multiplied by the grid width.

## Run the viewer

Open `Aircraft_Forecast_Replay.html` from Downloads in Chrome. It embeds the replay data, JavaScript and styles. The replay plays offline. The FlowATC citation is an external link.

To run the editable source from the project root, use:

```sh
python3 -m http.server --bind 127.0.0.1 --directory outputs/forecast_pilot/airspace_replay_v1 8765
```

Open `http://127.0.0.1:8765`. To build the offline copy after editing:

```sh
python3 scripts/package_airspace_replay.py --out /Users/mayfairmi6/Downloads/Aircraft_Forecast_Replay.html
```

The replay opens on the same-level Bluebird crossing at the forecast cutoff. Scrub to +15 seconds and reveal the outcome. Change the encounter to compare the vertical separation. Recorded JFK opens on Recent; all three history policies and the constant-velocity residual control remain available. The occupancy panel separates the current example's cell share from the original cohort's observed coverage. Recent history also displays the independent September JFK +30-second grid coverage as a separate reference. [Prediction-region evaluation](../occupancy_regions_v1/REPORT.md)

## Reproduce the data

From the project root:

```sh
/Users/mayfairmi6/Downloads/BluebirdATC-v0.4.0/.venv/bin/python \
  scripts/replay_bluebird_tracks.py --out outputs/forecast_pilot/bluebird_replay_v1/replay.json
PYTHONPATH=tmp/amelia-zero-shot-runtime:tmp/international-surface-runtime \
  .venv/bin/python scripts/build_airspace_replay_data.py --out outputs/forecast_pilot/airspace_replay_v1/data.json
```

The [occupancy audit](../jfk_occupancy_v1/REPORT.md) documents the frozen JFK archive and ensemble reconstruction.
