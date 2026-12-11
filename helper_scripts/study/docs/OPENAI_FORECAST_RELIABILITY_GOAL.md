# Next milestone: six scoreable aircraft forecasts

Determine whether increasing Luna’s output allowance from 512 to 2,048 tokens yields six valid endpoint forecasts on the existing Bluebird E1 pilot. The saved 512-token run produced two scoreable forecasts in six attempts. The other four responses each reported max_output_tokens.

Use the six saved request payloads for the concise and two-example prompts at report ages of zero, five, and ten minutes. Issue remains minute 20 and the scoring target remains minute 30. Change only max_output_tokens. Verify this by comparing the request bodies before dispatch. Preserve the original artifacts and store the second run separately.

Count every attempt once, including incomplete responses. A valid result has finite along-heading and cross-heading corrections and a finite nonnegative radius. Score each valid forecast against the same held-out endpoint and report position error and whether the disk covered it. Present the FlowATC-based baseline and constant velocity alongside the results. Record token usage, cost, and any failure reasons. Preflight against the remaining cumulative $1 OpenAI pilot ceiling. Google requests: zero.

Advance to fresh flight profiles only if all six requests produce scoreable forecasts. Otherwise, use the recorded failure reasons to choose the next change before expanding. This milestone tests completion on one simulated flight. Forecast accuracy and calibration across flights require a separate held-out study.

[Original pilot and saved responses](../outputs/forecast_pilot/openai_report_age_pilot_v1/REPORT.md)

## Verified result

Six of six requests completed at 2,048 output tokens. [Paired results](../outputs/forecast_pilot/openai_report_age_2048_v1/REPORT.md) · [Fresh-profile selection and preflight estimate](../outputs/forecast_pilot/openai_report_age_2048_v1/next_profiles.json)

## North Atlantic agent architecture experiment

The interactive research workflow now has an experiment agent, an observation agent and a forecast analyst. The single-agent control used the same model, numerical tools, observation schedule and monetary limit. All eight runs passed the 47 structured checks on four simulated profiles, including two separately preselected held-out profiles. The three-role version exposes explicit handoffs; a single agent answered as accurately at lower cost and elapsed time on this set. Keep the single agent as the reference implementation for accuracy and use the team for examining how evidence passes between roles. The experiment does not measure user benefit or establish predictive calibration across live flights. [Comparison and receipts](../outputs/forecast_pilot/atlantic_agent_comparison_v1/REPORT.md) · [Source and inspection guide](../forecast_agents/README.md)

## Specialist knowledge, autonomy and caching

The three-role design now separates independent scenario and surveillance proposals from a collaborating analyst who owns the primary metric and replication decision. Twelve source-backed cards cover aviation evidence and modelling. Only development results reproduced in a fresh process enter persistent experience. The transfer analyst retrieved that experience and chose to challenge it with a prespecified schedule replication. The measured interaction changed sign on the transfer case. This supports retaining an evidence trail for specialist decisions, with no demonstrated population or architecture superiority. [Measured specialist results](../outputs/forecast_pilot/atlantic_specialist_autonomy_v1/REPORT.md) · [Cache policy](../forecast_agents/CACHE_POLICY.md) · [Cache validation](../outputs/forecast_pilot/atlantic_prompt_cache_check_v1/result.json)

## Fresh-profile test of verified experience

An eight-profile paired ablation compared the same three specialists with external literature alone and with the addition of three verified development memories. Each arm chose one of eight aircraft and wind combinations before any outcomes were computed. On the predeclared representativeness loss the means were 0.30378 km and 0.30541 km respectively. The experience arm won one profile, lost two and tied five (exact two-sided sign test on three non-ties, p = 1). Both teams chose steady wind every time. Keep memory available to interrogate assumptions and justify tests; improved scenario selection is unestablished. [Paired results, exchange excerpts and receipts](../outputs/forecast_pilot/atlantic_experience_ablation_v1/REPORT.md)

## North Atlantic map-reading and consultation result

Both readers passed every ordered map sequence; the tie selected GPT-6 Luna. All 96 scenario choices were frozen before scoring. Optional consultation was used in every available case. Scores did not distinguish ordered maps from numerical evidence on average, and the advisor overcalled forecast-region intersections on maps. Use local geometry to check intersection claims before interpreting their significance. [Map results](../outputs/forecast_pilot/atlantic_visual_reading_v1/REPORT.md) · [Decision results](../outputs/forecast_pilot/atlantic_visual_decisions_v1/scoring/REPORT.md)
