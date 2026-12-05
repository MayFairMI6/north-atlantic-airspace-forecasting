# Forecasting the same Bluebird aircraft with older position reports

Six OpenAI Responses requests used GPT-6 Luna at low reasoning effort, capped at 512 output tokens per request. They used the same E1 flight, profile 0 and gusts on the New York Oceanic East–Santa Maria simulated boundary. Issue was minute 20 and target was minute 30. At ages 0, 5 and 10 minutes, the three reported minutes were (10,15,20), (5,10,15) and (0,5,10). Only scoring saw the target at 35.34679° N, 39.13175° W.

## Horizontal endpoint error in kilometres

| Latest report age | Constant velocity | Historical resampling | Frozen flow | Luna concise | Luna with examples |
|---|---:|---:|---:|---:|---:|
| 0 min | 1.90 | 1.72 | 2.28 | 1.27 | Incomplete |
| 5 min | 3.71 | 4.06 | 5.57 | 2.38 | Incomplete |
| 10 min | 6.14 | 6.22 | 9.49 | Incomplete | Incomplete |

The concise prompt completed 2 of 3 requests. Both completed disks included the simulated endpoint (5.00 km and 3.00 km radius at ages zero and five minutes). The prompt with two worked corrections from the first two source development records completed 0 of 3. In each incomplete request, the API reported that all 512 output tokens were reasoning tokens. No retries or substitutions contributed to the scores. The two valid forecasts were independently rescored in east/north coordinates and verified within two metres, allowing for rounding of the request data.

The scripts rebuilt the established FlowATC-based model under its frozen fit and calibration checks. The table uses the replay’s model seed 17 and a common 32-draw noise sequence reset for each report age. The previously exported replay sampled noise as part of a larger batch. This pilot’s flow point estimate can therefore differ for the same history. Source regions and their radii were kept fixed for the three local baselines. One target observed under three masks cannot establish calibration, generalization, or a prompt ranking.

## Usage and reproduction

Six attempted requests, 2,223 input tokens and 2,914 output tokens, including reasoning. Estimated token cost at published standard prices was USD 0.00167930. API usage reported zero cached input tokens and zero cache writes. The exact six input payloads and responses are cached beside this report. No Google requests. No personal billing details or credentials are included.

From the repository root run `local-results/twin-score-env/bin/python scripts/pilot_openai_report_age.py` to rebuild local baselines and rescore cached responses without network calls. [Forecast script](../../../scripts/pilot_openai_report_age.py) · [Machine-readable scores](scores.json) · [Original benchmark](../oceanic_twin_cadence_v1/REPORT.md) · [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-6-luna)
