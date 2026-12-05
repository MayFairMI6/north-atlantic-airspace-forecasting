# Forecasting Aircraft Positions Across North Atlantic Airspace Boundaries

[MODEL TRAINING: annotated weight-update loop](docs/code_reading/SUBSTANTIVE_training_atlantic_flow.py) · [Completion ledger](docs/ATLANTIC_COMPLETION_LEDGER.md)

[Read the paper](report/north_atlantic/Venkatesan_report.pdf) · [Manuscript source](report/north_atlantic/Venkatesan_report.tex) · [Source and evidence bundle](report/north_atlantic/Venkatesan_report.zip) · [Contributions](CONTRIBUTIONS.md)

This release evaluates oceanic forecasts on recorded aircraft positions, uses the Bluebird simulator to study missing observations, and tests whether specialist agents can choose representative scenarios and interpret changing maps. The current decision task belongs to an aviation researcher selecting simulation scenarios. The study measures forecast errors and agent decisions in controlled tasks; evidence of human decision benefit requires a separate evaluation.

## Reproduce the recorded result

From a fresh checkout, use Python 3.12 on macOS or Linux.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/smoke_north_atlantic.py
python scripts/score_oceanic_center_factorial.py --output reproduced/center_comparison
```

The smoke command uses 16 source windows and four target windows. The full command recomputes Table 1 on all 1,286 recorded windows and writes a readable table to `reproduced/center_comparison/REPORT.md`. It checks the archived calibration and test predictions before interpreting the matched comparisons. All inputs for these two commands are included. Both run on CPU without a cluster login or model-provider credentials. The [full comparison](outputs/forecast_pilot/oceanic_center_factorial_v1/REPORT.md) and its [aircraft and date sensitivity analysis](outputs/forecast_pilot/oceanic_center_factorial_v1/audit/REPORT.md) distinguish the effect of velocity estimation from residual modeling.

## Inspect the map and specialist decisions

- [Recorded transfer evidence](outputs/forecast_pilot/oceanic_confirmation_2025/REPORT.md) and [independent fixed-horizon label check](outputs/forecast_pilot/oceanic_center_factorial_v1/fixed_horizon_status.md).
- [Bluebird cadence study](outputs/forecast_pilot/oceanic_twin_cadence_v1/REPORT.md) and [Unity map project](unity/NorthAtlanticReplay/README.md).
- [Start in Visual Studio Code](forecast_agents/Atlantic%20Forecast%20Agents.code-workspace) or read the [specialist source guide](forecast_agents/SPECIALIST_GUIDE.md).
- [Map frames with provenance](outputs/forecast_pilot/atlantic_visual_reading_v1/CAPTIONS.md), [map-reading comparison](outputs/forecast_pilot/atlantic_visual_reading_v1/REPORT.md), and [paired consultation results](outputs/forecast_pilot/atlantic_visual_decisions_v1/scoring/REPORT.md).
- [Decision-support development plan](docs/ATLANTIC_DECISION_SUPPORT.md).

For the visual workflow use a separate Python 3.12 environment with `forecast_agents/visual_sdk_requirements.txt`. The stored replies, frozen choices and numerical outcomes allow read-only verification without API calls. Original source manifests document the datasets and redistribution terms. The two interrupted map requests have unknown billing status and are excluded from known cost totals.

### Recheck the visual results after a fresh clone

With the dependencies in `forecast_agents/visual_sdk_requirements.txt` installed, run:

```sh
python -m forecast_agents.verify_visual_study --chronology outputs/forecast_pilot/atlantic_visual_decisions_v1/visual_decisions_chronology.json
```

Git recreates file modification times on checkout. The portable verifier uses a hash-bound record of original nanosecond file times to validate decision and scoring order. It compares actual provider receipt completion times with the saved selection freeze, then checks when each outcome panel and the results were saved. This check is local and free. The paper PDF and source ZIP in this branch are byte-identical to the reviewed Downloads files. Use the command above for the portable visual audit.

The archive folders contain recorded scores and research exchanges. This release omits opaque provider-encrypted fields from older intermediate API logs. The [digest map](docs/archived_response_hashes.json) identifies both versions of each affected file. Comparisons that specifically require the original byte hashes of those intermediate replies require the owner's archived copies. The headline forecasting scorer and the two-stage visual verifier use unchanged evidence.

The submitted simulations and reusable code cite their providers in [the source package](report/north_atlantic/Venkatesan_report.zip). The scientific report comprises six main-text pages and one bibliography/disclosure page.
