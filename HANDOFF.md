# Project handoff — current state, November 11, 2026

## November 11 Slot A status

The user confirmed approval of the FlowATC forecasting scope. The forecasting pipeline, JFK baseline comparison and Heathrow analysis satisfy Slot A’s preliminary evidence requirement. [Slide content](outputs/nov13/FLOWATC_SLIDE_CONTENT.md) and [rehearsal sheet](outputs/nov13/FLOWATC_REHEARSAL.md) are prepared. Claude built the deck on November 11: [editable PPTX, Canvas PDF and rehearsal sheet](outputs/nov13/flowatc_deck/README.md) on branch `slides/flowatc-nov13`, uncommitted. The README lists corrections and open issues. The user owns rehearsal and Canvas submission. The course deadline is November 12 at 11:59 p.m. Eastern. Accommodation details still need confirmation through the course.

## November 10 status, historical

Claude is unavailable. The connected Gmail search found neither the scope/accommodation request in Sent nor a matching instructor decision. USF mail and Canvas were outside this check. Use the approved StreamChat memory-study fallback if the course channel still shows no approval by the November 10 scope gate. FlowATC remains the anchor for the forecasting revision. The 13-page memory PDF is a pre-audit review draft. The [readiness checklist and corrected slide wording](outputs/nov13/PRESENTATION_READINESS.md#november-10-fallback-check) identify the smallest remaining changes before rehearsing and submitting the PDF on November 12.

EUROCONTROL declined to release flight-level airport operator data on November 9 and said it would forward the request to its EHAM contact. It described a late-November OPDI release with ADS-B-derived AOBT/ATOT estimates. The direct Schiphol thread still has only the sent request. QR274 remains outside scored evaluation. [EUROCONTROL reply](https://mail.google.com/mail/u/?authuser=writeraravinda%40gmail.com#all/1a1bfddefd4ad4b9)

## Start here for Slot A

The four-frame audit and Claude handoff are complete. Keep FlowATC as the primary paper and use the JFK numerical result as the main completed experiment. Use GAIVI 584920 as the separate Heathrow feasibility result. The recent B4 ADE/FDE was 7.28/9.15 px, feature-change B4 7.65/10.31 px, CV 6.99/10.06 px, and track-only 5.61/7.09 px. The 0.37 px ADE gap between visual policies changes sign when one overlapping window is left out. The verified result comes from one Heathrow C-17 recording with weak camera-relative labels. Revised-scope and accommodation status remains as recorded below.

- [Claude Slot A handoff](outputs/nov13/CLAUDE_SLOT_A_HANDOFF.md) for the current proposal, rubric, slide plan, code and verified results.
- [Four-frame replay and audit](outputs/shared_memory_budget/FOUR_FRAME_AUDIT.md) for the command, checks, table and interpretation.
- [Code walkthrough](CODE_WALKTHROUGH.md) and [Heathrow failure figure](outputs/shared_memory_budget/heathrow_006_failure.png) for rehearsal and Q&A.

The [untimed visual QA diagnostic](outputs/shared_memory_budget/gemini_six_recordings/untimed_v1/REPORT.md) completed on four previously inspected source recordings. Selected history scored 4/4 substantive answers versus 0/4 recent, with strict two-state grounding 0/4 for both. Selected retained both frozen states on one question. Two cited pairs outside the frozen groups visibly support the core relative comparison. Gross ledger usage is now $1.45938675, leaving $3.54061325 under $5.

The [taxi-out preflight and scoring](docs/EU_AIRPORT_SCOPE.md#local-taxi-out-preparation-and-scoring) now run end to end on synthetic inputs. The commands prepare matched causal video inputs and separate OFF-minus-cutoff targets, then score paired forecasts against a training-only median. Real scores await verified aligned departures. Neither extension gates Slot A.

The following sections preserve earlier QA, variable-velocity and EU alignment work.

## Latest temporal coverage follow-up

Time-quarter change selection completed 24 Gemini requests. Mean historical span increased from 13.50 s for global change to 17.67 s. It scored 3/18 correct and 2/18 grounded, compared with 4/18 and 2/18 for global change. All selectors have 0/5 grounded two-frame questions. The new rule retained both reference timestamps in 0/5. Verified preflight $0.30692325. Added $0.19744575 conservatively and left $3.80001875 under the cumulative $5 cap. See outputs/shared_memory_budget/gemini_six_recordings/temporal_change_v1/REPORT.md.

## Latest six-recording Gemini comparison and local folder

Gemini 3.8 Flash completed 48 matched requests over 24 questions and six recording groups. Recent and change-selected history scored 2/18 and 4/18 correct answers, with 1/18 and 2/18 fully grounded answers. Both had 6/6 correct control abstentions. All formats valid. Free preflight upper bound $0.61386450. Added $0.32441325 to conservative gross usage, leaving $3.99746450. The project moved to Downloads with the original path linked for compatibility. See outputs/shared_memory_budget/gemini_six_recordings/REPORT.md.

Canonical root: /Users/mayfairmi6/Downloads/generativeai_project. Both decision logs, repository, proposal and all private local data moved together. The former project path links to this folder. The independent joint forecasting and QA review remains pending.

## Latest adopted extension and completed run584920

User adopted shared visual-memory budgets, retaining FlowATC primary. Current proposal is updated: two body pages, references-only page3. Read outputs/shared_memory_budget/REPORT.md, protocol.json, metric_verification.json and run_584920/results.json. Eight capacity-matched CFM arms completed on GAIVI (TITAN RTX,27s,exit0:0);six tests passed. History budgets0/2/4 plus two current frames. Recent ADE7.73/7.28px beats feature-change12.99/7.65 at B2/B4;CV6.99,track-only5.61,current-only11.89. Negative visual-retention result;one old Heathrow clip/weak labels only. Frozen-Qwen adapter exists but event-QA not yet run;zero approved questions,48 blank development review cases.

Validation-led point forecast mitigation finished on GAIVI job 584943. At a scale chosen using Toronto validation, the current-only and four-frame change conditions improve to 6.43 px and 6.41 px on the previously inspected Heathrow sample. The equally mitigated track-only reference is 5.95 px. Five visual arms chose scale zero, equivalent to constant velocity. See outputs/shared_memory_budget/MITIGATION_REPORT.md.

The user asked about variable velocity. The CFM forecasts already allow it. An explicit acceleration baseline using six retained JFK observations was added and tested locally. Validation-selected recent acceleration has ADE 23.27 m versus 22.18 m for two-point CV on the original 667 windows. See outputs/forecast_pilot/variable_velocity_v1/REPORT.md. Extending that baseline to video requires more common past positions and review of camera and label error.

Haneda QA completed on GAIVI 587327. Current-only answered 0/3. Recent, spaced and feature-change at four frames each answered 1/3. The original feature-change citation grounded that answer, but all six attempted citations named the first frame, which the prompt used as an example. Neutral citation audit 587331 reused the answers and frames and produced six invalid mixed abstention/source strings. Strict joint accuracy is 0/3 across all corrected conditions. The oracle recovered only 1/3 answers. See outputs/shared_memory_budget/HANEDA_QA_REPORT.md. This is a five-question, single-recording diagnostic with assistant review. The six-group joint evaluation is pending.

The matched-position video trial completed on GAIVI 587329. All 16 conditional-flow conditions used the same four observed positions and timestamps for each window. The linear reference achieved 5.11 px ADE and acceleration achieved 9.60 px. Best visual CFM reached 9.17 px with a linear reference and 16.23 px with acceleration. The audit recomputed all metrics and confirmed matching inputs. See outputs/shared_memory_budget/variable_velocity_v1/REPORT.md. Results cover the same 14 Heathrow development windows.

Gemini 3.8 Flash passed the Haneda oracle gate with 3/3 grounded answers and 2/2 control abstentions. Matched four-history-frame selection achieved 1/3 grounded answers versus 0/3 for recent frames. The retained 20-second frame accounts for the difference. All 15 outputs passed the structured citation contract. Conservative gross charge $0.10020750 and cumulative balance $4.32187775. Single-recording result with assistant review. See outputs/shared_memory_budget/gemini_haneda_v1/REPORT.md.

Claude owns the slides. Use the scope/accommodation email draft in outputs/professor_scope_update_draft.md. Revised scope and presentation accommodations remain pending instructor confirmation. Earlier handoff sections preserve historical context.

## Start here: completion plan and presentation ownership

The user assigned presentation creation to **Claude**. Read [PROJECT_COMPLETION_PLAN.md](/Users/mayfairmi6/Downloads/generativeai_project/PROJECT_COMPLETION_PLAN.md) for remaining work, dates, owners, acceptance checks and artifact links; [RESEARCH_SCOPE_ASSESSMENT.md](/Users/mayfairmi6/Downloads/generativeai_project/RESEARCH_SCOPE_ASSESSMENT.md) records Gemini readiness and the video-memory/forecasting tradeoff. The plan is a normal local file outside chat. The user emphasized the memory-budget comparison; a matched-budget delayed-QA experiment is a useful candidate, not a newly adopted pivot. FlowATC remains selected. Gemini tuning is not ready and remains optional under the cumulative $5 gate. New copies of the course requirements are in docs/project_guidelines_reference.txt.

Read `AGENTS.md`, `CLAUDE.md` and `PROJECT_DECISIONS.md` first when taking over with Claude or another model. The decision register preserves settled choices and their provenance; use it to resolve stale summaries. This supersedes the historical comparison prompt archived in `outputs/forecast_pilot/HANDOFF_historical_comparison.md`. Use artifact evidence over earlier chat claims. Update this file and `outputs/forecast_pilot/RUN_LOG.md` after material work; append research decisions to `outputs/dataset_v2/decision_log.json`.

## Selected direction and paper roles

The user selected **FlowATC: Aircraft Trajectory Prediction via Flow Matching**, https://arxiv.org/abs/2609.16528, as the primary methodological anchor for forecasting. Question: does selective retention of aircraft history improve probabilistic forecasting under a fixed history budget? This is an original compact conditional-flow-matching pilot, not a reproduction of FlowATC's Transformer or scale. The course permits primary papers from **2021 or later**, including serious arXiv preprints (`tmp/presentation_research/project_guidelines.txt`, lines 130–132). T-CFM (2024), https://arxiv.org/abs/2403.10809, is eligible but supporting efficiency precedent only. Figuet et al., https://journals.open.tudelft.nl/joas/article/view/8468, supports short-term probabilistic aviation forecasting and a collision-risk application. Efficiency is secondary; do not add a required efficiency experiment just to justify that citation.

The original StreamChat memory proposal was approved. Instructor acceptance of the forecasting scope change is **unconfirmed**. Preserve the memory study as an alternative. Current video and trajectory data are not synchronized: these are separate pilots, with no demonstrated multimodal fusion. The existing `outputs/Venkatesan_proposal.tex` was revised in place on November 8 for the staged FlowATC direction. Its PDF has two body pages including the AI declaration, plus a reference-only third page. The previous memory source/PDF are preserved in `outputs/forecast_pilot/proposal_archive/`; instructor acceptance remains pending.

## Latest direction clarification — November 8

The user asked the agent to choose the best overall direction and emphasized that FlowATC is grounded in aviation while the alternatives address subsystems. **Keep FlowATC primary (P002/P015).** The intervening recommendation to return to StreamChat was not adopted or implemented. Overall direction: aircraft forecasting with selective retention of observed history; planned visual compaction must be evaluated through future aircraft positions using aligned data. StreamChat supports visual/temporal memory; AVIS supports evidence-versus-reasoning-effort experiments in the separate VLM/QA component. These are not co-primary anchors. Dialogue memory remains a separate tested diagnostic and possible future interface component; it is absent from current trajectory conditioning. Do not call extra flow samples reasoning rollouts. November 13 core is completed numeric forecasting, with visual integration planned. Scope acceptance remains unconfirmed. The unsent email draft describes a staged scope, not an integrated completed system.

## Verified forecasting evidence

Read `outputs/forecast_pilot/report.html`, `protocol.json`, `data_audit.json`, `source_manifest.json`, `metric_verification.json`, and `run_584141/results.json` before making claims. Four preselected one-hour JFK files from Amelia-10 produce 371 training, 277 validation, and 667 test windows on disjoint days. Low altitude and speed are a ground-movement proxy, not map-certified surface labels. Sixty seconds of history condition thirty seconds of future. Each uniform/recent/change-focused policy retains six of twelve observed states. Selection sees the full past prefix; equal retained memory does not mean equal acquisition cost.

GAIVI job 584141 completed on TITAN RTX, exit 0:0, Slurm elapsed 16 seconds. Each policy uses a 22,156-parameter MLP, seed 17, 1,500 steps, validation checkpoint selection, 20 Euler steps and 20 forecast samples. Test mean-forecast ADE: constant velocity 22.18 m; uniform CFM 25.11 m; recent CFM 24.28 m; change-focused CFM 25.75 m. This is a **negative point-forecast result** with no observed selection advantage. Best-of-20 scores use ground-truth selection and must not be presented as a fair deterministic-baseline win. Energy score does not establish calibration. Single seed, one validation/test day each, correlated windows and independent human audit remain limitations. FlowATC already studies temporal decimation; sparse observations alone are not an established novelty claim.

Code: `scripts/build_forecast_windows.py`, `scripts/forecast_flow_pilot.py`, `scripts/gaivi_forecast_pilot.sbatch`, `scripts/report_forecast_pilot.py`, `scripts/test_forecast_pilot.py`. Two targeted tests passed and metrics were independently recomputed. Raw data are under ignored `data/private/forecast_pilot/`. Remote checkpoints: `/home/a/aravindav/generativeai_video_memory/forecast_pilot/outputs/run_584141/`.

## Latest code/data review

`outputs/forecast_pilot/CODE_REVIEW.md` supplies a five-stop VS Code walkthrough and Q&A. `code_data_audit.json` records 29 passing grouped checks, including all 1,315 raw-window reconstructions and all seven metrics per policy. Two targeted unit tests pass. Same-agent review, not independent human audit. Clarify that full-window filters condition inclusion on future quality/motion; inputs remain past-only. The energy score is time-averaged marginal 2D, not joint trajectory calibration. Frozen results and training code remain unchanged. Slides are still pending.

## Earlier memory evidence

Latest repaired four-condition comparison: `outputs/dataset_v2/video_memory_v5/memory_factorial_v2/report.html` and its protocol. Current-only, visual-only, dialogue-only and combined memory were evaluated with frozen Qwen. All 240 responses passed schema validation and captions had no truncation. Combined joint semantic recall was 2/6, but strict reviewed-grounded joint accuracy remained **0/6**. Explicit alias recovery uses rules, not learned reasoning. Do not claim successful grounded long-term memory or a trained retention policy. The six-turn videos provide limited evidence beyond 60 seconds, not hour-scale memory.

## November 13 delivery

Read `outputs/forecast_pilot/slot_a_plan.html` and `tmp/presentation_research/project_guidelines.txt`. Slot A requires a working pipeline, main result and one baseline; preliminary numbers are allowed when labeled. Ten-minute talk plus six-minute Q&A. Slides due November 12 at 11:59 p.m. Eastern; internal submission target 9 p.m. User preparation block: Thursday November 12, 6–9 p.m. Eastern because the next Saturday is after the presentation. This is a plan, not a newly created reminder. Existing slides have **not** been updated for this forecasting pilot.

Next actions: resolve instructor acceptance of the revised scope using the prepared brief (do not send messages without user authorization); audit code/data and negative results; build focused slides with baseline, mechanism, limitations and failure case; prepare the code walkthrough and personal Q&A rehearsal. If scope is rejected, use the approved memory study and accurately report its limitations. Do not tune against the already inspected test set and then call it confirmatory.

## Costs, model setting and continuity

Current assistant: GPT-6.1 Sol. Recommended main-thread effort: **High** for research decisions, leakage/metric audits and experiment review; Medium is adequate for routine formatting and artifact updates. The user reported changing the setting on November 8; the active effort setting is not independently observable. See `outputs/forecast_pilot/RUN_LOG.md`. Escalate to a stronger model/review when scientific interpretation, leakage or conflicting evidence cannot be resolved; explain the reason before proceeding.

The forecasting pilot made zero paid API calls. Earlier Gemini comparison accounting was about $0.57791475; verify the actual cumulative ledger before any future paid operation. The user's cumulative **$5 cap** remains binding. No paid Gemini training until cost is verified within the remaining cap. Google subscription credits are not assumed usable. GAIVI access has been tested; follow `AGENTS.md` SSH instructions and reuse authenticated connections. Never capture private authentication input.

Local root: `/Users/mayfairmi6/Downloads/generativeai_project`. Repository: https://github.com/MayFairMI6/aircraft-video-context-compaction (private). Recent forecasting/dataset work is local and largely untracked; do not assume GitHub contains it. Inspect git status before staging; preserve unrelated changes. Treat `sources/` as read-only. Follow `AGENTS.md`. Do not restart completed runs just to recover context.

## Additional literature checkpoint

Read `outputs/forecast_pilot/LITERATURE_CHECKPOINT.md` for aviation-language supporting candidates and AVIS 2023/2026 disambiguation. A non-aviation 2026 history-selection + CFM paper requires full-text review before novelty claims; only publisher abstract/extract screened. No change to selected FlowATC anchor.

## Full-text review and revised proposal

`outputs/forecast_pilot/FUTURE_GUIDED_REVIEW.md` reviews the future-guided paper through the USF institutional full HTML. It corrects the abstract-level impression: IA-CFM is training-only, not an inference sampler. Context retention is relevant; raw visual compaction and conversational turns are absent. FlowATC remains primary. The revised proposal is a review draft, not instructor-approved or submitted. No paid call/training was started.

## Supporting bibliography update

User accepted Wan et al. 2026 as supporting literature. Current proposal references: FlowATC primary; StreamChat, AVIS 2026, Amelia and Wan et al. supporting. Qwen remains backbone but is not an extra supporting citation in the compact bibliography. Email revision is a chat draft, unsent.

## Latest visual forecasting feasibility pilot — job584634

Read `outputs/visual_forecast_pilot/REPORT.md` and `status.json`. Completed real-frame-conditioned CFM on GAIVI.88 frames from Taipei/Dubai/Toronto/Heathrow;20/14/14 overlapping windows. Same two annotated past positions supplied to all conditions; frozen ResNet18 features retained4of8 for visual conditions. Approximate LK-assisted assistant-reviewed cockpit points, not independent ground truth or metric/ADS-B alignment. CV ADE6.99px, numeric-onlyCFM6.08, spaced9.38, recent8.66, visual-change10.00. No visual benefit demonstrated; presumed8px label uncertainty is comparable to errors. One seed and one evalclip (military C17) preclude broad claims; exactDubai code inferred notgeolocated. Three tests passed locally/remote; all metrics recomputed. No paid calls. FlowATC remains primary; video-feature conditioning now exists in this bounded pilot, but visual reasoning/dialogue/long-term memory integration does not. The revised proposal and professor-email draft predate this pilot and should describe it with these limits; formal proposal compliance corrections still pending.

## Current proposal compliance update

User requested the visual pilot and format/length fixes. `outputs/Venkatesan_proposal.tex` edited in place; PDF verified as two body pages including the one-line AI declaration, with page3 only references/software/visual-source citations. Required heading order, final question sentence and individual paper descriptions corrected; dated weekly milestones and current visual pilot included. Root `CONTRIBUTIONS.md` records source paths, runtime pins, reviewed hashes and uncommitted status. Built-in compilation and visual inspection pass; validation record is `outputs/proposal_validation.json`. New email draft delivered in chat, not sent. Instructor acceptance and GitHub synchronization remain pending. Earlier instructions saying the proposal predates the visual pilot or format corrections are superseded.

## Shared-budget video reasoning design assessment

User asked whether FlowATC can remain primary while adding the memory-budget comparison and meaningful video reasoning. See [MEMORY_BUDGET_EXTENSION.md](/Users/mayfairmi6/Downloads/generativeai_project/MEMORY_BUDGET_EXTENSION.md). Recommend one shared causal frame-selection manifest feeding a CFM forecaster and a frozen VLM delayed-event answerer; primary forecasting and secondary grounded-QA outcomes measured separately. Needs reviewed same-clip supervision, fresh evaluation, budget/mask model changes and adapter work. This is proposed, not implemented or a new scope approval; current proposal remains untouched.

## 2026-11-08 — timestamp-guided retrieval and EU airport focus

Timestamp-guided retrieval completed 24 requests with Frankfurt first. The same four historical and two current frames per request yielded 18/18 fully grounded answers, 5/5 grounded two-frame comparisons and 6/6 control abstentions. Frankfurt scored 6/6 grounded and 2/2 abstentions. This is assistant-reviewed development data with explicit question timestamps and archive access at question time. Verified preflight $0.30692925, cumulative upper bound $1.50691050. The ledger added $0.17103675 and left $3.62898200 under the $5 cap. See outputs/shared_memory_budget/gemini_six_recordings/question_time_v1/REPORT.md. The EU extension note proposes Frankfurt then Schiphol and additional taxi-out time as the application metric, with aligned flight-level timing as a prerequisite. FlowATC remains the anchor.

## EU taxi-out data feasibility

FlowATC remains primary. Read [EU airport scope](docs/EU_AIRPORT_SCOPE.md) for PRC movement timings, the Frankfurt and Schiphol footage leads, the OpenSky historical-access check and the paired four-frame forecast design. Public OPDI lookup was exercised. Zero video-to-operational-timing pairs are verified. For the presentation, distinguish the completed timestamp retrieval diagnostic from the proposed EU taxi-out forecast.

## QR274 outreach and next data check

The official OUT/OFF request was sent to EUROCONTROL PRU and Schiphol's post-operational contact. The original-footage and reuse request is a posted comment on the source video. [Outreach links and acceptance checks](docs/EU_AIRPORT_SCOPE.md#qr274-records-and-original-footage-requested). Match the original capture clock to the 36C lineup and climb, then use the same cutoff and two current frames to compare four selected against four recent history frames. FlowATC remains the forecasting anchor. The run depends on verified source replies.
