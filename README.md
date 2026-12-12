# North Atlantic Aircraft Forecasting and Multi-Agent Scenario Selection

[Paper (PDF)](Venkatesan_report.pdf) · [Reproduction guide](helper_scripts/study/docs/REPRODUCING.md) · [Contributions](helper_scripts/study/CONTRIBUTIONS.md)

An aircraft can turn between two position reports over the Atlantic. I trained a forecaster near the Gander–Shanwick boundary and tested it on 1,286 recorded observation windows farther south at Santa Maria–Shanwick. In Bluebird I could ask a question the recorded flights leave open: how much does a reporting gap matter if an aircraft turns instead of continuing straight?

The agent experiment asks which flights to simulate when a researcher can examine only three of eight cases. On 24 fresh profiles, weighting the same three choices by the proportion of traffic in each direction reduced the average error in estimating the effect of a reporting gap from **88.50 m to 10.63 m**. A fixed sampling rule reached **10.52 m**. [Results by profile](helper_scripts/study/outputs/forecast_pilot/atlantic_weighting_v1/REPORT.md)

## Research follow-up: route intent

This branch contains two subsequent Bluebird experiments. The first tests when a direct-to or vector clearance improves a forecast under identical observation histories. The second separates knowing a synthetic storm polygon from knowing which permitted bypass the aircraft will take. Both use local simulation, saved forecast seals and independent scoring. The six-page paper above belongs to the earlier submitted study.

[Route intent: methods, results and one worked flight](helper_scripts/study/outputs/forecast_pilot/route_intent_v1/REPORT.md) · [Storm detours](helper_scripts/study/outputs/forecast_pilot/storm_detour_v1/REPORT.md) · [Offline reproduction](helper_scripts/study/docs/ROUTE_INTENT_REPRODUCING.md)

## Follow-up: which clearances deserve review?

On 48 fresh Bluebird panels, a live specialist team and a solo analyst each reviewed two of eight uncertain cases. In the storm study both selected the same cases as the endpoint-spread rule on all 24 panels. In the route study the small estimated team advantage had an interval spanning zero. [Results and worked cases](helper_scripts/study/outputs/forecast_pilot/clearance_review_v1/REPORT.md) · [Offline reproduction](helper_scripts/study/docs/CLEARANCE_REVIEW_REPRODUCING.md)

## Research code

| Question | Where to start |
|---|---|
| How does the model learn a correction to a velocity forecast? | [Flow-matching training loop](forecasting/run_oceanic_report_forecasts.py) · [Matched Atlantic comparison](forecasting/score_oceanic_center_factorial.py) |
| How was the model compared with FlowATC? | [Bay Area Transformer](forecasting/benchmark_sfo_flow_tiny.py) · [Seeded training](forecasting/train_sfo_flow_tiny.py) · [Trajectory scoring](forecasting/score_sfo_flow_tiny.py) |
| How are boundary crossings and uncertain map readings handled? | [Bluebird profiles](airspace_geometry/budget_profiles.py) · [Signed clearance](airspace_geometry/clearance_challenge.py) · [Diversion reachability](airspace_geometry/score_diversion_reach.py) · [Second-reader rule](airspace_geometry/geometry_router.py) |
| Who picks the cases, and how is their choice judged? | [Agent decisions](scenario_selection/budget_decisions.py) · [Direction and geometry weights](scenario_selection/budget_estimators.py) · [Paired evaluation](scenario_selection/budget_evaluation.py) |

The [paired wind test](helper_scripts/study/outputs/forecast_pilot/atlantic_wind_pair_v1/REPORT.md) reuses the same aircraft histories to measure what an imperfect reversal warning adds to FlowATC and constant velocity. The warning’s accuracy is a scenario assumption. [Scoring code](forecasting/score_wind_pairs.py)

## Run it

The three research folders contain the methods used in the paper. [Helper scripts](helper_scripts/README.md) covers setup, tests and exports. The complete runnable study, including its inputs and saved agent responses, is bundled in this repository and the submission ZIP.

From the repository root or the extracted `FlowATC` folder, run the following with Python 3.12 on macOS or Linux:

```sh
cd helper_scripts/study
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/smoke_north_atlantic.py
python scripts/score_oceanic_center_factorial.py --output reproduced/center_comparison
python scripts/check_release_studies.py
```

The first check runs on a small subset. The next command rebuilds the Atlantic comparison in Table 1. The final command checks the Bay Area and scenario-selection results in Tables 2 and 4. After installing the dependencies, all three run offline on CPU.

If you edit the research files, run `python3.12 helper_scripts/prepare_study.py ../atlantic-study` from the repository root. This creates a runnable copy with your edits and the named constants shown above. For a copy that passes the historical source-hash checks, add `--archived` or run from `helper_scripts/study` as above. The [source map](helper_scripts/source_paths.json) lists the execution path of each file.

[Prevailing-wind follow-up](helper_scripts/study/outputs/forecast_pilot/atlantic_prevailing_winds_v1/REPORT.md) tests the same routes under the original wind, its opposite, and a crosswind from initialization. The reproduction command checks all 24 matched profile comparisons. The PDF and LaTeX on GitHub are current; earlier ZIPs predate these wind experiments.
