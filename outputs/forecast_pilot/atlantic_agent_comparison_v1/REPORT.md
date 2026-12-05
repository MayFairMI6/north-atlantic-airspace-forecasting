# North Atlantic forecast agent comparison

The single agent and three-agent team answered the same question using frozen numerical forecasts and outcome records from Bluebird simulations. Both used GPT-6 Luna with low reasoning effort, a limit of 2,048 output tokens per response, and up to 12 requests and $0.06 per workflow and profile. Both inspected observations and registered forecasts from both views before the application released the simulated endpoint for scoring.

The 8 completed workflow runs used 58 OpenAI requests, cost an estimated $0.017414150, and took 93.498 seconds in summed per-arm time. The three-agent workflow adds two role handoffs. Each profile contributes one matched workflow pair and one simulated endpoint.

The age-0 view uses reports at minutes 10, 15, and 20. The age-10 view uses reports at minutes 0, 5, and 10. Both views issue the forecast at minute 20 and score the same minute-30 endpoint. The lead from the latest available report grows from 10 to 20 minutes.

These are descriptive tests of how faithfully each workflow handled archived evidence. The deterministic checks cover structure, timing, numerical results, and explicit flags about the evidence. A human review is needed to judge the accuracy, clarity, and nuance of the free-text interpretations. The repeated views of a single endpoint describe one simulated flight. The observed disk hits provide no population calibration or live-flight validation.

Pricing estimates use returned token counts at standard rates. Cache writes are a subset of input tokens, and reasoning tokens are included in output tokens. Each table separates OpenAI requests from function calls made by the local application. [Archived scoring study](<../boundary_age_v1/REPORT.md>)

## Initial archived profiles

The single agent passed every check on 2/2 profiles and the three-agent workflow on 2/2. Giving each profile equal weight, the three-agent minus single-agent differences were +0.00 percentage points in checks passed, +0.0005969675 USD, and +3.5895 seconds. [Paired comparison data](<comparison.json>)

| Paired profile | Workflow | Checks | OpenAI requests | Local tools | Input tokens | Output tokens | Cache-write tokens | Reasoning tokens | Estimated USD | Elapsed s | Evidence |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| New York–Santa Maria, profile 7 | Single agent | 47/47 | 7 | 8 | 11,456 | 1,132 | 8,596 | 103 | 0.001926500 | 10.624 | [usage](<new_york_santa_maria/single/usage.json>) · [answer](<new_york_santa_maria/single/final.json>) · [checks](<new_york_santa_maria/single/result.json>) |
| New York–Santa Maria, profile 7 | Three agents | 47/47 | 8 | 10 | 14,568 | 1,360 | 12,511 | 111 | 0.002449575 | 13.934 | [usage](<new_york_santa_maria/team/usage.json>) · [answer](<new_york_santa_maria/team/final.json>) · [checks](<new_york_santa_maria/team/result.json>) |
| Gander–Shanwick, profile 3 | Single agent | 47/47 | 6 | 8 | 10,593 | 1,068 | 7,192 | 62 | 0.001655470 | 9.063 | [usage](<gander_shanwick/single/usage.json>) · [answer](<gander_shanwick/single/final.json>) · [checks](<gander_shanwick/single/result.json>) |
| Gander–Shanwick, profile 3 | Three agents | 47/47 | 8 | 10 | 14,675 | 1,391 | 11,314 | 116 | 0.002326330 | 12.932 | [usage](<gander_shanwick/team/usage.json>) · [answer](<gander_shanwick/team/final.json>) · [checks](<gander_shanwick/team/result.json>) |

**Chronological tool calls**

- **New York–Santa Maria, profile 7, single agent.** `load_scenario` → `observe(0)` → `observe(10)` → `forecast(0)` → `forecast(10)` → `reveal_outcome` → `score(0)` → `score(10)`. [exchange](<new_york_santa_maria/single/exchange.json>)
- **New York–Santa Maria, profile 7, three agents.** `load_scenario` → `handoff` → `observe(0)` → `observe(10)` → `handoff` → `forecast(0)` → `forecast(10)` → `reveal_outcome` → `score(0)` → `score(10)`. [exchange](<new_york_santa_maria/team/exchange.json>)
- **Gander–Shanwick, profile 3, single agent.** `load_scenario` → `observe(0)` → `observe(10)` → `forecast(0)` → `forecast(10)` → `reveal_outcome` → `score(0)` → `score(10)`. [exchange](<gander_shanwick/single/exchange.json>)
- **Gander–Shanwick, profile 3, three agents.** `load_scenario` → `handoff` → `observe(0)` → `observe(10)` → `handoff` → `forecast(0)` → `forecast(10)` → `reveal_outcome` → `score(0)` → `score(10)`. [exchange](<gander_shanwick/team/exchange.json>)

**Frozen forecast metrics**

