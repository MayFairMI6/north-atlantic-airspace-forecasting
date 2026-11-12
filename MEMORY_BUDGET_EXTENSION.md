# Adopted shared visual-memory extension with FlowATC primary

November 8, 2026. User adopted this design with ‘do it’. FlowATC remains primary. The existing proposal has been revised in place; instructor acceptance remains pending. Shared manifest, budget-aware CFM, reviewed-question exporter and frozen-Qwen adapter are implemented; forecasting development run 584920 completed. The five-question Haneda diagnostic is complete. Independently reviewed joint evaluation remains pending. Old frozen protocols/results are preserved.

## One retention mechanism, two measured outcomes

Primary question: under a fixed retained-history budget, how does history selection affect probabilistic aircraft forecasting?

Secondary question: does that same retained visual history preserve the evidence needed for delayed temporal/spatial questions about observed aircraft events?

Retain FlowATC as the generative forecasting anchor. StreamChat supports the secondary streaming video-memory evaluation. AVIS remains supporting context for evidence/compute allocation; do not add reasoning-rollout optimization as another required axis. FlowATC itself operates on numeric ADS-B histories, not camera/video QA; video memory and semantic evidence preservation are our proposed extension. It already evaluates temporal downsampling, so fewer observations alone are not a novelty claim.

The shared pipeline is: causal video prefix → policy-specific retained frame indices/timestamps → (a) frozen visual features plus the common latest observed positions for a CFM forecaster, and (b) those same retained RGB frames plus fixed current frames for a frozen video-language answerer. Features and RGB are two representations of the same selected observations. Preserve original frames and their source IDs for citations. Forecasting remains the main trained task; QA evaluates what information survives compaction. This tests a common retention mechanism across outcomes without claiming a jointly trained model or that QA explanations cause forecast changes.

## Fair initial experiment

Use one fixed current-frame buffer and the same two latest observed position annotations across every forecasting condition. These supplied positions make forecasting oracle-track-assisted and must remain explicit. The QA model need not receive those position labels; its numeric input choice must be fixed across policies. The variable budget is **additional historical visual evidence**, not the shared current buffer or the shared latest positions.

- No historical visual memory: B=0. This still has the common current information, and is not a no-information baseline.
- Recent history: the latest B eligible past frames outside the current buffer.
- Uniform/spaced history: B evenly spaced eligible historical frames, as a useful selection control.
- Selected history: B past frames chosen by a declared past-only policy. Feature-change is an existing candidate but has not shown a benefit; semantic event awareness would require a separately implemented and validated detector.

A tentative small grid is B=0,2,4 historical frames, subject to sufficient historical footage and validation-only feasibility checks. Recent/spaced/selected coincide for B=0, so run that reference once. Keep current access, eligible time horizon, resolution, preprocessing, timestamps, VLM, prompt, text memory allowance and output/reasoning allowance fixed. Hold persistent dialogue memory off in the first visual experiment, or supply identical strictly bounded dialogue context to every arm. No hidden full-video or full-conversation input to the answerer.

Use a fixed maximum padded/masked visual-input representation for the forecaster so increasing B does not change parameter count. A new protocol must decide training exposure before evaluation: either one frozen forecaster trained with policy-neutral training-only budget/mask augmentation, or separately trained conditions with identical capacity/initialization/steps. Do not mix these designs in one table. The old MLP assumes exactly four concatenated feature slots, so this needs code changes. The new scripts/shared_budget_forecast.py implements six masked slots at fixed capacity; the old pilot runner is unchanged.

Account separately for retained frames/features, text tokens, actual storage and encoder/selection overhead. If all candidates are encoded before selection, do not claim reduced acquisition/encoding cost. Decoder reasoning allowance stays fixed; additional trajectory samples are not reasoning attempts.

## Meaningful video-reasoning evidence

Use questions whose answer is genuinely determined by earlier visual events and not recoverable solely from the current frame, an airport/source label, an answer-bearing option or supplied track coordinates. Candidate families, only where footage visibly supports them:

- Temporal order: did the aircraft pass a visible marking before or after beginning a turn?
- Motion-state history: was it moving or stationary relative to fixed scene landmarks immediately before an occlusion?

The second family needs camera-motion-aware human review; a stationary image point alone does not show a physically stopped aircraft. Multi-aircraft queue order or intended clearances need appropriate visible evidence and are not established by the current single-target four-clip pilot. Multi-event questions require reviewing intervening native video, not just sparse contact sheets. Include unanswerable cases where evidence is insufficient and record permitted abstention.

Annotate event intervals, aircraft identity, question/answer, supporting source frame/timestamp and visibility/uncertainty. Have independent human review of labels and support. Both heads see evidence only up to the query cutoff; future frames are labels for forecasting, never part of selection or QA input. Query-independent retention is the clean initial comparison; query-guided retrieval is another factor if later studied.

