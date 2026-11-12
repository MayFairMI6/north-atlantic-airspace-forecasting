# Project completion plan

Updated November 11, 2026. This file lives in the ordinary project folder and is the starting point for Claude or another agent. It does not depend on access to the Codex chat. Checkboxes are evidence-backed status, not automatic approval to spend or submit.

## Current scope and responsibility

Selected direction: **Selective Observation History for Probabilistic Aircraft Trajectory Forecasting**, with FlowATC primary. Numeric forecasting is the main completed experiment; real-frame conditioning is a supplemental feasibility pilot. The user confirmed approval of the FlowATC forecasting scope on November 11. The user adopted the shared visual-memory budget extension: one retained-frame manifest supports primary forecasting and secondary grounded event QA. FlowATC remains primary.

Claude was assigned slide preparation and is unavailable as of November 10. Use the existing preparation artifacts and prior audit to finish the deck. The user owns final scientific understanding, instructor communication and submission. Read PROJECT_DECISIONS.md before changing the anchor or scope. Keep results of the different studies separate.

## Read first

- [Settled decisions](/Users/mayfairmi6/Downloads/generativeai_project/PROJECT_DECISIONS.md)
- [Current handoff](/Users/mayfairmi6/Downloads/generativeai_project/HANDOFF.md)
- [Video reasoning and Gemini readiness](/Users/mayfairmi6/Downloads/generativeai_project/RESEARCH_SCOPE_ASSESSMENT.md)
- [Proposal PDF](/Users/mayfairmi6/Downloads/generativeai_project/outputs/Venkatesan_proposal.pdf) and [editable proposal](/Users/mayfairmi6/Downloads/generativeai_project/outputs/Venkatesan_proposal.tex)
- [course requirements](/Users/mayfairmi6/Downloads/generativeai_project/docs/project_guidelines_reference.txt) — unchanged copy of the supplied extracted course guidelines, moved into a durable docs location by copying; original source remains intact. Sections 4.1–4.5 and submission checklist govern delivery.
- [Code and source provenance](/Users/mayfairmi6/Downloads/generativeai_project/CONTRIBUTIONS.md)

## Verified work already available

- [x] Numeric CFM history-retention pilot trained on GAIVI, job 584141; 371/277/667 train/validation/test windows from four JFK hourly files. CV ADE 22.18 m; spaced/recent/change CFM 25.11/24.28/25.75 m. No point-forecast benefit demonstrated. Same-agent code/data audit and metric recomputation completed.
- [x] Real-frame-conditioned pilot trained on GAIVI, job 584634; four recordings, 88 frames and 20/14/14 overlapping windows. Weak image-point labels and the same two supplied past positions in every condition. CV ADE 6.99 px; numeric CFM 6.08; visual variants 8.66–10.00. No visual benefit demonstrated. This is image-plane forecasting, not language-based video reasoning or calibrated surface forecasting.
- [x] Separate video-memory development package: 108/24/36 questions, 28 episodes from 14 recordings and seven creator groups. Repaired four-condition frozen-Qwen diagnostic completed. Combined joint semantic recall 2/6; strict reviewed-grounded joint accuracy 0/6. No learned retention scorer or Gemini tuning completed.
- [x] Updated proposal compiled and visually checked: two body pages including AI declaration, then references only on page 3.
- [x] Main methods, source terms and limitations recorded in local artifacts.

These establish a working preliminary pipeline, not completion of the final project. There is no demonstrated superiority, synchronized video/ADS-B dataset, integrated dialogue forecasting or established long-term memory performance.

## Before November 13: Slot A

| Remaining task | Owner | Completion evidence / dependency |
|---|---|---|
| Forecasting scope approval | Confirmed | The user confirmed FlowATC approval on November 11. |
| Confirm presentation accommodation format and time | User/instructor | Private online format and 50% extra time have been requested in a draft, not granted. Default remains 10-minute talk + 6-minute Q&A. |
| Finalize the slide deck | Presentation preparation | [Slide content](outputs/nov13/FLOWATC_SLIDE_CONTENT.md) and [rehearsal sheet](outputs/nov13/FLOWATC_REHEARSAL.md) are complete. Deck build and PDF export follow visual preview review. |
| Review code and rehearse Q&A | User | Use the four-frame CFM walkthrough and the seven-question FlowATC rehearsal sheet. |
| Export and check presentation PDF; submit | User submits | Slides due **November 12, 11:59 p.m. Eastern**. Planned preparation block: Thursday November 12, 6–9 p.m.; internal 9 p.m. target. These are planning targets, not calendar bookings. |

