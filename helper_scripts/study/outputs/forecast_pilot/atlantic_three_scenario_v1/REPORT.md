# Two or three scenarios for estimating the effect of longer report gaps?

A live Luna analyst chose three of eight aircraft–wind combinations for each of eight previously evaluated Bluebird profiles. The target is how much more a long reporting gap affects horizontal forecast error during a turn than during straight flight. The score is the absolute difference between this effect averaged over the selected cases and over all eight. Smaller values mean the selection better represents the experiment.

| Selection | Two scenarios, prior run | Three scenarios, new run |
|---|---:|---:|
| Luna with first reader | 89.4 m | 129.0 m |
| Luna with selective Astra advice | 42.2 m | 97.0 m |
| Uniform random selection, exact expectation | 143.9 m | 135.3 m |

The three-choice analyst received the original specialist proposals, maps, and signed clearances. The selective policy included the archived second opinion for the same two profiles that originally triggered review. The other six profiles shared a single decision between policies. The original specialists recommended pairs. The new analyst could replace any recommendation when choosing three. Each request excluded realized outcomes. The original profiles had already been evaluated, so this is a retrospective comparison. The choice budget, instructions, and individual model calls differ between runs.

Selective review reduced mean three-choice loss by 32.1 m. In one Gander–Shanwick profile the analyst replaced a westbound gust case with an eastbound gust case and retained both steady-wind cases. Loss fell from 371.1 m to 114.5 m. Seven profiles tied, six by design. The exploratory 95% interval for selective minus first-reader loss was −96.2 to 0.0 m resampling within boundaries. A single changed decision cannot establish a general consultation benefit.

The selective three-choice analyst covered both directions and both winds on all eight profiles. It retained a matched steady and gust comparison for the same aircraft only once. It beat the expected random triplet on every profile but beat the original selective pair only once. Uniformly adding a third case to the prior selective pair averaged 111.1 m. The original pair remains the stronger observed result.

Ten new GPT-6 Luna calls at low reasoning effort cost an estimated $0.02309 from provider usage and the study's recorded token prices. The readings from Astra were reused. Both previous balance-related rejections are preserved separately. Offline replay reproduced the same choices and scores. The independent check rebuilt the signed effects from the four Bluebird error cells and enumerated 56 triplets per profile.

[Prior experiment](../atlantic_mixed_panel_routing_v1/REPORT.md) · [Live decisions](live_analyst_choices.json) · [Paired results](live_analyst_results.json) · [Independent audit](triplet_audit.json) · [Protocol](protocol.json)

## Offline vote comparison

The follow-up reused eight previously evaluated simulated profiles and the original issue-time specialist recommendations. Each specialist had recommended two candidates. The offline selector ranked the eight candidates by independent endorsements and chose three. Ties were broken using the hash of the profile and candidate identifiers, independently of outcomes. On 5 of eight profiles the control arm had a tie at the last slot. The method assigns three places jointly. The random-addition control instead preserves the original final pair.

| Selection rule | Mean absolute discrepancy from the eight-scenario mean (metres) |
|---|---:|
| Specialist votes, three choices | 96.2 |
| Specialist votes including selective second review | 96.2 |
| Uniform random three of eight (all 56 triplets) | 135.3 |
| Uniform random three covering both wind conditions (48 triplets) | 140.3 |
| Original analyst pair plus one random remaining candidate | 122.2 |
| Original selective-review pair plus one random remaining candidate | 111.1 |

The score measures how well the selected scenarios represent the full panel's mean signed effect of report gaps on turning forecasts. Lower is better. Selective review changed 0 of eight triplets under this voting rule. No result here measures a benefit on fresh profiles or a general advantage from increasing the budget. The previous two-choice experiment used a different final decision rule.


[Archived vote selections](archived_votes_choices.json) · [Vote scores](archived_votes_results.json)

## Reproduction

Run from the project root. Both commands use saved receipts.

```sh
.venv-visual-agents/bin/python -m forecast_agents.three_scenario_selection replay
.venv-visual-agents/bin/python -m forecast_agents.audit_three_scenarios
```
