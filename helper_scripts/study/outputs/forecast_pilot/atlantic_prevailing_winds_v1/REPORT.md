# Does the harder flight direction follow the prevailing wind?

This follow-up changes **one meteorological factor**: the horizontal background wind from initialization to target. It uses the same 24 Bluebird profiles and both archived steady/gust settings. The original wind is (18, −4) m/s east/north, the opposite wind is (−18, 4), and the crosswind is (0, √340). The three regimes have equal magnitude. Both the simulator background and the numerical forecast field use the assigned regime. The gust innovations and reporting schedules are held fixed. This is a controlled sensitivity study, not a forecast of observed ocean weather. Contrast the [post-issue warning experiment](../atlantic_wind_pair_v1/REPORT.md), which instead gives different warnings about the same observed history.

## Where endpoint errors accumulated

Mean horizontal endpoint error is averaged over straight/turn and long/typical reporting-gap conditions and then within heading and profile. Each of the 24 profiles gets equal weight.

| Wind throughout the flight | Eastbound (km) | Westbound (km) | Higher-error direction |
|---|---:|---:|---|
| Original | 23.43 | 5.02 | East on all 24 profiles |
| Opposite | 9.33 | 17.97 | West on all 24 profiles |
| Northward crosswind | 16.00 | 11.51 | East on all 24 profiles |

The reversal switched the higher-error heading in all 24 matched profiles. The two worst cases per profile also switched from eastbound to westbound in every panel. Under pure crosswind the mean east–west difference still measured 4.49 km. The prescribed wind alters the ranking; it does not explain every directional difference. East and west are nominal route bearings. This study does not isolate the effect of heading from every other geometric difference in these scripted routes.

## Selecting three representative cases

A second outcome is the signed **effect of reporting gaps on turning error**. Researchers select three of eight aircraft–wind cases to estimate its full-panel mean. The table shows mean absolute estimation error, in metres, using the same direction-weighted estimator for each selector. A subset missing a populated direction falls back to equal weights.

| Rule for selecting three | Original | Opposite | Crosswind |
|---|---:|---:|---:|
| Uniform random | 57.80 | 33.79 | 55.16 |
| Direction-balanced | 10.52 | 11.08 | 11.37 |
| Dominant head/tail/crosswind category | 10.52 | 11.08 | 55.16 |
| Airspace specialist policy | 9.50 | 8.94 | 11.06 |
| Surveillance specialist policy | 7.83 | 8.81 | 10.48 |
| Combined specialist policies | 8.16 | 8.45 | 10.50 |

The two specialist rules were independently written by blinded Codex workers using issue-time geometry, flight level and wind attributes. A fixed lead rule combined their ranks across all 56 triplets. No new profile-specific language-model replies or paid API calls were used. The policies were frozen before new outcomes were opened. The original regime reuses previously analyzed profiles; the alternative regimes rerun those profiles from initialization. This is a matched follow-up rather than an independent sample of new routes.

The direction and dominant wind-exposure selectors are exactly equivalent on these opposing routes in the original and opposite winds: the two direction groups are simply renamed. Pure crosswind places every candidate in one exposure category, so all 56 subsets tie. With exposure weights instead of direction weights this yields ordinary random sampling (120.55 m). Distinguishing left from right crosswind restores exactly the direction partition in every regime.

The combined specialist policy averaged 1.95 m less error than direction selection (paired 95% interval for combined minus direction −4.02 to +0.43 m). Averaging regimes and then resampling paired profiles within site and direction mix preserves dependence. This experiment supports a wind effect on the heading ranking. It provides no clear advantage for specialist coordination against direction balancing.

## Reproduction

From the study directory, with Python and NumPy, run `python -m forecast_agents.prevailing_selection score` and `python -m forecast_agents.audit_prevailing_selection --numpy-intervals`. No credentials are required. To regenerate tracks, use the visual-study environment and set `BLUEBIRD_PYTHON` to the pinned Bluebird 0.4.0 interpreter. Run `python -m forecast_agents.prevailing_wind_panels issue --workers 4`, `python -m forecast_agents.prevailing_selection prepare`, then `python -m forecast_agents.prevailing_wind_panels outcomes --workers 4 --freeze outputs/forecast_pilot/atlantic_prevailing_winds_v1/selections.json --freeze-sha256 76501c1e4aed1d0fa8be2e55687f3900f0b2860b2ff5a0b36f25877a02e1fb47`. Keep the archived source study in place for its exact original-wind controls and simulation recipes.

All 24 profiles met the matched-history and maneuver checks. The audit recomputes the comparisons from 2,304 archived error-cell values (768 per regime), checks the selection seal and registry, and verifies the full scorecard and bootstrap. A second simulator pass reproduced the released outcomes. 

[Protocol](protocol.json) · [Issue evidence](issue.json) · [Selections](selections.json) · [Error cells](error_cells.json) · [Scores](results.json) · [Independent audit](independent_audit.json)
