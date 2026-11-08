# Matched retention comparison for the November 13 presentation

GAIVI job **581676 completed on November 7, 2026**, exit 0:0, in 189 seconds on a TITAN RTX. Both six-turn development episodes ran under FIFO and untrained structured retention: 24 answers, including six delayed questions per policy. All 33 unit tests passed on the cluster. Post-run checks using the exact Qwen tokenizer found no token-budget, matched-image, reset, causal-candidate or archived-retrieval violations.

| Measure | FIFO | Structured |
| --- | ---: | ---: |
| Fully supported answers, all questions | 2/12 | 2/12 |
| Fully supported delayed answers | 0/6 | 0/6 |
| Delayed questions with all required approved source-ID groups still available | 0/6 | 4/6 |
| Exact old/current alias pairs on the two alias probes | 0/2 | 2/2 |

The source-availability measure checks whether at least one ID from each frozen reference evidence group remains in an eligible observation or image entry. It does not establish that the retained caption is correct, that the model selected the source, or that the source entails its answer. Alias pairs are dialogue-only subcomponents, not fully supported visual answers. Two videos are the source units; 24 policy answers do not constitute 24 independent videos.

The result is a negative end-to-end comparison. Structured retention preserved useful dialogue and source references, but this did not improve fully supported accuracy. Both validated successes were immediate Schiphol questions about the industrial waterway and storage tanks. The source selector returned unknown or had no eligible evidence on every other question. Free-form IDs inside visual answer text are retained for audit but never substituted for validated citations. Some uncited answer wording is correct against the labels; it remains unsupported. Structural field presence is not semantic correctness.

## What was controlled

The frozen backbone was Qwen2.5-VL-3B-Instruct revision `66285546d2b821cf421d4f5eb2576359d3770cd3`, CUDA fp16/SDPA, seed 17, greedy generation. Each visual field had a 128-token output cap, followed by a separate 32-token source-selection call when eligible sources existed. This shared multi-field readout differs from the proposal's eventual single-answer protocol and is declared preliminary infrastructure. It must not be pooled with that later protocol or the historical v2 run as if unchanged.

Both policies received the same canonical record encoder, current questions, cached uncertain captions, four current images, four most recent past images, and neutral unverified prior-report marker. Only text-record selection differed. Both serialized state and rendered retained memory, including its source menu, were capped at 512 actual tokenizer tokens. Current observations, the current question, and shared instructions are additional current input; the entire model prompt is not limited to 512 tokens. Different tokenizer/serialized overhead is one reason future API results need separate budget accounting.

The 45 accepted captions from historical run 539998 were shared unchanged. Zurich f13 and Schiphol f07/f11 were absent after the historical caption-length guard rejected them. Some accepted captions also misidentify visible objects. This run generates fresh model answers but does not regenerate perception. It tests downstream retention/readout conditional on cached observations, not unseen-source or fresh-perception performance. Actual prior model answers are deliberately excluded from retention; free-running error propagation remains untested.

## Relation to the approved proposal

The motivation remains preserving earlier aviation video evidence, temporal context and dialogue references after they leave recent context. StreamChat stays the primary paper. This record-based prototype is StreamChat-inspired, not a reproduction of its feature-memory implementation. The present result establishes an untrained, matched-input baseline and identifies the source-selection/readout bottleneck. It does not establish the approved learned-compaction hypothesis. The MLP scorer, eligible train/validation/test source groups, training and held-out evaluation are still pending.

Cabin-view questions test scene recall, order, names and corrections. They do not establish external aircraft tracking, calibrated physical motion, airport slot allocation or operational air-traffic decisions. AirTrack simulation-run independence remains unresolved. Both Commons videos have already been used for development. Frozen labels were assistant-reviewed, without independent human visual annotation. A separate Astra review checked code and answer semantics against those labels; this does not replace new ground truth review.

## Review and reproducibility

- [Frozen settings](run_581676/frozen_settings.json), [executed scripts](run_581676/executed_scripts/), [raw results](run_581676/results.json), [integrity/evidence checks](run_581676/checked_metrics.json), [content adjudication](run_581676/offline_review.json), and [job/environment provenance](run_581676/provenance.json) preserve this run.
- The earlier attempt 581674 stopped after one second in the unit suite because deployment omitted a legacy test fixture. Adding that fixture and resubmitting left frozen inference code/settings unchanged. No model results from that failed attempt are combined with this run.
- The review found no current run contamination. Defensive follow-ups before a differently versioned run are to validate cache rows before their first model call and normalize punctuated abstentions. The frozen cache was checked separately and all rows match their actual current turn/frame. Present structural flags must never be reported as semantic success.
- No method or threshold was retuned after inspecting these results. A future readout/backbone change requires a new settings version and a separate comparison.

For Slot A, this supplies a working pipeline, a baseline comparison and a concrete negative result/failure analysis. Slides and a rehearsal remain to be prepared; this document is not a claim that presentation delivery is finished.
