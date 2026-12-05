# North Atlantic forecast agents

A researcher can ask how a boundary-crossing forecast changes if the latest aircraft report is ten minutes old. The experiment uses Bluebird's archived steady-wind aircraft E1 at two simulated crossings. In each view the forecast is issued at minute 20 for minute 30. Only the observation times change. The three-agent team uses the same local numerical tools as the single-agent control. These API roles audit frozen results; they do not move a live aircraft or forecast with text.

## Inspect in Visual Studio Code

Open [Atlantic Forecast Agents.code-workspace](Atlantic%20Forecast%20Agents.code-workspace) from Visual Studio Code’s File menu, or open the parent `transatlantic-twin` folder. The workspace lists source, original crossings and held-out results side by side. Start with [role instructions](roles.py), [tool access by phase](experiment.py), [the API experiment](run.py), then [evidence retrieval](evidence.py) and [independent grading](evaluation.py). [OpenAI transport](transport.py) owns the local function-call request, usage receipts and spending checks. All roles use the existing GPT-6 Luna Responses API with low reasoning effort. The local application owns the message handoffs and state. Both architectures follow the same evidence-release order. Tool selection is constrained by the available phase; this tests bounded API workflows.

The initial question is identical for both arms. The experiment agent selects an archived case and asks the observer a question. The observer retrieves the two views and sends its findings to the analyst. The analyst registers the predictions from all three numerical methods for both views, then requests the realized endpoint and scores both. The single agent completes the same evidence steps without two handoffs. The first pair of profiles had been used in an earlier API study. The holdout chooses different archived profiles before obtaining new architecture answers. Each flight contributes one true endpoint regardless of how many views or agents score it.

## Run

From the project root, inspect a completed comparison offline:

```sh
python3 -m forecast_agents.run
```

The saved numerical input can be independently rebuilt using the existing scientific Python environment:

```sh
local-results/twin-score-env/bin/python -m forecast_agents.distributions
local-results/twin-score-env/bin/python -m forecast_agents.holdout --build
python3 -m forecast_agents.audit
python3 -m forecast_agents.audit outputs/forecast_pilot/atlantic_agent_holdout_v1/agents
python3 -m unittest discover -s forecast_agents -t .
```

For a new paid comparison, configure the existing authorized OpenAI key and organization privately in the environment and use `python3 -m forecast_agents.run --live --out outputs/forecast_pilot/atlantic_agents_replication`. For the two preselected holdouts use `--holdout` with `--live` and its own output directory. The runner reserves at most $0.06 per arm and case ($0.24 across four runs per cohort) against the project’s $1 ceiling. It saves usage and attempt records. Running with the same completed destination resumes from its receipts. A failed or interrupted live call must be inspected before another experiment is dispatched.

## Artifacts

[Comparison folder](../outputs/forecast_pilot/atlantic_agent_comparison_v1/) contains the full exchange, role handoffs, function arguments and returns, structured final response, independent checks, and API usage by boundary and arm. Inspect [the geographic layers](../outputs/forecast_pilot/atlantic_agent_comparison_v1/distributions/atlantic_forecasts.geojson) in a GeoJSON-capable map viewer, filtering by case, age and method. Each endpoint has equal empirical weight within its fitted seed. The circle is a source-calibrated nominal 80% region for that fit. The fraction of endpoint draws in a map area and the empirical test coverage of a region answer different questions. The sphere-to-plane projection follows the archived scorer.

