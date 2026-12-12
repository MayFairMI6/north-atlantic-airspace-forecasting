# Reproduce the route-intent and storm-bypass studies

The original forecasting submission remains on [its submission branch](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/tree/submission/atlantic-weighting-2026-12-11). This research branch adds scripted native Bluebird clearances and a synthetic weather exclusion. Neither study requires a model-provider account.

Run commands below from `helper_scripts/study` in a fresh checkout of this branch. The offline evaluator needs Python 3.12 and the pinned NumPy and pyproj versions in requirements.txt. The fly-by forecast tests also use torch. Use the pinned visual SDK environment for rebuilding forecasts (the shared source utilities import its dependencies; no provider calls are made).

## Recheck the conclusions from saved evidence

```sh
python -m unittest tests.test_intent_evaluation forecast_agents.test_intent_forecasts_flyby tests.test_storm_bypass
python -m forecast_agents.intent_evaluation
python -m forecast_agents.storm_bypass score
git diff --exit-code -- outputs/forecast_pilot/route_intent_v1 outputs/forecast_pilot/storm_detour_v1
```

The evaluator joins each prediction to its own full track, checks both versioned forecast seals and the binding to the release manifest, and independently reconstructs errors from geodetic coordinates. The original predictor's circling failure is retained in the first set of results. Its issue-only geometry correction has a separate protocol, prediction file and pre-target seal.

## Rebuild forecasts and dynamics

The release contains the [registered design](../outputs/forecast_pilot/route_intent_v1/design.json), original two seals, and complete source manifests. The historical receipt records their actual freeze order. A rerun verifies the calculations from the same files; it does not constitute a second blinded experiment.

Use Bluebird 0.4.0 at `d25de6ced993f0e3e1b0a9e07d3b57d9fdd38959`. The simulator registration expects that source checkout under `~/Downloads/BluebirdATC-v0.4.0` and verifies that its installed Python sources match. Set `BLUEBIRD_PYTHON` to its virtual environment's interpreter. Use the forecast environment for the ordinary `python` commands below.

```sh
D=outputs/forecast_pilot/route_intent_v1
"$BLUEBIRD_PYTHON" -m forecast_agents.intent_dynamics pilot
"$BLUEBIRD_PYTHON" -m forecast_agents.intent_dynamics prepare --workers 4
python -m forecast_agents.intent_forecasts
python -m forecast_agents.intent_forecasts_flyby
"$BLUEBIRD_PYTHON" -m forecast_agents.intent_dynamics release --workers 4 \
  --forecast-seal "$D/forecasts/freeze_manifest.json" \
  --forecast-seal-sha256 0ff903816b002f28bdca4c5b663cc9dd6433b6e3814324e106cae1c473bb043d
python -m forecast_agents.intent_evaluation
"$BLUEBIRD_PYTHON" -m forecast_agents.storm_bypass prefix
python -m forecast_agents.storm_bypass forecast
"$BLUEBIRD_PYTHON" -m forecast_agents.storm_bypass targets
python -m forecast_agents.storm_bypass score
```

The original target release is tied to the first forecast seal; the [additional release receipt](../outputs/forecast_pilot/route_intent_v1/audit/outcome_release_receipt.json) also binds the fly-by sensitivity to the same targets. That historical chronology is archived. Keep it available when replaying the full verification.

[Route-intent methods and results](../outputs/forecast_pilot/route_intent_v1/REPORT.md) · [Storm geometry and limitations](../outputs/forecast_pilot/storm_detour_v1/REPORT.md)
