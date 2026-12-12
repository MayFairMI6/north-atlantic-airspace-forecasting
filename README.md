# North Atlantic Aircraft Forecasting and Multi-Agent Scenario Selection

[Paper (PDF)](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/submission/atlantic-weighting-2026-12-11/Venkatesan_report.pdf) · [Full study and data](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/tree/submission/atlantic-weighting-2026-12-11) · [Helper scripts](helper_scripts/README.md)

An aircraft can turn between two position reports over the Atlantic. I trained a forecaster near the Gander–Shanwick boundary and tested it on 1,286 recorded observation windows farther south at Santa Maria–Shanwick. In Bluebird I could ask a question the recorded flights leave open: how much does a reporting gap matter if an aircraft turns instead of continuing straight?

The agent experiment asks which flights to simulate when a researcher can examine only three of eight cases. On 24 fresh profiles, weighting the same three choices by the proportion of traffic in each direction reduced the average error in estimating the effect of a reporting gap from **88.50 m to 10.63 m**. A fixed sampling rule reached **10.52 m**. [Results by profile](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/87be8b6a44014586708a9d5049a1df654a02bda9/outputs/forecast_pilot/atlantic_weighting_v1/REPORT.md)

## Research code

| Question | Where to start |
|---|---|
| How does the model learn a correction to a velocity forecast? | [Flow-matching training loop](forecasting/run_oceanic_report_forecasts.py) · [Matched Atlantic comparison](forecasting/score_oceanic_center_factorial.py) |
| How was the model compared with FlowATC? | [Bay Area Transformer](forecasting/benchmark_sfo_flow_tiny.py) · [Seeded training](forecasting/train_sfo_flow_tiny.py) · [Trajectory scoring](forecasting/score_sfo_flow_tiny.py) |
| How are boundary crossings and uncertain map readings handled? | [Bluebird profiles](airspace_geometry/budget_profiles.py) · [Signed clearance](airspace_geometry/clearance_challenge.py) · [Diversion reachability](airspace_geometry/score_diversion_reach.py) · [Second-reader rule](airspace_geometry/geometry_router.py) |
| Who picks the cases, and how is their choice judged? | [Agent decisions](scenario_selection/budget_decisions.py) · [Direction and geometry weights](scenario_selection/budget_estimators.py) · [Paired evaluation](scenario_selection/budget_evaluation.py) |

In a [paired Bluebird wind experiment](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/4aa757f3462364ada19b734a6e4602dfe8118e78/helper_scripts/study/outputs/forecast_pilot/atlantic_wind_pair_v1/REPORT.md), an imperfect reversal warning reduced ten-minute flow error from 17.36 to 14.34 km under an assumed 75% sensitivity and specificity. Constant velocity benefited by a similar amount. [Wind scoring code](forecasting/score_wind_pairs.py)

## Run it

The folders above contain the research sources. The setup helper assembles them with the pinned environment, archived data and supporting modules in a new directory. From a clone of this repository, use Python 3.12 on macOS or Linux:

```sh
python3.12 helper_scripts/prepare_study.py --archived ../atlantic-study
cd ../atlantic-study
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/smoke_north_atlantic.py
python scripts/check_release_studies.py
```

Both checks run on CPU using saved data and agent responses. The [reproduction guide](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/87be8b6a44014586708a9d5049a1df654a02bda9/docs/REPRODUCING.md) also covers retraining and regenerating the simulated flights. The earlier [aircraft video-memory study](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/archive/aircraft-video/AIRCRAFT_VIDEO.md) has its own archive branch.

For experiments with the named constants in the research folders, omit `--archived` and choose a fresh output directory. The archived mode is for exact, hash-checked reproduction.
