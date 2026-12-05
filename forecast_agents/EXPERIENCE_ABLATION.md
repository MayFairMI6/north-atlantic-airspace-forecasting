# Does verified experience improve scenario selection?

The same three GPT-6 Luna specialists select one aircraft and wind condition from an eight-candidate North Atlantic simulation panel. Each choice stands in for the panel’s signed interaction between long reporting gaps and a 20-degree route change. A useful choice estimates the panel mean closely. Flight data in this comparison come from Bluebird; report timing patterns come from recorded OpenSky development windows. No controller, commercial flight or live traffic outcome was evaluated.

## Read the comparison

Open [the results](../outputs/forecast_pilot/atlantic_experience_ablation_v1/REPORT.md), then open the paired exchanges for the same trial. Each exchange shows the actual team-visible source cards, two independent proposals, two handoffs, the analyst’s challenge, the chosen specialist’s reply and the analyst’s final selection. The API receipts beside the exchanges include the complete requests, responses, token counts and estimated spend. The [protocol](../outputs/forecast_pilot/atlantic_experience_ablation_v1/protocol.json) locks the two-sided primary comparison and thresholds.

The scenario specialist evaluates aircraft and wind forcing; the surveillance specialist considers reporting gaps and possible gaps in the evidence. They propose independently. The analyst sees both proposals, directs a challenge to one specialist and selects one representative scenario after that reply. Both groups follow exactly this sequence. Both have the same four external literature/documentation cards per role. The experience group also sees the three previously reproduced development records. Neither group can inspect any fresh panel score before its choice. The evaluation waits for all 16 decisions to be frozen before revealing any candidate outcome. There is no learning or memory writeback on test cases.

Both groups use GPT-6 Luna, low reasoning, a maximum of 2,048 output tokens per request, five responses per case, a $0.06 per-case spending ceiling, explicit provider caching with no breakpoints, and identical-request local replay. Additional memory increases input length; equal ceilings do not imply equal actual cost. A separate destination is required for a genuinely new model trial.

## Reproduce and audit

From the research repository root, with the scientific Python environment:

```sh
local-results/twin-score-env/bin/python -m forecast_agents.experience_ablation --score
local-results/twin-score-env/bin/python -m forecast_agents.experience_ablation
```

The first command recomputes the numerical panels after verifying frozen decisions, and checks the numerical files against the saved outputs. The second regenerates the report from the receipts. Both work without API credentials or paid requests. The paired result is descriptive of the constructed profile panels and one model realization per arm per profile; differences in exchange quality alone do not establish better choices.

[Three-agent workflow](experience_ablation.py) · [Fresh Bluebird profiles and numerical oracle](experience_ablation_lab.py) · [Paired analysis](experience_ablation_report.py)
