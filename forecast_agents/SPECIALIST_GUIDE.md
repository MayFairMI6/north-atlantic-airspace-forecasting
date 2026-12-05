# North Atlantic specialist experiment

The experiment asks whether a longer gap between aircraft reports changes ten-minute forecast error more on a turning route than on a matched straight route. The specialists choose and justify the design. The local numerical engine creates the forecasts and scores them against Bluebird simulator positions. Recorded Gander–Shanwick OpenSky development data provide the three-report timestamp histories. [Scenario engine](scenario_lab.py) · [Timestamp source](../outputs/forecast_pilot/nat_boundaries_v1/REPORT.md)

## How the design is chosen

- The **airspace specialist** chooses an eligible boundary, aircraft, and wind regime. The stage fixes the available profile pair and constrains the transfer boundary.
- The **surveillance specialist** chooses the upper quartile or upper decile of the eligible latest-gap distribution. The typical gap range uses the 40th through 60th percentiles.
- The **forecast analyst** selects horizontal endpoint error, energy score, or absolute error in signed boundary distance as the primary loss. The analyst can ask one specialist to revise its own proposal and can precommit a sensitivity check with another schedule seed. [Role and decision contracts](specialist_roles.py)

The team’s first two proposals are prepared independently and handed to the analyst. One API agent carries out the same specialties with access to its earlier decisions and evidence. A fixed workflow uses predeclared choices. Both API workflows use the same model. An OpenAI function call lets a role choose a query for the local evidence library, and the runner returns source cards for that role’s decision. Each workflow commits its design before the stage releases any numerical outcome. The saved exchange records the queries, handoffs, proposed settings, and analyst decision. [Runner and release order](specialist_run.py) · [Evidence library](specialist_library.py)

## What the experiment measures

The issue time is minute 25, the target is minute 35, and the last of three reports arrives exactly at issue. The engine pairs eight typical and long-gap histories whose earlier intervals differ by at most 30 seconds. The straight and 20-degree turning routes share their pre-issue tracks, starting distance, speed, aircraft, and wind forcing. Both routes use each report schedule. The engine computes forecasts from the censored history, then looks up the simulated outcomes and verifies the realized turn. The score table covers two-report constant velocity, residual resampling, and a heading-aligned flow model with its original source calibration. [Simulation and scoring](scenario_lab.py)

For each method, subtract short-gap loss from long-gap loss on each route. The interaction is the turning route’s change minus the straight route’s change. A positive interaction means the long-minus-short change is larger on the turning route. The two route-level changes show whether either loss actually rose. Disk hit rates and areas describe the nominal 80% regions. The 32 scored windows share two simulated endpoints, so these comparisons describe the selected routes and schedules. A repeat with a different schedule seed is a timing sensitivity check. [Independent assessment](specialist_assessment.py)

## Development and transfer

Development uses the 405 km, 445 kt pair. A development result enters the local evidence library only after a fresh process reproduces its complete numerical receipt and the library verifies its source and recomputes its recorded contrasts. Transfer uses the 405 km, 460 kt pair at the boundary opposite the team’s development choice. All workflows receive the same read-only snapshot. The transfer analyst records whether to apply, challenge, or defer the prior experience. The runner verifies the snapshot hash after transfer. [Memory checks](specialist_library.py) · [Stage protocol](specialist_run.py)

## Run and inspect

Open the [VS Code workspace](Atlantic%20Forecast%20Agents.code-workspace) to browse the source and the [result folder](../outputs/forecast_pilot/atlantic_specialist_autonomy_v1/). When the run is complete, `REPORT.md` summarizes the choices, effects, independent grades, and API usage. Within each stage and workflow, `exchange.json`, `study.json`, and `result.json` contain the evidence trail, numerical result, and assessment.

Run these commands from the `transatlantic-twin` project root. The first reads the completed report. The second recomputes one saved design locally and writes `reproduced.json` in its folder. The third runs the offline test suite. Fresh simulator pairs use the pinned Bluebird 0.4.0 environment. Set `BLUEBIRD_PYTHON` to that environment’s Python interpreter if it is installed elsewhere.

```sh
local-results/twin-score-env/bin/python -m forecast_agents.specialist_run
local-results/twin-score-env/bin/python -m forecast_agents.specialist_run \
  --verify-one outputs/forecast_pilot/atlantic_specialist_autonomy_v1/development/fixed
local-results/twin-score-env/bin/python -m unittest discover -s forecast_agents -t .
```

A new API run uses the configured `OPENAI_API_KEY` and `OPENAI_ORG_ID` and a separate output folder. The runner reserves up to $0.24 for the four paid workflows against the project’s $1 ceiling. The fixed workflow runs locally. [Usage and request checks](transport.py)

```sh
local-results/twin-score-env/bin/python -m forecast_agents.specialist_run --live \
  --out outputs/forecast_pilot/atlantic_specialist_replication
```

## Prompt and cache policy

[Read the cache policy](CACHE_POLICY.md) before launching a fresh comparison. Completed runs use verified local receipts. Fresh specialist runs send case-specific content after the stable role instruction and turn off implicit provider cache writes for this low-reuse workload. The [provider check](../outputs/forecast_pilot/atlantic_prompt_cache_check_v1/result.json) records one paid validation and one free local replay. The original autonomy experiment used the provider defaults. Job memory contains verified development results for later retrieval and is separate from either cache.
