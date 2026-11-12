# Visual-history comparison without timestamps in the questions

FlowATC remains the primary forecasting paper. This is a separate grounded video-QA diagnostic on whether fixed-budget selection preserves useful visual context without exact question times.

## Comparison

Four earlier-to-later comparisons covered Haneda takeoff, Frankfurt de-icing, JFK gate footage and Toronto takeoff. Two controls asked for visually unobservable quantities or information. The questions, expected changes and acceptable frame groups for each visual state were frozen before selection and inference. A separate assistant checked the question wording and canonical examples. The sampled frames were then reviewed in chronological order to annotate alternative examples of each state. A scene-change scan on the three available local source videos flagged no cuts within the tested Frankfurt, JFK and Toronto spans at a threshold of 0.35. The Haneda continuity review used cached samples and the published segment boundary. Neither check rules out every edit.

Each case used Gemini 3.8 Flash with four recent or four feature-change-selected historical frames plus the same two current frames. The selector operated before seeing the question. Both arms saw the same question, metadata format and response budget. All six pairs had identical counted input tokens. Frame timestamps identified evidence and chronology within the supplied images. The model received no archive outside the selected and current frames. A separate assistant reviewed shuffled answers with policy identities hidden. Citation coverage was checked against the frozen groups.

| Condition | Answers correct in substance / 4 | Both frozen states available / 4 | Correct with citations covering both frozen states / 4 | Correct control abstentions / 2 |
|---|---:|---:|---:|---:|
| Recent history | 0 | 0 | 0 | 2 |
| Feature-change history | 4 | 1 | 0 | 2 |

All twelve outputs passed the structured response validator. On Haneda, selected history kept a nearly level frame and the current buffer contained clearly nose-up views. Gemini cited the level frame and an onset-of-rotation frame, missing the pre-specified later state. The recent answer described an increase in pitch but said the aircraft remained nose-up throughout, which conflicts with the expected level-to-nose-up transition. A direction-only semantic rule would give recent one correct answer.

The strict citation rule measures recovery of the predefined visual states. A post-run visual review found that two selected pairs outside those groups still support the core relative comparison. The Frankfurt boom looks shallower in frame 12 than in frame 30, and the JFK nose appears smaller in frame 09 than in frame 31. The JFK answer's zoom explanation exceeds what was scored. The Toronto citations start after rotation begins, and the Haneda pair illustrates rotation onset rather than the full climb described in the answer. These observations leave the frozen scores intact and show why a larger test should specify how to adjudicate valid alternative evidence before inference.

## Interpretation and source limits

The semantic result favors feature-change selection on this small, previously inspected sample. Strict grounding was zero in both arms. This is four recording groups, four answerable questions, two controls and assistant review. The single-cutoff comparison tests bounded input evidence, with no multi-turn dialogue or irreversible online eviction experiment. The earlier 5/5 timestamp-assisted two-frame result used explicit question times and archive access under a different evidence rubric, so it is a separate reference rather than a matched control. [Timestamp-guided diagnostic](../question_time_v1/REPORT.md)

The four source recordings are credited to Tokyo Big Bird, Olga Ernst, Benoît Prieur and LeoTor. Commons lists CC BY 3.0 for the Haneda import and marks the external license as awaiting independent review. Keep that footage out of redistributed assets until the creator's grant can be corroborated. Omitting Haneda leaves three substantive answers for selected and zero for recent, with zero strict grounding in both arms. [Haneda source](https://commons.wikimedia.org/wiki/File:20_MINUTES_IN_TAKEOFFS_%26_LANDINGS_at_Haneda_Airport_(HND-RJTT).webm) · [Frankfurt source](https://commons.wikimedia.org/wiki/File:De-icing_of_aircraft,_Frankfurt_Airport.webm) · [JFK source](https://commons.wikimedia.org/wiki/File:Airbus_A340_of_Lufthansa_at_John_F._Kennedy_International_Airport_(May_2023).webm) · [Toronto source](https://commons.wikimedia.org/wiki/File:A380_Taking_off_from_YYZ.webm)

## Budget and artifacts

The free token preflight put the sum of the twelve reservations at **$0.15336750**, with a worst-case cumulative total of **$1.52438550** on the exact counts. The ledger's campaign-wide maximum-per-request guard was also checked. Actual conservative gross usage increased by **$0.08836875** to **$1.45938675**, leaving **$3.54061325** under the cumulative $5 cap. This was frozen-model inference. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-flash) · [Preflight](cost_preflight.json) · [Ledger snapshot](budget_after.json)

[Protocol](protocol.json) · [Frozen questions and evidence](references.json) · [Input rows](inference_inputs.jsonl) · [Coverage audit](coverage_audit.json) · [Responses](results.json) · [Case-level scoring](evaluation.json) · [Runner](../../../../scripts/gemini_six_recordings.py)
