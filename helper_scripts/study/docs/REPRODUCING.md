# Reproducing the North Atlantic study

Start with the [installation and smoke test](../README.md#run-the-analysis). Run the commands below from the repository root. The first two sections use the standard Python environment. The later sections cover the optional simulator and visual replay environments.

| Paper | Experiment | Evidence |
|---|---|---|
| Table 1 | Recorded Atlantic forecasts | [Scores](../outputs/forecast_pilot/oceanic_center_factorial_v1/REPORT.md) and [sensitivity to repeated aircraft and dates](../outputs/forecast_pilot/oceanic_center_factorial_v1/audit/REPORT.md) |
| Table 2 | Bay Area trajectories | [Published and independent results](../outputs/forecast_pilot/sfo_anchor_v1/REPORT.md) and [two-minute endpoint study](../outputs/forecast_pilot/sfo_matched_v1/REPORT.md) |
| Table 3 | Bluebird flight simulations | [Reporting intervals and forecast horizons](../outputs/forecast_pilot/oceanic_twin_cadence_v1/REPORT.md) |
| Table 4 | Scenario selection | [Fresh profiles](../outputs/forecast_pilot/atlantic_weighting_v1/REPORT.md), [best-triplet gaps and paired tests](../outputs/forecast_pilot/atlantic_selection_gaps_v1/REPORT.md) and [earlier development profiles](../outputs/forecast_pilot/atlantic_three_scenario_v1/REPORT.md) |
| Table 5 | Implementation and sources | [Contributions](../CONTRIBUTIONS.md) and [code index](../CODE_INDEX.md) |

## Recorded flights

The [Atlantic scorer](../scripts/score_oceanic_center_factorial.py) retrains the endpoint model on CPU with seeds 17, 29 and 41. The smoke test uses 16 training windows and four test windows. To inspect variation across the three full fits, run `python scripts/atlantic_fit_variation.py`.

For a quick check of the forecast fits, refit one seed of both flow rows and recompute the velocity and resampling rows:

```sh
python scripts/refit_atlantic_one_seed.py              # seed 17
python scripts/refit_atlantic_one_seed.py --seed 29 --output local-results/refit-29
```

It compares every draw with the archived fit for that seed (protocol tolerance 0.02 m) and prints each row next to Table 1. Flow rows are one seed, so they differ from the three-seed Table 1 values by the across-fit variation above. With a torch or numpy build other than the pinned one, the script reports the size of any draw differences and whether each flow score lies within the range of the three archived fits. The full three-seed rebuild is `python scripts/score_oceanic_center_factorial.py --output reproduced/center_comparison`.

The April figures in Table 2 come from [FlowATC Table 3](https://arxiv.org/html/2609.16528v1). I trained a separate Transformer on May flights using an Apple M5 Pro GPU and a [smaller training budget](../outputs/forecast_pilot/sfo_anchor_v1/protocol.md). The seven filtered [adsb.lol extracts and queries](../outputs/forecast_pilot/sfo_independent_v1/data_protocol.md) came through adsb.exposed under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).

```sh
python scripts/prepare_sfo_independent_windows.py
python scripts/audit_sfo_native_scores.py
python scripts/score_sfo_matched.py --output local-results/bay-area-matched
python scripts/score_sfo_aircraft_sensitivity.py --directory local-results/bay-area-matched
python scripts/audit_sfo_matched.py --directory local-results/bay-area-matched
```

The native-time audit checks 56,478 saved score rows and regenerates one forecast per test date on CPU. The [full scoring procedure](../outputs/forecast_pilot/sfo_anchor_v1/native_time_scoring_protocol.md) covers all windows. The separate two-minute fit regenerates a 188 MB file of forecast draws locally. Paths in historical manifests record the original run. The checks resolve input files relative to this checkout.

## Scenario decisions

The first eight profiles informed the [statistical controls](../outputs/forecast_pilot/atlantic_weighting_v1/estimator_protocol.json). The [registered comparison](../outputs/forecast_pilot/atlantic_weighting_v1/protocol.json) used 24 fresh profiles and two rounds of decisions, with the same map readings in both rounds.

```sh
python -m forecast_agents.budget_receipts
python -m forecast_agents.check_weighting
python -m unittest forecast_agents.test_budget_estimators forecast_agents.test_budget_evaluation
```

The [receipt audit](../outputs/forecast_pilot/atlantic_weighting_v1/decision_audit.json) checks 628 completed calls and accounts separately for one rejected attempt. The weighting check reconstructs the four error measurements behind each interaction and enumerates every subset of two to six cases. See the [derivations](SCENARIO_GEOMETRY.md) for the boundary test, direction weights and nearest representatives.

To regenerate the report and its 10,000 paired bootstrap resamples, run `python -m forecast_agents.budget_evaluation` in a working copy. This rewrites the study’s `results.json` and `REPORT.md`.

### Best triplet and agents versus the rule

```sh
python -m forecast_agents.selection_gaps
python -m unittest forecast_agents.test_selection_gaps
```

The first command scores all 56 triplets on each profile, finds the best direction-weighted triplet with the outcomes in hand, and reports each method's gap to it and its rank among the 56. It then compares the agents with the frozen rule profile by profile: the stratified bootstrap from the paper, a two-sided sign test and an exact sign-flip test over all 2^24 sign patterns. It checks the Table 4 values and the published paired interval before writing [results](../outputs/forecast_pilot/atlantic_selection_gaps_v1/REPORT.md), and makes no provider calls. Add `--check-only` to verify without writing.

## Replay the specialist exchanges

Use a separate Python 3.12 environment. These commands read saved replies and verify prompts, image bytes, model settings and selections offline.

```sh
python3.12 -m venv .venv-visual
. .venv-visual/bin/activate
python -m pip install -r forecast_agents/visual_sdk_requirements.txt
python -m forecast_agents.budget_decisions replay
python -m forecast_agents.three_scenario_selection replay
python -m forecast_agents.verify_visual_study --chronology outputs/forecast_pilot/atlantic_visual_decisions_v1/visual_decisions_chronology.json
```

The chronology file preserves original timestamps because a fresh checkout assigns new file times. The [digest map](archived_response_hashes.json) records the removal of provider-encrypted fields from older intermediate logs. Two interrupted requests in the earlier map study have unknown billing status. The fresh experiment has its own ledger.

[Map frames and captions](../outputs/forecast_pilot/atlantic_visual_reading_v1/CAPTIONS.md) · [Map reading](../outputs/forecast_pilot/atlantic_visual_reading_v1/REPORT.md) · [Consultation study](../outputs/forecast_pilot/atlantic_visual_decisions_v1/scoring/REPORT.md) · [Specialist roles](../forecast_agents/SPECIALIST_GUIDE.md)

## Regenerate Bluebird flights

With the visual environment active, install the [pinned simulator](../requirements-bluebird.txt) separately. Set `BLUEBIRD_PYTHON` to its interpreter. Replace `HASH` with the `seal_sha256` printed by the receipt audit.

```sh
python3.12 -m venv .venv-bluebird
.venv-bluebird/bin/python -m pip install -r requirements-bluebird.txt
export BLUEBIRD_PYTHON="$PWD/.venv-bluebird/bin/python"
python -m forecast_agents.budget_inputs verify
python -m forecast_agents.budget_inputs outcomes --workers 3 --freeze-sha256 HASH
```

The simulator checks that the straight and turning flights have identical histories through the issue time.

The `outcomes` step writes into the study archive and refuses to overwrite released panels. To compare a fresh simulation with the archive instead, replay into a separate directory:

```sh
python -m forecast_agents.replay_bluebird_panels --cases budget_gander_01 budget_santa_maria_01
python -m forecast_agents.replay_bluebird_panels --workers 3
```

Each regenerated panel is checked for byte identity with its manifest hash and for the largest difference in the four error cells and the signed interaction (metres). A full 24-profile replay also recomputes the k=3 Table 4 losses for the rule and the selective analyst. The [expected outcomes](../outputs/forecast_pilot/atlantic_bluebird_replay_v1/expected_outcomes.json) list the archived values a replay must match; `--expected-only` rebuilds that file from the released panels without the simulator. The [Unity project](../unity/NorthAtlanticReplay/README.md) shows an archived crossing. The [fixed-horizon screen](../outputs/forecast_pilot/oceanic_center_factorial_v1/fixed_horizon_status.md) explains the gaps in recorded coverage.

## Manuscript

Run `tectonic Venkatesan_report.tex` inside `report/north_atlantic`. The current [LaTeX source](../report/north_atlantic/Venkatesan_report.tex), figures and style file are in that directory. The optional ZIP archives predate the paired wind revision. The PDF has six body pages and one page of references and disclosure.

### Page 6 post-hoc control

Run `python scripts/check_release_studies.py` from the study directory. In the fresh Bluebird results, `post_hoc_both_directions` uses every subset containing eastbound and westbound cases, with full-panel direction weights. It averages the absolute loss across eligible subsets within each profile, then equally across all 24 profiles. Compare it with `selective_direction` for the first-round analyst and `frozen_rule` for the prespecified comparator. All three columns are in metres.

### Train Flow Tiny with a different seed

After preparing the May windows, run the trainer from the study directory:

```sh
python scripts/train_sfo_flow_tiny.py --seed 43 --device mps --output local-results/sfo-seed-43
```

The default training seed is 42. It controls initialization, dropout, minibatch sampling and flow noise. Validation always uses seed 17 so its 256 windows and noise draws stay comparable. The new directory contains the seeds in `run_config.json`, `training_status.json` and the checkpoint. Select `--device cpu` for a CPU run. The archived Table 2 fit and its hash-pinned implementation remain available in their original locations.

### Diversion reachability on Bluebird crossings

Run `python scripts/score_diversion_reach.py` to score archived tracks and frozen forecast draws against nine assumed-available airports. Run `python tests/test_diversion_reach.py` to check the geometry. [Results and assumptions](../outputs/forecast_pilot/atlantic_diversion_diagnostic/REPORT.md).

The standard `python scripts/check_release_studies.py` command recomputes the post-hoc 120-minute single-airport sensitivity. Its output includes the all-available baseline and each of the nine exclusions at each boundary.

### Paired wind warnings (§4.2)

`python scripts/score_wind_pairs.py` regenerates all four cells and both forecast methods from the archived endpoints. `python scripts/audit_wind_pairs.py` checks the full result independently, including WGS84 sensitivity. The regular study-check command includes the matched wind results. To rebuild the endpoints, run `"$BLUEBIRD_PYTHON" scripts/simulate_wind_reversals.py` in the study directory using the pinned Bluebird 0.4.0 interpreter. No provider calls are required. [Protocol, results, checks and assumptions](../outputs/forecast_pilot/atlantic_wind_pair_v1/REPORT.md).

[Prevailing-wind follow-up](../outputs/forecast_pilot/atlantic_prevailing_winds_v1/REPORT.md) tests the same routes under the original wind, its opposite, and a crosswind from initialization. The reproduction command checks all 24 matched profile comparisons. The PDF and LaTeX on GitHub are current; earlier ZIPs predate these wind experiments.