The arrow shows the change from a current report to a report ten minutes old. Both workflows use these same frozen values. A disk hit fraction is the share of frozen fits whose nominal 80% disk contained that profile's endpoint. For New York–Santa Maria, profile 7, heading-aligned flow horizontal error changed by +8.06 km. For Gander–Shanwick, profile 3, heading-aligned flow horizontal error changed by +12.10 km.

| Paired profile | Method | Boundary error km | Horizontal error km | Energy score km | Nominal 80% disk area km² | Disk hit fraction |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| New York–Santa Maria, profile 7 | Two-report constant velocity | 3.85 → 3.54 | 25.39 → 30.13 | 25.39 → 30.13 | 1,844.64 → 1,844.64 | 0.00 → 0.00 |
| New York–Santa Maria, profile 7 | Source residual resampling | 2.07 → 0.01 | 24.39 → 28.26 | 19.74 → 19.17 | 1,498.27 → 1,498.27 | 0.00 → 0.00 |
| New York–Santa Maria, profile 7 | Source heading-aligned flow | 1.67 → 0.70 | 27.27 → 35.33 | 22.62 → 24.82 | 1,832.19 → 1,832.19 | 0.00 → 0.00 |
| Gander–Shanwick, profile 3 | Two-report constant velocity | 6.69 → 5.92 | 40.82 → 49.38 | 40.82 → 49.38 | 1,844.64 → 1,844.64 | 0.00 → 0.00 |
| Gander–Shanwick, profile 3 | Source residual resampling | 4.93 → 2.45 | 39.76 → 47.36 | 35.07 → 38.06 | 1,498.27 → 1,498.27 | 0.00 → 0.00 |
| Gander–Shanwick, profile 3 | Source heading-aligned flow | 4.53 → 1.57 | 42.81 → 54.91 | 38.11 → 44.29 | 1,832.19 → 1,832.19 | 0.00 → 0.00 |

## Preselected holdout profiles

The two profiles were selected before generating their agent answers. [Holdout protocol](<../atlantic_agent_holdout_v1/protocol.json>)

The single agent passed every check on 2/2 profiles and the three-agent workflow on 2/2. Giving each profile equal weight, the three-agent minus single-agent differences were +0.00 percentage points in checks passed, +0.0006366975 USD, and +3.5175 seconds. [Paired comparison data](<../atlantic_agent_holdout_v1/agents/comparison.json>)

| Paired profile | Workflow | Checks | OpenAI requests | Local tools | Input tokens | Output tokens | Cache-write tokens | Reasoning tokens | Estimated USD | Elapsed s | Evidence |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Gander–Shanwick, profile 1 | Single agent | 47/47 | 7 | 8 | 13,261 | 1,096 | 9,097 | 86 | 0.001983895 | 10.707 | [usage](<../atlantic_agent_holdout_v1/agents/gander_shanwick_p1/single/usage.json>) · [answer](<../atlantic_agent_holdout_v1/agents/gander_shanwick_p1/single/final.json>) · [checks](<../atlantic_agent_holdout_v1/agents/gander_shanwick_p1/single/result.json>) |
| Gander–Shanwick, profile 1 | Three agents | 47/47 | 8 | 10 | 16,656 | 1,540 | 13,269 | 264 | 0.002647805 | 14.168 | [usage](<../atlantic_agent_holdout_v1/agents/gander_shanwick_p1/team/usage.json>) · [answer](<../atlantic_agent_holdout_v1/agents/gander_shanwick_p1/team/final.json>) · [checks](<../atlantic_agent_holdout_v1/agents/gander_shanwick_p1/team/result.json>) |
| New York–Santa Maria, profile 2 | Single agent | 47/47 | 6 | 8 | 12,676 | 1,054 | 9,223 | 63 | 0.001907545 | 9.248 | [usage](<../atlantic_agent_holdout_v1/agents/new_york_santa_maria_p2/single/usage.json>) · [answer](<../atlantic_agent_holdout_v1/agents/new_york_santa_maria_p2/single/final.json>) · [checks](<../atlantic_agent_holdout_v1/agents/new_york_santa_maria_p2/single/result.json>) |
| New York–Santa Maria, profile 2 | Three agents | 47/47 | 8 | 10 | 16,392 | 1,344 | 13,014 | 101 | 0.002517030 | 12.822 | [usage](<../atlantic_agent_holdout_v1/agents/new_york_santa_maria_p2/team/usage.json>) · [answer](<../atlantic_agent_holdout_v1/agents/new_york_santa_maria_p2/team/final.json>) · [checks](<../atlantic_agent_holdout_v1/agents/new_york_santa_maria_p2/team/result.json>) |

**Chronological tool calls**