Metrics: forecasting mean ADE/FDE and a clearly defined distributional score; QA answer accuracy, evidence support accuracy, joint grounded accuracy and justified abstention. Plot each outcome against budget separately; do not merge them into an arbitrary total score. Report whether a policy helps one task while harming the other. Best-of-K forecasting is an oracle coverage metric, not a substitute for the point forecast comparison. Same retained frames do not guarantee similar outcomes.

## Data and implementation changes

1. Review which real major-airport recordings contain the needed event sequences. The 108/24/36 QA package can supply candidate source material, but it is not aligned automatically to the four image-plane forecasting clips. Do not pair separate JFK ADS-B and unrelated videos as if synchronized.
2. Select a small coherent overlap set: the same clip/query cutoffs need past visual evidence, temporal questions and future position labels. Existing four-clip image-plane tracks support feasibility only; some may contain too little motion/event variety. Add suitable independent recordings if stronger claims are desired. This does not require synchronized ADS-B for an explicitly image-plane experiment, but physical ground-trajectory claims require calibrated/aligned supervision.
3. Independently review existing points and new event labels; estimate label uncertainty and account for pan/zoom. Keep source/session groups disjoint. Previously inspected evaluation sources remain development evidence; use fresh groups for confirmatory evaluation after redesign.
4. Implement a shared causal selection manifest with source/frame IDs, timestamps, policy, budget, cutoff and hash. Both model adapters must consume exactly these IDs. Budget accounting, future-perturbation tests and source/split checks should test this interface.
5. Add mask-aware budget handling to the CFM model; connect the frozen Qwen answerer to selected RGB evidence with the repaired answer/citation contract. Keep VLM training and Gemini tuning optional. A model-based selector must not receive future or answer labels at inference.
6. Freeze protocol, seeds, matched compute and validation decisions; run local smoke checks, then GAIVI comparisons. Preserve old result files. Inspect per-source failures; overlapping windows are not independent recordings.

## Milestones and scope boundary

For November 13, use completed numeric forecasting and the explicitly weak-label visual feasibility result; present this shared-memory comparison as planned unless it has genuinely completed review and execution. Do not delay Claude's slide handoff to fabricate an integrated result. A validated tiny demonstration may illustrate the interface but cannot establish an accuracy-memory tradeoff.

For the December 11 final, the bounded addition is plausible if shared-source labels and a fresh evaluation group can be secured. Label quality and independent event diversity are the main blockers, not the GAIVI runtime observed in the tiny pilots. November 14: freeze overlap sources/protocol; November 21: run matched budgets; November 28: freeze results and failure analysis; December 5: report/reproduction. These are proposed work targets, not guaranteed completion dates or new reminders.

Dialogue-dependent reasoning, learned semantic selection, Gemini tuning, reasoning-budget sweeps, calibrated multi-airport prediction and long-term memory beyond the demonstrated clips remain optional extensions. A learned selector is not essential to a fair retention-policy comparison. No need to reach 100 new QA examples merely to evaluate a frozen model; reviewed independent events matter more than repeated question counts.

The adopted design is now in the proposal's Question, Method, Data, Evaluation plan, Compute plan, Milestones and Risks; the two-page body limit is preserved. State that FlowATC supplies the forecasting method and StreamChat the visual-memory precedent. The revised scope email is drafted at outputs/professor_scope_update_draft.md. Claude should use the same boundaries in the presentation. Instructor acceptance remains pending; no email has been sent.

## Reading and current evidence

- FlowATC: https://arxiv.org/html/2609.16528v1 — numeric trajectory forecasting; section 6.4 retrains at different temporal strides.
- StreamChat: https://arxiv.org/abs/2501.13468 — streaming video memory and multi-round interaction.
- outputs/visual_forecast_pilot/REPORT.md — existing oracle-track-assisted image-plane feasibility pilot and limits.
- outputs/dataset_v2/video_memory_v5/memory_factorial_v2/report.html — separate repaired QA diagnostic, not the proposed shared comparison.
- PROJECT_COMPLETION_PLAN.md; RESEARCH_SCOPE_ASSESSMENT.md; PROJECT_DECISIONS.md — completion ownership, readiness and settled scope.

The adoption update includes a proposal revision, new code/tests and developmental GAIVI forecasting run584920. QA event labels remain unapproved; the exporter produces zero QA requests until review. No paid API call/tuning, email, commit or push. GPT-6.1 Sol High remains appropriate; actual effort setting is unverified.

## Current diagnostics

GAIVI job 584943 completed the validation-selected point forecast mitigation. Review MITIGATION_REPORT.md for the remaining visual error gap against the equally mitigated track-only reference. The numeric acceleration diagnostic is in outputs/forecast_pilot/variable_velocity_v1. GAIVI jobs 587327 and 587331 completed the Haneda answers and citation audit. See outputs/shared_memory_budget/HANEDA_QA_REPORT.md. Job 587329 tested matched-position acceleration and linear references. See outputs/shared_memory_budget/variable_velocity_v1/REPORT.md. The full joint evaluation requires additional reviewed sources.
