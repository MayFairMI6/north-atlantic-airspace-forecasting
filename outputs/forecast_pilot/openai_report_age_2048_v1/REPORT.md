# Six-request forecast reliability check

Raising the output allowance from 512 to 2,048 tokens changed scoreable requests from 2/6 to 6/6. All requests used the same simulated E1 flight, issue minute 20, target minute 30, GPT-6 Luna with low reasoning effort, and the two original prompts. The six original request bodies were verified before dispatch. Each pair differs only in max_output_tokens.

| Report age | Constant velocity error (km) | Frozen flow error (km) | Concise error (km) | Concise radius (km), inside? | Two-example error (km) | Two-example radius (km), inside? |
|---|---:|---:|---:|---|---:|---|
| 0 min | 1.90 | 2.28 | 1.26 | 2.00, yes | 1.26 | 2.00, yes |
| 5 min | 3.71 | 5.57 | 0.99 | 3.00, yes | 1.00 | 4.00, yes |
| 10 min | 6.14 | 9.49 | 1.36 | 5.00, yes | 10.91 | 10.00, no |

Completion by prompt: concise 2/3 → 3/3; two-example 0/3 → 3/3. A valid response must contain finite along-heading and cross-heading corrections and a nonnegative finite radius. Each valid error and coverage flag was checked against the saved endpoint. Flow uses the original pilot’s seed-17 estimate.

Returned usage: 2,223 input and 3,370 output tokens, including 3,157 reasoning tokens. Estimated rerun cost USD 0.00190730; cumulative USD 0.00358660 against the USD 1 pilot ceiling. Six attempts, zero retries and zero Google requests.

The completion milestone passed on this one endpoint. Independent flight profiles are the next evaluation; neither prompt quality nor 80% spatial coverage can be established here.

Rescore the cached responses offline with `local-results/twin-score-env/bin/python scripts/pilot_openai_report_age.py --output-limit 2048`. [Original pilot](../openai_report_age_pilot_v1/REPORT.md) · [Scores](scores.json) · [Preflight](preflight.json)