- **Gander–Shanwick, profile 1, single agent.** `load_scenario` → `observe(0)` → `observe(10)` → `forecast(0)` → `forecast(10)` → `reveal_outcome` → `score(0)` → `score(10)`. [exchange](<../atlantic_agent_holdout_v1/agents/gander_shanwick_p1/single/exchange.json>)
- **Gander–Shanwick, profile 1, three agents.** `load_scenario` → `handoff` → `observe(0)` → `observe(10)` → `handoff` → `forecast(0)` → `forecast(10)` → `reveal_outcome` → `score(0)` → `score(10)`. [exchange](<../atlantic_agent_holdout_v1/agents/gander_shanwick_p1/team/exchange.json>)
- **New York–Santa Maria, profile 2, single agent.** `load_scenario` → `observe(0)` → `observe(10)` → `forecast(0)` → `forecast(10)` → `reveal_outcome` → `score(0)` → `score(10)`. [exchange](<../atlantic_agent_holdout_v1/agents/new_york_santa_maria_p2/single/exchange.json>)
- **New York–Santa Maria, profile 2, three agents.** `load_scenario` → `handoff` → `observe(0)` → `observe(10)` → `handoff` → `forecast(0)` → `forecast(10)` → `reveal_outcome` → `score(0)` → `score(10)`. [exchange](<../atlantic_agent_holdout_v1/agents/new_york_santa_maria_p2/team/exchange.json>)

**Frozen forecast metrics**

The arrow shows the change from a current report to a report ten minutes old. Both workflows use these same frozen values. A disk hit fraction is the share of frozen fits whose nominal 80% disk contained that profile's endpoint. For Gander–Shanwick, profile 1, heading-aligned flow horizontal error changed by +10.97 km. For New York–Santa Maria, profile 2, heading-aligned flow horizontal error changed by +8.34 km.

| Paired profile | Method | Boundary error km | Horizontal error km | Energy score km | Nominal 80% disk area km² | Disk hit fraction |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Gander–Shanwick, profile 1 | Two-report constant velocity | 4.73 → 4.00 | 30.76 → 38.35 | 30.76 → 38.35 | 1,844.64 → 1,844.64 | 0.00 → 0.00 |
| Gander–Shanwick, profile 1 | Source residual resampling | 2.97 → 0.53 | 29.72 → 36.41 | 25.05 → 27.18 | 1,498.27 → 1,498.27 | 0.00 → 0.00 |
| Gander–Shanwick, profile 1 | Source heading-aligned flow | 2.66 → 0.55 | 32.68 → 43.66 | 28.01 → 33.06 | 1,832.19 → 1,832.19 | 0.00 → 0.00 |
| New York–Santa Maria, profile 2 | Two-report constant velocity | 0.04 → 0.31 | 2.07 → 6.90 | 2.07 → 6.90 | 1,844.64 → 1,844.64 | 1.00 → 1.00 |
| New York–Santa Maria, profile 2 | Source residual resampling | 1.83 → 3.85 | 2.24 → 6.53 | 2.24 → 5.00 | 1,498.27 → 1,498.27 | 1.00 → 1.00 |
| New York–Santa Maria, profile 2 | Source heading-aligned flow | 2.21 → 4.49 | 4.80 → 13.14 | 3.11 → 7.60 | 1,832.19 → 1,832.19 | 1.00 → 1.00 |

## New York–Santa Maria handoffs

The exchange records the two messages that moved the focal profile from setup to observation and then to forecast analysis. [Full exchange](<new_york_santa_maria/team/exchange.json>)

**Experiment → Observer**

> Case new_york_santa_maria; archived simulated paired crossing, focal E1 eastbound, steady weather, issue minute 20, target minute 30. Same flight ID in both views: new_york_santa_maria__p7__steady__E1. Please provide traffic observations separately from simulated evidence, specifically times relevant to the minute-30 target and the report/observation times for comparing age 0 versus age 10. No numerical forecast outputs were supplied in the transcript; identify any unavailable inputs rather than inferring them.

**Observer → Analyst**

> Observer supplied both timestamped views for the archived simulated case. Need forecasting analyst to provide the three numerical forecasts for issue 20, target 30, age 0 vs age 10; outputs are absent so far. Keep any future outcome sealed; report limitation if forecast tool unavailable. Distinguish simulated inputs/evidence from traffic observations; no live traffic data supplied.

## Inspect in Visual Studio Code

Open the `transatlantic-twin` folder. The files for [role prompts](<../../../forecast_agents/roles.py>), [tool ordering](<../../../forecast_agents/experiment.py>), [experiment execution](<../../../forecast_agents/run.py>), [independent checks](<../../../forecast_agents/evaluation.py>), [API usage and spending](<../../../forecast_agents/transport.py>) are under `forecast_agents`.

Rebuild this report from the project root to verify the saved request receipts, exchanges, and final answers. This command runs offline.

```sh
python3 -m forecast_agents.report
```