Slot A permits preliminary results. The forecasting package already has a working pipeline, a main numerical result and a constant-velocity baseline. The [untimed visual QA diagnostic](outputs/shared_memory_budget/gemini_six_recordings/untimed_v1/REPORT.md) is optional backup. The [taxi-out pipeline](docs/EU_AIRPORT_SCOPE.md#local-taxi-out-preparation-and-scoring) is fixture-tested and remains a future-data item. The older deck documents the original memory study.

## Remaining research and implementation for the final submission

### 1. Freeze a defensible final protocol

- [x] Record FlowATC scope approval, as confirmed by the user on November 11.
- [ ] Freeze the final question, primary outcome, baseline, ablation, budget definition and falsification condition before further tuning.
- [ ] Version the current protocol instead of rewriting old results. Existing test results have been inspected; reserve fresh days/source groups for any new confirmatory claim after method changes.
- [ ] Separate selection based on the observed prefix from future-based cohort filtering. Existing full-window motion/quality filters affect cohort eligibility. Either keep that limitation explicit or construct a new prefix-eligible cohort with separately defined future-label availability rules.
- [ ] Define whether budget means retained states/features, stored bytes/tokens, encoder calls or inference cost. Selection currently sees all candidate past features/states; retained-memory equality alone does not establish acquisition savings.

### 2. Complete one main comparison and one meaningful ablation

- [ ] Audit whether existing matched-budget history-policy comparisons fully support the final question. The undergraduate requirement is one main comparison against one baseline plus one ablation; a labeled single seed is allowed. Three seeds are a recommended robustness extension, not a course minimum for this enrolment.
- [ ] Recommended next bounded experiment: compare recent versus spaced versus change-selected history at a small, predeclared range of budgets, retaining the same latest-position information and training allowance. Include full-history and CV references where compatible; identify policies that coincide at small budgets. Vary budget while holding model capacity fixed or disclose capacity changes. Choose settings on validation only.
- [ ] If a learned selector is retained in the final claim, actually implement and train it against a defined target using training/validation data, with a capacity-matched comparison. Otherwise describe the measured hand-designed policies and remove promises of a completed learned selector.
- [ ] Report mean-forecast ADE/FDE separately from oracle best-of-K metrics. Define the existing energy score as time-averaged marginal 2D; claiming calibrated joint trajectories requires an additional appropriate test.
- [ ] Add a case-level failure analysis tied to data and model behavior. A negative result is acceptable; no requirement to manufacture a win.

### 3. Decide the role of the visual pilot from label quality

- [ ] Independently review image-point annotations and estimate disagreement before treating small pixel differences as meaningful. Record camera pan/zoom, occlusion, aircraft type and source-level confounds.
- [ ] Keep the four-clip pilot supplemental unless additional independent recordings and defensible labels support a stronger claim. Count recordings, not overlapping windows, as the meaningful source diversity.
- [ ] If extending visuals, freeze a source-group split, camera-coordinate treatment and annotation protocol first; use fresh held-out sources. Add calibrated geometry only if making physical surface-position claims.
- [ ] If those conditions cannot be met, retain the existing feasibility result and explain the data limitation. Additional countries/airports, dialogue forecasting, diffusion models and Gemini fine-tuning are optional extensions, not all prerequisites to finishing.

### 4. Audit and package the final code

- [ ] Pin dependencies and model/weight versions; document local versus GAIVI requirements and configurable seeds.
- [ ] Provide a **single headline-result command** and an **end-to-end smoke test under 10 minutes** on CPU or one GPU. Test from a clean checkout/environment, not only the existing working environment.
- [ ] Include source download/access instructions, licenses and derived-media credits. Link large datasets/checkpoints rather than committing files over 100 MB. Keep credentials and private data excluded.
- [ ] Recompute final tables from saved predictions; check split groups, causal inputs, baseline preprocessing and units; record the GPU for every reported run.
- [ ] Update README to the actual final scope; preserve historical experiments in clearly labeled folders. Update CONTRIBUTIONS.md with final base commit and contributions.
- [ ] Review and selectively commit project changes, then synchronize GitHub as authorized. Much recent work is local/untracked; preserve unrelated working-tree changes. Maintain real incremental commits; do not invent historical commits or imply a push occurred.

### 5. Write and verify the final report

- [ ] Produce **4–6 pages excluding references**, two-column CVPR/NeurIPS PDF. This is a different deliverable from the two-page proposal.
- [ ] Include Abstract; Introduction/research question; Related work; Method; Experimental setup; Results; Ablations; Limitations/failure analysis; Conclusion; References; Contribution table; AI tool declaration.
- [ ] Every reported number must trace to submitted code, a run/configuration and a dataset split. Distinguish original implementation from FlowATC reproduction and frozen encoder reuse.
- [ ] Cite the supporting methods accurately: StreamChat for temporal/visual memory; AVIS 2026 for evidence and test-time effort; Amelia for aviation data; Wan et al. for learned temporal selection and training-only IA-CFM. No co-primary papers or invented integration.
- [ ] Check figures/captions, citations, final length, PDF rendering, contribution attribution and consistency with code. User rehearses design choices and failure explanations.

### 6. Final delivery

- [ ] Submit **Venkatesan_report.pdf** and the repository link/allowed archive by **Friday December 11, 11:59 p.m. Eastern**. Preserve the actual submitted files and receipt.
- [ ] Freeze the final code commit, configurations, result manifests, source hashes and environment. Verify the headline command and smoke test match the final report before submission.

## Suggested evening sessions

User preference is one work session at a time, mostly Saturday evenings. These are proposed work blocks, not reminders or booked availability. Cluster jobs can run unattended after submission; do not require the user to return on several days for routine steps.

| Session | Deliverable |
|---|---|
| Thu Nov 12, 6–9 p.m. | Review the FlowATC slides, rehearse code/Q&A and submit the checked PDF. |
| Sat Nov 14 evening | Incorporate presentation feedback; freeze final protocol and fresh evaluation groups. |
| Sat Nov 21 evening | Review one completed GAIVI budget comparison/ablation and failure analysis. |
| Sat Nov 28 evening | Resolve visual-pilot label review, freeze experimental scope and tables, begin report. |
| Sat Dec 5 evening | Finish report, clean-checkout reproduction, code/provenance and GitHub checks. |
| Fri Dec 11 | Submission deadline only; aim to have reviewable final files ready by Dec 5. |

## Review gates and stop rules

Before changing the scientific question or anchor, compare with the approved/revised proposal, course rubric and literature checkpoint; record rationale and external approval status. Before any new experiment, freeze input availability, split groups, budget and metrics. Before training any selector or VLM, audit targets and labels. Before paid Gemini work, verify supported model/modality, account access, tokens × epochs, inference/storage/evaluation costs and cumulative remaining budget. Before reporting superiority, audit whether uncertainty, source count and comparison design support it. Save negative findings. If stronger claims need unavailable labels/data, reduce the claim rather than silently broadening the project.

## Claude presentation input bundle

- [Slot A authoring handoff](outputs/nov13/CLAUDE_SLOT_A_HANDOFF.md), [four-frame replay and audit](outputs/shared_memory_budget/FOUR_FRAME_AUDIT.md), [current walkthrough](CODE_WALKTHROUGH.md) and [Heathrow case figure](outputs/shared_memory_budget/heathrow_006_failure.png). These cover the current run 584920 comparison. The earlier 584634 pilot below is separate background.
- [numeric report](/Users/mayfairmi6/Downloads/generativeai_project/outputs/forecast_pilot/report.html), [numeric results](/Users/mayfairmi6/Downloads/generativeai_project/outputs/forecast_pilot/run_584141/results.json), [numeric figure](/Users/mayfairmi6/Downloads/generativeai_project/outputs/forecast_pilot/pilot_results.png), [numeric protocol](/Users/mayfairmi6/Downloads/generativeai_project/outputs/forecast_pilot/protocol.json), [code walkthrough](/Users/mayfairmi6/Downloads/generativeai_project/outputs/forecast_pilot/CODE_REVIEW.md)
- [visual report](/Users/mayfairmi6/Downloads/generativeai_project/outputs/visual_forecast_pilot/REPORT.md), [visual results](/Users/mayfairmi6/Downloads/generativeai_project/outputs/visual_forecast_pilot/run_584634/results.json), [visual figure](/Users/mayfairmi6/Downloads/generativeai_project/outputs/visual_forecast_pilot/results.png), [visual labels](/Users/mayfairmi6/Downloads/generativeai_project/outputs/visual_forecast_pilot/labels.json), [visual credits](/Users/mayfairmi6/Downloads/generativeai_project/outputs/visual_forecast_pilot/CREDITS.md)
- [repaired memory comparison](/Users/mayfairmi6/Downloads/generativeai_project/outputs/dataset_v2/video_memory_v5/memory_factorial_v2/report.html) — separate historical study; do not pool its questions or scores with forecasting.
- [literature checkpoint](/Users/mayfairmi6/Downloads/generativeai_project/outputs/forecast_pilot/LITERATURE_CHECKPOINT.md), [Wan full-text review](/Users/mayfairmi6/Downloads/generativeai_project/outputs/forecast_pilot/FUTURE_GUIDED_REVIEW.md)
- Private repository: https://github.com/MayFairMI6/aircraft-video-context-compaction . Check remote state; local recent artifacts may not be uploaded.

Use a clear main narrative: retained observation history, a trained generative forecaster, matched comparisons, honest negative findings and the next test. Flow samples are not language-model reasoning attempts. A frozen image encoder is not evidence of language-based video reasoning. The visual test clip is Heathrow C-17 footage, not a long commercial takeoff queue benchmark. Accommodation requests remain unconfirmed. The user, not generated speaker notes, must understand the code.

## Update procedure

After material work, update these checkboxes with artifact evidence, HANDOFF.md and PROJECT_DECISIONS.md as relevant; append outputs/forecast_pilot/RUN_LOG.md and dataset decisions when appropriate. Reconcile current sources before editing. Preserve sources/ and managed AGENTS.md. Model recommended for scientific audit: GPT-6.1 Sol High; active effort is not observable. Warn if unresolved interpretation or implementation requires stronger review. No new paid operation, experiment, email, submission, reminder, commit or push was performed to create this plan.

## Adopted shared visual-memory extension

See [MEMORY_BUDGET_EXTENSION.md](/Users/mayfairmi6/Downloads/generativeai_project/MEMORY_BUDGET_EXTENSION.md) for the adopted extension: keep FlowATC primary; reuse the same bounded video evidence for a forecaster and delayed-event QA. Proposal and initial code are updated; reviewed event labels and fresh evaluation remain pending. It spells out budget fairness, data overlap, required code changes and November/December scope.

Implementation status: scripts/shared_visual_memory.py builds a 336-row causal inference manifest for 48 existing development windows; scripts/shared_budget_forecast.py adds matched six-slot masks; scripts/prepare_shared_budget_qa.py enforces review before export; scripts/run_shared_budget_qa.py consumes inference-only inputs. Local tests pass with the PyTorch test deferred to GAIVI; all six passed on GAIVI. Forecasting job 584920 completed. See outputs/shared_memory_budget/REPORT.md and MITIGATION_REPORT.md for the budget sweep and validation-led point forecast mitigation. The variable-velocity comparison is in outputs/forecast_pilot/variable_velocity_v1/REPORT.md.

The Haneda Qwen diagnostic and citation audit are complete. See outputs/shared_memory_budget/HANEDA_QA_REPORT.md. Matched four-position video acceleration and linear comparisons are complete in outputs/shared_memory_budget/variable_velocity_v1/REPORT.md. The planned joint evaluation still needs reviewed tracks and questions across six groups. The strongest point reference on the current video sample is the four-position straight-line fit.

The capped Gemini Haneda reader check and matched-frame diagnostic are complete. The six-group independent evaluation remains the final evidence gate. See outputs/shared_memory_budget/gemini_haneda_v1/REPORT.md.

The expanded Gemini QA diagnostic covers 24 questions across six recordings. See outputs/shared_memory_budget/gemini_six_recordings/REPORT.md. The separate joint forecasting evaluation still requires independent annotations and fresh evidence.
