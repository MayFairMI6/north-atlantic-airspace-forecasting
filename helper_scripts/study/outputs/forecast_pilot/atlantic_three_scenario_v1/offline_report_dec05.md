# Three scenarios per Bluebird profile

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

A separate live analyst implementation receives the original maps, numerical clearances and archived advice and can choose any three candidates. The provider returned HTTP 429 with credit_balance_exhausted for the existing key, including when explicitly supplying the prior billing organization. No new live analyst decision was produced. Failed receipts were retained. Run the offline replay with the project's visual-agent Python environment and `-m forecast_agents.three_scenario_selection offline`.

[Choices](archived_votes_choices.json) · [Scores by profile](archived_votes_results.json) · [Protocol](protocol.json)
