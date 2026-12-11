# North Atlantic Aircraft Forecasting and Multi-Agent Scenario Selection

[Read the paper](report/north_atlantic/Venkatesan_report.pdf) · [Manuscript source](report/north_atlantic/Venkatesan_report.tex) · [LaTeX source and figures](report/north_atlantic/Venkatesan_report.zip) · [Contributions](CONTRIBUTIONS.md)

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

## Reproduce the benchmark and agent ablation

After the installation above, run these from the repository root. Both use saved numerical results or provider receipts without network access.

```sh
python scripts/check_release_studies.py
python scripts/atlantic_fit_variation.py
```

- **Table 1.** The Atlantic scorer retrains compact flow on CPU at seeds 17, 29 and 41. The second command above measures variation between these fits.
- **Table 2.** The first command reads all 56,478 independent May test windows from saved score batches. The 20-draw minima are 3,489.5 m path error and 4,113.0 m final error. April entries are transcribed from [FlowATC Table 3](https://arxiv.org/html/2609.16528v1). The [independent model](outputs/forecast_pilot/sfo_anchor_v1/protocol.md) uses a smaller training budget. The [recorded May inputs](outputs/forecast_pilot/sfo_independent_v1/data_protocol.md) come from adsb.lol contributors via adsb.exposed under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The seven filtered archives, queries and receipts are included under that license.
- **Table 3.** The [Bluebird cadence study](outputs/forecast_pilot/oceanic_twin_cadence_v1/REPORT.md) uses simulator outcomes at fixed times. See the [pinned simulator version](requirements-bluebird.txt).
- **Table 4.** [Fresh weighting experiment](outputs/forecast_pilot/atlantic_weighting_v1/REPORT.md) · [Geometric and statistical derivations](docs/SCENARIO_GEOMETRY.md). The check reconstructs the signed effect for all eight aircraft–wind combinations in each of 24 new profiles. It independently checks selections, weights and the frozen statistical rule at each tested budget. The [earlier two-versus-three comparison](outputs/forecast_pilot/atlantic_three_scenario_v1/REPORT.md) now supplies development evidence.
- **Table 5.** [Contributions and attribution](CONTRIBUTIONS.md) and [code reading index](CODE_INDEX.md).

### Verify the selection experiment offline

From the root with the same requirements, run:

```sh
python -m forecast_agents.budget_receipts
python -m forecast_agents.check_weighting
python -m unittest forecast_agents.test_budget_estimators forecast_agents.test_budget_evaluation
```

To regenerate all results, including 10,000 paired bootstrap resamples, run `python -m forecast_agents.budget_evaluation` on a working copy. This writes the fresh study's results and Markdown report. [Protocol](outputs/forecast_pilot/atlantic_weighting_v1/protocol.json) · [Development controls](outputs/forecast_pilot/atlantic_weighting_v1/estimator_protocol.json) · [Audited measurements](outputs/forecast_pilot/atlantic_weighting_v1/decision_audit.json).

For the complete prompt and image replay, install the pinned visual dependencies in a separate Python 3.12 environment and run `python -m forecast_agents.budget_decisions replay`. The archived model replies are reused without a key. The replay validates message text, schemas, exact image bytes, model settings and choices. The two decision rounds share fixed issue-time map readings. The usage audit includes 628 completed requests and separately reserves the full estimated ceiling of one rejected attempt. The archived evidence records a maximum of three simultaneous calls. Stage-specific counts include repeated models. See the signed-clearance and weighting derivations in [Scenario geometry](docs/SCENARIO_GEOMETRY.md). Model calls are stochastic, so new calls can give different answers.

The full simulator check uses the [pinned Bluebird environment](requirements-bluebird.txt). Point `BLUEBIRD_PYTHON` to its Python executable. In the visual environment run `python -m forecast_agents.budget_inputs verify` and `python -m forecast_agents.budget_inputs outcomes --workers 3 --freeze-sha256 HASH`, substituting the `seal_sha256` field printed by the receipt audit. The command compares the recorded choices and complete issue-time prefixes before accepting results. The source grid fixes speeds, start distances, levels and seeds. The decision runner refuses new dispatch on an unblinded study.

### Rebuild the May inputs and rerun the endpoint experiment

```sh
python scripts/prepare_sfo_independent_windows.py
python scripts/audit_sfo_native_scores.py
python scripts/score_sfo_matched.py --output local-results/bay-area-matched
python scripts/score_sfo_aircraft_sensitivity.py --directory local-results/bay-area-matched
python scripts/audit_sfo_matched.py --directory local-results/bay-area-matched
```

The native audit checks every score row and replays one forecast on CPU for each date. See the [native scoring protocol](outputs/forecast_pilot/sfo_anchor_v1/native_time_scoring_protocol.md) for full accelerator scoring. The May Transformer used an Apple M5 Pro GPU. Compact endpoint fits used CPU. The [two-minute test](outputs/forecast_pilot/sfo_matched_v1/REPORT.md) refits on Bay Area development windows. Its 188 MB draw file is regenerated locally. The archived manifest paths identify the original run. The portable checks resolve files relative to the checkout.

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

Git recreates file modification times on checkout. The portable verifier uses a hash-bound record of original nanosecond file times to validate decision and scoring order. It compares actual provider receipt completion times with the saved selection freeze, then checks when each outcome panel and the results were saved. This check is local and free. Run `python -m forecast_agents.three_scenario_selection replay` in that environment to validate the ten archived analyst replies. The three-choice run reused the prior visual evidence. Live forecast workflows share three local dispatch slots per user across worker processes. Each sequential advisor exchange holds a single slot. Offline checks require no provider key.

The archive folders contain recorded scores and research exchanges. This release omits opaque provider-encrypted fields from older intermediate API logs. The [digest map](docs/archived_response_hashes.json) identifies both versions of each affected file. Comparisons that specifically require the original byte hashes of those intermediate replies require the owner's archived copies. The headline forecasting scorer and the two-stage visual verifier use unchanged evidence.

Build the paper with `tectonic Venkatesan_report.tex` from `report/north_atlantic`. The scientific report comprises six main-text pages and one bibliography/disclosure page.