[Archived benchmark](../outputs/forecast_pilot/boundary_age_v1/REPORT.md) · [original Bluebird simulator conditions](../outputs/forecast_pilot/oceanic_twin_cadence_v1/protocol.json) · [methodological anchor](https://arxiv.org/abs/2609.16528)

### Held-out comparison

The [preselected protocol](../outputs/forecast_pilot/atlantic_agent_holdout_v1/protocol.json) fixes two different simulated flight profiles, Gander–Shanwick profile 1 and New York Oceanic East–Santa Maria profile 2. [Holdout evidence code](holdout.py) reconstructs their forecast inputs, draws, scoring endpoint and checksums. The [holdout ledger](../outputs/forecast_pilot/atlantic_agent_holdout_v1/manifest.json) identifies the source evidence. For each architecture the returned structured answer is graded independently of the language model by [the evaluator](evaluation.py). The free-text interpretation is available alongside the scores for human review.

Read the [combined report](../outputs/forecast_pilot/atlantic_agent_comparison_v1/REPORT.md) for the actual exchanges, arm-by-arm charges and paired results. To refresh that report offline, run `python3 -m forecast_agents.report`. [Workflow replay](audit.py) checks all saved tool results, release order, handoff attribution and grades against the source files. Run it for both folders using the commands above.

## Literature-grounded specialist autonomy

The [specialist guide](SPECIALIST_GUIDE.md) documents decision rights, the numerical interaction experiment, and the verified experience store. [Read the measured decisions](../outputs/forecast_pilot/atlantic_specialist_autonomy_v1/REPORT.md) or inspect the [prompt and replay cache policy](CACHE_POLICY.md).

The [fresh-profile experience ablation](EXPERIENCE_ABLATION.md) compares the same three specialists with external literature alone and with additional verified development experience. It reports numerical selection quality, paired exchanges and itemized costs.

## Vision and advisor experiment

The [map reader](map_reading.py) uses the [OpenAI Agents SDK adapter](visual_sdk.py) with the same simulation evidence presented as one image, three ordered images, or numerical map values. The frame-specific aircraft observations come from Bluebird; the three regions come from the existing constant-velocity, residual-resampling and FlowATC-based methods. Map scores describe interpretation of the display. A supervised role can abstain when the map gives no evidence of a future maneuver.

Select [the study workspace](Atlantic%20Forecast%20Agents.code-workspace) in Visual Studio Code and use the **Visual map benchmark** and **SDK consultations** folders to inspect the inputs, responses, offline scoring and costs. For every map reading the `runs/<case>/<model>/<condition>/` folder contains the locally verified response and its SDK request receipt. The API sends actual image bytes for the visual conditions; the stored receipt keeps the image hashes and dimensions. Each window has a separate file for each timestamp. The [frame renderer](visual_frames_render.py) draws the frozen coordinates; the layout preview is excluded from the benchmark.

A qualifying reader can be used as an advisor by the fast Luna lead with `Agent.as_tool()`. The [crossed consultation experiment](visual_decisions.py) tests optional versus mandatory advice and ordered images versus the same map measurements. The manager retains the final choice. The simulator and scoring code own the outcome lock. All source selections, numerical regions, provider calls and final decisions can be audited independently.

To recompute the first study without paid calls, run these in the repository root using the installed isolated environment:

```sh
.venv-visual-agents/bin/python -m forecast_agents.map_reading score
.venv-visual-agents/bin/python -m forecast_agents.map_reading gate
.venv-visual-agents/bin/python -m forecast_agents.map_reading_report
```

The pinned SDK environment is recorded in [visual_sdk_requirements.txt](visual_sdk_requirements.txt). A fresh live experiment uses separate receipts and requires explicitly configured API credentials. The gate requires all applicable fields correct on at least ten of twelve ordered cases and zero unsupported claims of observing future movement.

The map itself uses a small elapsed clock and sector labels. The [frame captions and individual map links](../outputs/forecast_pilot/atlantic_visual_reading_v1/CAPTIONS.md) identify the Bluebird source. Two first-stage requests were interrupted before a provider response or token receipt was saved. The [replacement ledger](../outputs/forecast_pilot/atlantic_visual_reading_v1/interruption_recovery.json) binds the two explicitly approved replacement requests to the original receipts; their original charges remain unknown.

The two decision rounds on 12 fresh Atlantic profiles are complete. The [four-condition decision report](../outputs/forecast_pilot/atlantic_visual_decisions_v1/scoring/REPORT.md) records loss, consultations, changes of mind, time and estimated cost. The first-stage tie assigned Luna to the specialist role in all four conditions. All 96 final pairs included opposite directions. A [post-hoc check](../outputs/forecast_pilot/atlantic_visual_decisions_v1/scoring/posthoc_direction.json) enumerates the eight cross-wind opposite-direction pairs per profile; use the preregistered 16-pair wind-stratified rule for the primary comparison. The [complete receipt and geometry verification](../outputs/forecast_pilot/atlantic_visual_decisions_v1/scoring/independent_verification.json) can be regenerated offline:

```sh
.venv-visual-agents/bin/python -m forecast_agents.verify_visual_study
.venv-visual-agents/bin/python -m forecast_agents.visual_direction_check
```

[Interactive study map inputs and provenance](../outputs/forecast_pilot/atlantic_visual_decisions_v1/CAPTIONS.md) · [Current paper](../report/north_atlantic/Venkatesan_report.pdf)
