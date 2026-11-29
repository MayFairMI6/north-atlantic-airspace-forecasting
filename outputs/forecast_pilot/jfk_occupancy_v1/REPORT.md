# JFK occupancy audit and Bluebird replay

[FlowATC](https://arxiv.org/abs/2609.16528) anchors the forecasting method. The first release covers numerical tracks, occupancy, altitude and the Bluebird separation replay. Video is outside this release.

## JFK occupancy

The audit rebuilt 119 original and 162 later JFK test flights from pinned archive inputs. For recent, evenly spaced and change-selected six-position histories, it reloaded the archived checkpoints, regenerated 20 paths per flight with the original seeded sampler and verified the means against the saved predictions within 0.001 m. Each policy reserves the latest two observations. The probabilistic baseline adds 20 full residual paths from its matching training phase to the two-point constant-velocity forecast. The residual paths are sampled without replacement with a fixed seed and reused within phase.

At each five-second horizon, use the fraction of draws in each cutoff-centered square cell. The primary exploratory resolution is 100 m, with 50 and 200 m sensitivity. Unbounded sparse cells retain all probability. The 80%-mass region includes all ties at the probability boundary. Its actual mass can exceed 80%. Brier score measures the probability assigned over the grid against the observed cell. Path energy score measures the empirical distribution of entire six-time three-dimensional paths in metres. The outcome is reserved for scoring.

### Previously inspected later cohort

| Policy | Arrival energy | Departure energy | Arrival +30 s Brier | Departure +30 s Brier | Arrival / departure +30 s coverage |
|---|---:|---:|---:|---:|---:|
| Recent | 245.5 | 602.7 | 0.992 | 1.043 | 61% / 15% |
| Evenly spaced | 248.9 | 700.5 | 0.991 | 1.043 | 58% / 21% |
| Change-selected | 296.3 | 726.4 | 1.008 | 1.052 | 44% / 14% |
| Constant velocity plus training residuals | 314.8 | 959.8 | 1.021 | 1.047 | 36% / 5% |

Recent has the lowest whole-path energy on arrivals and departures in both cohorts. At +30 seconds the ground-cell rankings are mixed and depend on grid width. Low empirical region coverage, especially on departures, limits the interpretation of map probabilities. Results are retrospective, with one frozen training seed per policy and no new confirmatory cohort. The JSON includes all six times, three cell sizes, forecast area and per-date results.

## Bluebird integration

Seed 41 generates two synchronized I-sector tracks in each of the overflier and climber scenarios. The adapter feeds the common JFK history and constant-velocity routine with 12 cutoff-relative positions per aircraft. Longitude and latitude use a common local projection and flight levels convert to metres of pressure altitude. Projected horizontal separation agrees with independently computed geodesic distance to within 2 m at the six replay times. A repeat run reproduced the exported JSON byte for byte.

Both scenarios reach the same simulated horizontal position at +15 seconds. The overflier has 0 ft vertical separation and the climber has 2,000 ft. These deliberately selected examples verify the replay geometry. They estimate neither joint event probability nor real-world separation risk. The fixture cutoff is selected around the encounter for display. The forecast itself only receives the 12 pre-cutoff observations, including the state at cutoff.

## Decision pending

Recommendation for the shared interface is recent history as a provisional default and evenly spaced and change-selected as visible comparisons. Describe map values as empirical ensemble shares until calibrated probabilities are supported. Continue confirmed claims only after an untouched JFK date block and frozen scoring protocol are established. Visual layout is awaiting review.

## Reproduce locally

```sh
PYTHONPATH=tmp/amelia-zero-shot-runtime:tmp/international-surface-runtime \
  .venv/bin/python scripts/audit_jfk_occupancy.py --out outputs/forecast_pilot/jfk_occupancy_v1
/Users/mayfairmi6/Downloads/BluebirdATC-v0.4.0/.venv/bin/python \
  scripts/replay_bluebird_tracks.py --out outputs/forecast_pilot/bluebird_replay_v1/replay.json
```
