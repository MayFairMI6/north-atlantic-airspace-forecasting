# Gemini visual memory across six airport recordings

The run completed 48 Gemini 3.8 Flash requests. Six distinct recording groups contributed three visually answerable questions and one unobservable control each. Every pair used four historical and two current frames, the same question and the same citation contract. Counted input tokens match across all 24 pairs. Frozen ResNet18 features were encoded for 184 frames on GAIVI job 587406. The feature-change rule operated before question text was supplied.

| Condition | Correct answers / 18 | Complete cited support / 18 | Correct answers with complete support / 18 | Correct control abstentions / 6 |
|---|---:|---:|---:|---:|
| Recent frames | 2 | 1 | 1 | 6 |
| Change-selected frames | 4 | 2 | 2 | 6 |

Change selection recovered the Haneda 20-second runway answer and the Frankfurt 23-second de-icing stream answer. Recent history grounded the Toronto 20-second landing-gear answer. The Haneda turnoff answer under recent history cited only the later view. Change selection answered the Frankfurt stairway and JFK size questions correctly in substance but omitted required reference timestamps. All 48 outputs passed the structured response validator.

Complete annotated evidence survived for one recent-history question and two change-selected questions. Gemini grounded all three of those cases. Neither condition preserved both required frames for any of the five two-frame questions. The earlier pilot and prior development footage contribute to this set. This is an expanded diagnostic with assistant review and strict timestamp-specific scoring. The six recording groups are the unit for judging diversity.

| Recording | Recent grounded / 3 | Selected grounded / 3 | Source |
|---|---:|---:|---|
| Haneda departure | 0 | 1 | [Tokyo Big Bird](https://commons.wikimedia.org/wiki/File:20_MINUTES_IN_TAKEOFFS_%26_LANDINGS_at_Haneda_Airport_(HND-RJTT).webm) (CC BY 3.0) |
| Haneda runway view | 0 | 0 | [Project Kei](https://commons.wikimedia.org/wiki/File:Landing_on_Runway_A_at_Tokyo_International_Airport.webm) (CC BY-SA 4.0) |
| Frankfurt de-icing | 0 | 1 | [Olga Ernst](https://commons.wikimedia.org/wiki/File:De-icing_of_aircraft,_Frankfurt_Airport.webm) (CC BY-SA 4.0) |
| Frankfurt apron | 0 | 0 | [ProtoplasmaKid](https://commons.wikimedia.org/wiki/File:Despegue_FRA_Flughafen_Frankfurt_am_Main_-_Lufthansa_-_A321.webm) (CC BY-SA 4.0) |
| JFK gate | 0 | 0 | [Benoît Prieur](https://commons.wikimedia.org/wiki/File:Airbus_A340_of_Lufthansa_at_John_F._Kennedy_International_Airport_(May_2023).webm) (CC0) |
| Toronto takeoff | 1 | 0 | [LeoTor](https://commons.wikimedia.org/wiki/File:A380_Taking_off_from_YYZ.webm) (CC BY 4.0) |

## Cost verification

Free exact token counts set the pre-run upper bound at $0.61386450. The previous conservative cumulative ledger was $0.67812225, so the worst-case cumulative amount was $1.29198675. The run added $0.32441325 to the gross ledger, yielding $1.00253550 total and $3.99746450 remaining under $5. The verified project cap and gross accounting use no credit discount in the calculation. Full output allowance remains charged for responses with an omitted thought-token field.

The ledger authorizes exactly the 48 frozen request identities for this experiment. The original 60-attempt guard still governs unscoped calls. Existing reservations and charges were carried forward. All 18 existing ledger tests and targeted checks of the scoped allowance passed.

[Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-flash)

See recordings.json and references.json for the frozen clips and labels. Inference inputs, request and cost plans, raw responses and case scores are stored alongside this report.
