# Forecast-region clearance challenge

The four conditions classified all 24 regions in 16 single-request SDK turns. Luna low scored 24/24 with maps alone and 24/24 with signed clearance. Astra medium scored 24/24 with maps alone and 24/24 with signed clearance. The map-only scores were at the ceiling of the selected bank.

## Bank and evidence

The bank used 24 distinct archived Bluebird 0.4.0 simulation runs at Gander–Shanwick and New York Oceanic East–Santa Maria. Each one had one heading-aligned FlowATC ellipse generated from three simulated reports 60 seconds apart through issue and projected for the following 600 seconds with source seed 17 and its source-calibrated radius. The fixed clock grid spanned 840 to 1880 seconds in 20-second increments. The bank deliberately selected one case per site, forecast-center side, target class and clearance band. Its 12 intersections and 12 gaps do not estimate prevalence. All selected ellipses came from the simulator and frozen model with no translations or synthetic visual cases.

The target is geometric intersection of the closed region with the visible meridian. The score is based on absolute center-to-meridian distance less the projected east semiaxis. A negative value indicates overlap, zero indicates tangency, and a positive value indicates a gap. The calculator arm received that same signed scalar in kilometres for every frame, so applying its documented sign rule suffices to recover the label. The map-only arm received the same PNG bytes in the same order. The strict schema required a binary decision keyed to each region’s issue frame. Only that frame was visible, and scoring used the independently checked geometric labels.

The unchanged 1716×1161 renderer projects 3.412 pixels per kilometre horizontally. Ambiguous means at most 3.29 native pixels (0.965 km) of absolute clearance. That threshold combines half the two plotted stroke widths with one raster pixel. Near means strictly above that threshold and at most 14 pixels (4.104 km). Far means above the near limit. Native pixels describe the submitted raster before any provider scaling. These bands do not account for dashed-stroke phase, mark overlap or model-dependent visual preprocessing.

## Classification results

Sensitivity, specificity and accuracy show counts and descriptive 95% Wilson intervals. Balanced accuracy averages sensitivity and specificity. These coincide with ordinary accuracy on this balanced bank. A fair coin has 50% expected balanced accuracy. The always-separate and exact geometry rules are shown below.

| Configuration | Sensitivity | Specificity | Overall accuracy | Balanced accuracy | False positives | Misses |
|---|---:|---:|---:|---:|---:|---:|
| Luna low · map only | 12/12 (100.0%, 75.8%–100.0%) | 12/12 (100.0%, 75.8%–100.0%) | 24/24 (100.0%, 86.2%–100.0%) | 100.0% | 0 | 0 |
| Luna low · map + clearance | 12/12 (100.0%, 75.8%–100.0%) | 12/12 (100.0%, 75.8%–100.0%) | 24/24 (100.0%, 86.2%–100.0%) | 100.0% | 0 | 0 |
| Astra medium · map only | 12/12 (100.0%, 75.8%–100.0%) | 12/12 (100.0%, 75.8%–100.0%) | 24/24 (100.0%, 86.2%–100.0%) | 100.0% | 0 | 0 |
| Astra medium · map + clearance | 12/12 (100.0%, 75.8%–100.0%) | 12/12 (100.0%, 75.8%–100.0%) | 24/24 (100.0%, 86.2%–100.0%) | 100.0% | 0 | 0 |
| Always separate | 0/12 (0.0%, 0.0%–24.2%) | 12/12 (100.0%, 75.8%–100.0%) | 12/24 (50.0%, 31.4%–68.6%) | 50.0% | 0 | 12 |
| Exact geometry rule | 12/12 (100.0%, 75.8%–100.0%) | 12/12 (100.0%, 75.8%–100.0%) | 24/24 (100.0%, 86.2%–100.0%) | 100.0% | 0 | 0 |

Each cell below gives correctly classified intersections / true intersections and correctly classified gaps / true gaps.

| Subset | Luna low map | Luna low + clearance | Astra medium map | Astra medium + clearance |
|---|---:|---:|---:|---:|
| Ambiguous | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 |
| Near | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 |
| Far | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 |
| West | 6/6 · 6/6 | 6/6 · 6/6 | 6/6 · 6/6 | 6/6 · 6/6 |
| East | 6/6 · 6/6 | 6/6 · 6/6 | 6/6 · 6/6 | 6/6 · 6/6 |
| Gander–Shanwick | 6/6 · 6/6 | 6/6 · 6/6 | 6/6 · 6/6 | 6/6 · 6/6 |
| New York Oceanic East–Santa Maria | 6/6 · 6/6 | 6/6 · 6/6 | 6/6 · 6/6 | 6/6 · 6/6 |

## Paired comparisons

Differences are percentage points. The intervals enumerate all 16 paired group resamples from the two groups per site. The groups are the API request units. With four groups and no repeated model draws, both these intervals and the per-label Wilson intervals describe uncertainty on this small selected bank. The all-zero bootstrap intervals follow from the zero observed differences in every group and have limited inferential value. Model family and reasoning effort differed together.

| Paired contrast | Balanced accuracy change | Sensitivity change | Specificity change |
|---|---:|---:|---:|
| Luna low, clearance gain | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] |
| Astra medium, clearance gain | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] |
| Astra medium − Luna low, map only | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] |
| Astra medium − Luna low, with clearance | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] |
| Astra medium − Luna low, difference in clearance gains | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] |

## Case checks and errors

- The closest overlap had signed clearance -0.529 km at Gander–Shanwick. From the map alone, the decisions were Luna intersection, Astra intersection. [C06](frames/C06.png)
- The closest gap had signed clearance +0.549 km at New York Oceanic East–Santa Maria. From the map alone, the decisions were Luna separation, Astra separation. [C24](frames/C24.png)

The complete case-by-case judgments and source identities are in the JSON files. Exact tangency, centering on the meridian, reflection, coordinate translation, latitude scaling and future-state poisoning are checked in the test suite. Tangency and centered examples are synthetic software checks.

## API use and offline replay

The 16 verified SDK calls had an estimated total cost of $1.2095. Elapsed times are per-request SDK times including the OpenAI turn. Requested model names were `gpt-6-luna` at low effort and `gpt-6.2-astra` at medium effort. The table gives the provider-reported model identifiers.

| Configuration | Provider model | Calls | Estimated cost | Mean elapsed time | Input tokens | Output tokens |
|---|---|---:|---:|---:|---:|---:|
| Luna low · map only | gpt-6-luna | 4 | $0.0080 | 3.1 s | 58672 | 1349 |
| Luna low · map + clearance | gpt-6-luna | 4 | $0.0076 | 1.6 s | 59116 | 350 |
| Astra medium · map only | gpt-6.2-astra | 4 | $0.5942 | 3.1 s | 58776 | 182 |
| Astra medium · map + clearance | gpt-6.2-astra | 4 | $0.5997 | 3.2 s | 59220 | 208 |

The protocol records ordered image hashes, request schemas, prompts and scale thresholds. Each saved receipt contains the request binding, provider IDs, usage and output. The replay validates all 16 receipts and reconstructs the same sealed judgments without opening a connection. Replay from the repository root with `.venv-visual-agents/bin/python -m forecast_agents.clearance_challenge_run replay`. Substitute `score` to recompute the metrics and report offline.

[Protocol](protocol.json) · [Cases](cases.json) · [Geometry keys](keys.json) · [Sealed responses](frozen_responses.json) · [Full results](results.json)
