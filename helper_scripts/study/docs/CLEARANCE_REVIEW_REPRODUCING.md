# Reproduce the Bluebird clearance-review study

Run these commands from `helper_scripts/study` in the research checkout. Use Python 3.12 with `forecast_agents/visual_sdk_requirements.txt` and `requirements.txt`. The saved API responses are sufficient for offline replay. The original route-intent study and the submitted report are available in the repository history.

```sh
python tests/test_clearance_review.py
python -m forecast_agents.review_decisions replay
python -m forecast_agents.review_evaluation
python -m forecast_agents.audit_clearance_review
git diff --exit-code -- outputs/forecast_pilot/clearance_review_v1
```

The replay reconstructs each prompt with the same evidence, verifies the output schema, and checks the receipts. The evaluator checks the frozen inputs, reviews and costs before loading target positions. It scores the lead analyst, the lead after receiving specialist proposals, and the exact numerical baselines on identical targets.

The published study contains the case registry, four pilot receipts, all issued menus, forecast arrays and assigned log entries, the frozen review decisions and original API receipts, and the realized Bluebird targets. Only the serialized issue-time menus went into prompts.

## Regenerate the simulator inputs and targets

Use the pinned simulator interpreter and the visual-study Python environment described in the [route-intent reproduction guide](ROUTE_INTENT_REPRODUCING.md). From the research study directory:

```sh
"$BLUEBIRD_PYTHON" -m forecast_agents.review_panels register
"$BLUEBIRD_PYTHON" -m forecast_agents.review_panels pilot --workers 4
"$BLUEBIRD_PYTHON" -m forecast_agents.review_panels issue --workers 8
python -m forecast_agents.review_decisions replay
"$BLUEBIRD_PYTHON" -m forecast_agents.review_panels targets --workers 8
python -m forecast_agents.review_evaluation
python -m forecast_agents.audit_clearance_review
```

In an issue-only copy, run `python -m forecast_agents.review_forecasts` after the issue stage to rebuild the fixed conditional forecasts. This command checks that targets are still absent. The archived evaluation command uses the published frozen predictions. Bluebird target regeneration verifies that the new full trajectories agree with the issue evidence before publishing their endpoints.

The original live run used GPT-6 Luna at low effort through the pinned SDK. The study has one live round of matched decisions. `python -m forecast_agents.review_decisions preflight` computes the upper bound for an eligible matched batch. A submitted live batch cannot dispatch again after target release. Failed or interrupted requests retain their reservation.
