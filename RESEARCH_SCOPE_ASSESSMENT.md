# Video reasoning, memory budgets and Gemini tuning readiness

Assessment recorded November 8, 2026. Initial assessment below is preserved for context. Subsequent user adoption: retain FlowATC and add shared-history forecasting/grounded event QA; see MEMORY_BUDGET_EXTENSION.md. This supersedes passages describing the shared extension as an unadopted candidate. FlowATC remains the selected anchor pending instructor acceptance of the revised scope.

## What changed in the research question

The original StreamChat-inspired study asks whether retained visual/dialogue evidence helps answer later questions with correct supporting frames. The current numeric FlowATC experiment asks whether retained aircraft states improve future-position forecasts. The new visual pilot adds frozen frame features, but evaluates future image-point error, not natural-language event understanding. Thus video reasoning has a smaller measured role in the current project. Adding Gemini does not by itself restore that contribution; the task and evaluation must require temporal visual evidence.

The numeric forecast path is currently more practical for completing the course deliverable: it already has a trained model, reproducible numeric targets, controlled retention policies and a simple baseline. It still needs protocol limitations addressed or explicitly bounded, a clearly justified ablation and final reproducibility/report work. A focused video-memory study fits the user's original visual reasoning, dialogue and context-compaction interests more directly, but requires stronger labels, grounded scoring and controlled memory dependence. Neither path has demonstrated the desired improvement. The integrated combination would add synchronization, annotation and model-training risks; it is not the easiest completion path.

## What a focused video-memory question means

Candidate question: **At a fixed memory budget, does selecting earlier visual evidence improve delayed answer accuracy and evidence citation compared with retaining only the most recent evidence?**

This keeps the memory budget central. It narrows the number of outcomes being claimed, not the importance of memory. Use identical causal questions, current-frame access, frozen backbone and answer allowance across policies. Compare:

1. No persistent memory: current frames and the current question only, with exactly defined treatment of dialogue. This is a zero-memory reference; it is not equal in storage to the positive-budget policies.
2. Recent memory: retain the newest permitted visual evidence under budget B.
3. Selected-history memory: retain evidence from the observed past under the same B, using a predeclared policy.

Use a small, validation-selected budget sweep and report accuracy versus storage. Count retained image slots/features and text tokens explicitly; if they are separate constraints, report both rather than treating them as interchangeable. Keep current-frame input, image resolution and output/thinking allowance fixed; log realized API token usage if an API is used. Selection overhead and the cost of examining all past frames are distinct from stored memory. If the policy has textual summaries or dialogue history, recent and selected arms need matched allowances and access; no hidden full conversation or full-video input to the final answerer.

For clean attribution, first test delayed visual questions that genuinely need earlier frames; examine spatial/event order and evidence citation. Score answer correctness and supporting timestamps/frames separately, plus joint grounded correctness and justified abstention. Audit current-only solvability; some attributes persist in later frames. Group recordings/filming sessions across splits and distinguish temporal/spatial event understanding from source or airport-name recall. A follow-up dialogue-memory factorial is a separate controlled extension; do not change both visual selection and dialogue access in the main comparison.

These comparisons would be useful and closer to the original video-memory proposal. They are a candidate follow-up, not completed results or an adopted replacement for FlowATC. Changing the core outcome back to QA would require scope/proposal and primary-paper review; memory-budget forecasting experiments remain within the selected forecasting question.

## Current datasets and suitability

| Artifact | Appropriate current use | Gemini tuning assessment |
|---|---|---|
| video_memory_v5: 108 train / 24 validation / 36 test QA | Development/replay and frozen-model diagnostics | Candidate source material; not certified ready for paid tuning. 28 episodes derive from 14 recordings and seven creators. Assistant-authored targets need independent review and evidence adjudication. Cabin views dominate; long-delay questions are limited. |
| Numeric JFK forecasting windows: 371 / 277 / 667 | Small CFM training and forecasting comparison | Numeric trajectory targets are not a ready video-QA tuning dataset. Conversion to text/JSON would change the task, not create video supervision. |
| Visual forecast pilot: 20 / 14 / 14 overlapping windows, four recordings, 88 frames | Weak-label feasibility and failure analysis | Too few independent sources and approximate image points for a persuasive video-reasoning fine-tuning study. Requires label review; different target from QA. |
| outputs/gemini_tuning old export: 16 rows, ten unique questions, two episodes | Quarantined historical development draft | Explicitly not train-ready or held-out-ready; superseded by dataset_v2. Do not upload or use its old cost estimate as the budget for 108 examples. |

The v5 structural validator passes; that does not certify correct targets or source-independent generalization. Its latest repaired test gives combined joint semantic recall 2/6 but strict reviewed-grounded accuracy 0/6. This can reflect observation, answer and citation failures; it does not show that memory itself is useless or that tuning will fix the problem. The v5 top-level status still contains an earlier failed diagnostic; use memory_factorial_v2/report.html for repaired results.

## Gemini readiness gates

**Changes recommended before tuning.** Google recommends starting with 100 examples and places quality above quantity. Reaching 108 rows meets a numerical recommendation, not an evidence-quality guarantee. Current official Cloud documentation lists Gemini 2.5 Pro supervised tuning and video support; exact account/region/quota access has not been rechecked. Model compatibility and data readiness are separate questions.

Before starting:

- Independently review training answers, visible evidence and uncertainty; repair answer/citation contracts using validation only. Remove ambiguous, answer-bearing or visually unsupported examples.
- Confirm recording/session grouping and training-only adaptation. The current test was inspected during earlier diagnostics; substantive redesign needs a fresh evaluation group for a confirmatory claim.
- Match training input to deployment: only allowed past/current evidence and retained history. Full-video teacher input at training time followed by tiny memory at evaluation is a different condition and must be designed explicitly.
- Create a new provider-compatible multimodal JSONL export with validated media URIs, time offsets, terms and causal dialogue history. v5 QA/replay files are not automatically a verified Gemini tuning job input.
- Establish an untuned baseline with the same inputs, output format, budget and metrics. Supervised adaptation of answers/citations is not proof of improved internal multi-step reasoning or external persistent-memory management.
- Recheck supported model, account quota/credits, actual billable tokens, epochs and total training plus validation/inference/storage cost before any paid job. Retain the cumulative $5 cap. Last conservative prior commitment was $0.57791475, not a newly verified bill. The historical 16-row estimate does not establish affordability for the new dataset.

Recommendation for the current deadline: keep Gemini tuning optional. First improve and evaluate evidence/targets using the frozen backbone or train a small retention component on GAIVI if justified by the protocol. This isolates the memory mechanism without changing the backbone simultaneously. A positive QA result is not assumed.

Official sources checked November 8, 2026:

- https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/tuning/supervised-tuning/prepare-data — recommendation of 100 starting examples, quality, validation and data format.
- https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/tuning/supervised-tuning — supported models, thinking guidance and token-times-epochs accounting.
- https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/tuning/video — supported video format, segment timing and media constraints.

Evidence: outputs/dataset_v2/preparation_status.json; outputs/dataset_v2/video_memory_v5/validation_report.json and memory_factorial_v2/report.html; outputs/gemini_tuning/preparation_report.json and cost_estimate.json; outputs/visual_forecast_pilot/REPORT.md. No new experiment, upload, paid call or scope change was made for this assessment.
