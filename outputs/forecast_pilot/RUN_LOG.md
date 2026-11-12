# Model and work log

## 2026-11-08 — anchor confirmation and takeover preparation

- Model: GPT-6.1 Sol. Active effort: not independently observable. Recommended effort: High. User replied “changed” after this recommendation; record as user-reported setting change, not verified telemetry.
- Selected FlowATC as primary; T-CFM and Figuet remain supporting papers. Verified course cutoff: 2021+, not 2025+. Efficiency remains secondary. Instructor acceptance of forecasting scope remains pending.
- Updated priority decision and protocol; refreshed root HANDOFF.md and preserved historical comparison prompt. No experiments, paid calls, proposal rewrite or slide updates in this run.
- Next: scope resolution, code/data review, slide update and Q&A preparation using existing negative result.

For subsequent runs append date, model, known/recommended effort, actions, evidence, unresolved issues and next step. Do not log secrets.

## 2026-11-08 — shared decision consistency

- User requested settled decisions and user choices be retained consistently across agents. Created root `PROJECT_DECISIONS.md` with stable P001–P014 IDs, provenance, pending decisions, evidence boundaries and a change history.
- Added root `CLAUDE.md` startup/update instructions and linked the register from `HANDOFF.md`. Root managed `AGENTS.md` rejected writes because it is read-only; left it unchanged and preserved its permissions.
- Model: GPT-6.1 Sol; recommended High for research decisions/review, active effort unverified. Documentation only; no experiment or paid call.
- Next work and existing approval/cost gates remain as recorded in the shared register.

## 2026-11-08 — frozen forecasting audit and walkthrough

- User requested continuation and asked whether GPT-6.1 Sol High is adequate. Recommended retaining Sol High for current implementation/review; actual effort remains unverified. Official OpenAI model guidance inspected. No stronger model needed for the checks performed; escalation remains appropriate for unresolved scientific disagreements.
- Added scripts/audit_forecast_pilot.py: 29 grouped checks passed, 1,315 windows reconstructed, all seven metrics recomputed for three policies. Two existing unit tests passed.
- Added CODE_REVIEW.md with VS Code walkthrough, equations, Q&A and gates. Clarified full-window future-conditioned cohort selection, marginal energy score and numeric-ID limits in report/protocol. Frozen training scripts, predictions and metrics unchanged.
- Slides and external scope acceptance remain pending. No training, API calls or GitHub push.

## 2026-11-08 — aviation-priority clarification

- User delegated overall direction selection, then emphasized aviation grounding. Retain FlowATC primary; intervening StreamChat recommendation was not adopted. P015 records rationale and boundaries.
- StreamChat supports visual memory; AVIS supports VLM evidence/reasoning comparison. Dialogue memory is separate; visual-conditioned forecasting remains planned pending aligned data. No change to frozen experiment, no training, no paid calls.
- Updated shared decisions, handoff and priority clarification. Effort recommendation remains Sol High; active setting unverified.

## 2026-11-08 — cross-domain literature checkpoint

- Screened aviation/language/visual/trajectory candidates. Saved LITERATURE_CHECKPOINT.md with verified sources, limitations and a history-compaction + CFM novelty gate. FlowATC remains primary; no universal all-topic anchor verified.
- Disambiguated AVIS 2023 (tool-based visual information seeking) from AVIS 2026 (adaptive visual context/reasoning scaling). No new experiment, paid call or scope change.

## 2026-11-08 — proposal applied; deeper literature review

- User accepted staged FlowATC direction, then requested deeper review of the future-guided CFM paper. Updated existing proposal source; archived prior memory source/PDF. Built-in compiler passes; PDF body two pages, references and AI declaration separate.
- Full HTML accessible through USF browser; reviewed methods, experiments, ablations, failure appendix. Saved FUTURE_GUIDED_REVIEW.md; training-only IA-CFM is distinct from deployed flow sampling. FlowATC remains primary.
- Model GPT-6.1 Sol; recommended High, active setting unverified. No paid calls/training/email/submission/push. Slides remain pending.

## 2026-11-08 — accepted supporting paper and email revision

- Added Wan et al. to proposal background/bibliography; kept four supporting references by removing Qwen report citation while retaining backbone name. FlowATC primary unchanged; IA-CFM training-only and prior compression precedent explicit.
- Updated continuity records and professor email draft. No email sent, new run, paid call or approval. Model GPT-6.1 Sol; High recommended, active setting unverified.

## 2026-11-08 — real video / image-plane forecasting feasibility

- User authorized data search and visual-compaction experiment. Reused authenticated GAIVI after user-private renewal. Published AGVS access/identity/terms unresolved; excluded regional Tartan and synthetic AirTrackSim from this real-video pilot. Acquired licensed Heathrow and Dubai clips, reused Taipei/Toronto.
- Created88 frame/approximate cockpit-point pairs with manualseed+LK and assistant inspection. Four sources;20train14validation14evaluation overlapping windows. Point labels weak; assumed8px uncertainty; Dubai exactcode inferred; C17 typeconfound.
- GAIVIjob584634 COMPLETED0:0 in22s onTITANRTX: frozenResNet18 and52134paramCFM trained1000steps percondition. ADEpx CV6.99,numeric6.08,spaced9.38,recent8.66,change10.00. No visual advantage. Three tests pass local/remote; metrics recomputed and source/protocol/label hashes verified.
- SolHigh recommendation remains sufficient; active effort unverified. No paid API/training, email, proposal approval or GitHub push. Remote checkpoints preserved; report and credits saved under outputs/visual_forecast_pilot.
- User's scope question: FlowATC remains main; current video pilot is image-conditioned, track-assisted forecasting, distinct from earlier videoQA/dialogue memory. Update professor wording accordingly; proposal strict-format corrections and slide updates remain pending.

## 2026-11-08 — proposal visual pilot and strict-format revision

- Edited existing LaTeX in place, archived prior source/PDF. Included completed track-assisted visual pilot, weak labels and negative results; retained FlowATC plus four supporting papers.
- Corrected final question sentence, background sentence structure, dated weekly milestones and one-line AI declaration inside page2. Created root CONTRIBUTIONS.md with provenance, hashes and uncommitted status.
- Built-in compiler passed. Three-page PDF rendered/inspected: two body pages (all nonreference content) plus reference-only page. Validation in outputs/proposal_validation.json.
- Full professor email updated in chat; not sent. No training/API calls or push. SolHigh recommendation unchanged; active setting unverified.

## 2026-11-08 — final completion plan and scope/readiness clarification

- Created root PROJECT_COMPLETION_PLAN.md and RESEARCH_SCOPE_ASSESSMENT.md for use independently of Codex; copied course requirements unchanged to docs/project_guidelines_reference.txt. Updated CLAUDE.md and HANDOFF.md startup pointers.
- Claude owns presentation preparation per user. Plan distinguishes Slot A from December 11 report/code completion; undergraduate main comparison + baseline + ablation and labeled single-seed allowance verified in supplied guidelines.
- Reviewed v5 QA/source counts, repaired-memory results, old quarantined Gemini export, numeric/visual feasibility status and current official Google tuning guidance. Current material is not certified Gemini-tuning-ready; no cost verified for the new 108-example export.
- User emphasized memory budgets. Documented useful matched-budget recent/selected delayed-QA comparison and zero-memory reference with a budget sweep. This is not an adopted change from FlowATC.
- Model GPT-6.1 Sol; High remains recommended for scientific audit, active setting not observable. No stronger effort required for this documentation/assessment. No new experiment, upload, paid call, training, email, reminder, commit, push or submission.

## 2026-11-08 — shared visual-memory extension design

- Read current local protocols/code and FlowATC full HTML, including section6.4 temporal-stride retraining; checked StreamChat primary abstract.
- Created root MEMORY_BUDGET_EXTENSION.md: same retained frame manifest for CFM and frozen-VLM event QA, fixed common current/track input, tentative historical budgets0/2/4, reviewed same-clip targets and fresh-source evaluation.
- FlowATC remains primary; video QA is a secondary evidence-preservation outcome. Proposal/source/experiments unchanged. No paid operation, training, email or push. Sol High recommendation unchanged; actual effort setting not observable.

## 2026-11-08 — adopted shared-memory implementation and GAIVI584920

- User adopted design;existing proposal updated in place and built-in compiler passed.2bodypages plus reference-only3rd;AI included. Previous source/PDF archived.
- Shared inference manifest336rows for48 existing windows, separate forecasting targets and QA queue. Fixed6slot mask-aware CFM;seven visual conditions plus track-only;frozen-Qwen adapter and review-gated QA export.
- Auth renewed privately and reverified using approved helper. GAIVI584920 completed0:0,TITAN RTX,27s. All6tests passed remote;local5pass1PyTorchskip.32armmetrics recomputed,target/CV arrays matched. No visual benefit;see shared report.
- User requested completing event QA and mitigation. Started source/event review and froze validation-only point-shrinkage diagnostic;no new confirmation claim on old Heathrow source. No paid call/tuning,email,commit/push. Sol High remains sufficient;active effort not observable.

## 2026-11-08 — mitigation and variable velocity diagnostics

- GAIVI job 584943 completed in 8 s on TITAN RTX with exit 0:0. Reproduced prior samples and applied validation-selected CV-residual shrinkage. Recomputed saved point metrics and validated the selected scale. Current-only and change-B4 fall to 6.44 and 6.42 px. The equally mitigated track-only result is 5.95 px. Five arms select pure CV. Previously inspected sources limit interpretation.
- Added past-only regularized acceleration and smoothed linear baselines using the same six retained states as CFM. Three targeted tests passed. Recent acceleration ADE 23.27 m and CV 22.18 m on the 667 old JFK evaluation windows. CPU only.
- Reviewed the four old clips and acquired an official Haneda transcode segment with source terms recorded. Five assistant-reviewed probes and an oracle evidence control are ready. Offline coverage complete for no history, recent and spaced controls. Feature encoding and frozen-Qwen inference await GAIVI reauthentication. The full 24-probe joint evaluation remains pending.
- Updated the local draft scope email, proposal validation and Claude handoff. No paid calls or tuning. Instructor acceptance remains pending.

## 2026-11-08 — completed Haneda QA and matched-position velocity

- Verified a renewed GAIVI session. Job 587327 completed 40 frozen-Qwen requests in 1 min 42 s. Job 587331 reused all answers and reran six citations in 24 s after removing the first-source example. The neutral scorer accepted zero grounded answers. The oracle answered 1/3 and every condition abstained on both unobservable controls.
- Job 587329 completed 16 four-position video forecasting arms in 40 s. All metrics were recomputed from saved predictions. Shared observed points and frame manifests match across references. The validation-selected acceleration reference had ADE 9.60 px versus 5.11 px for the four-position linear reference.
- Original runner snapshots retained in the corresponding result directories. Updated local reports, decision log and Claude handoff. No paid API calls or tuning.

## 2026-11-08 — completed capped Gemini Haneda comparison

Gemini 3.8 Flash passed the Haneda oracle gate with 3/3 grounded answers and 2/2 control abstentions. Matched four-history-frame selection achieved 1/3 grounded answers versus 0/3 for recent frames. The retained 20-second frame accounts for the difference. All 15 outputs passed the structured citation contract. Conservative gross charge $0.10020750 and cumulative balance $4.32187775. Single-recording result with assistant review. See outputs/shared_memory_budget/gemini_haneda_v1/REPORT.md.

## 2026-11-08 — six-recording Gemini run

Gemini 3.8 Flash completed 48 matched requests over 24 questions and six recording groups. Recent and change-selected history scored 2/18 and 4/18 correct answers, with 1/18 and 2/18 fully grounded answers. Both had 6/6 correct control abstentions. All formats valid. Free preflight upper bound $0.61386450. Added $0.32441325 to conservative gross usage, leaving $3.99746450. The project moved to Downloads with the original path linked for compatibility. See outputs/shared_memory_budget/gemini_six_recordings/REPORT.md.

## 2026-11-08 — time-quarter change selection

Time-quarter change selection completed 24 Gemini requests. Mean historical span increased from 13.50 s for global change to 17.67 s. It scored 3/18 correct and 2/18 grounded, compared with 4/18 and 2/18 for global change. All selectors have 0/5 grounded two-frame questions. The new rule retained both reference timestamps in 0/5. Verified preflight $0.30692325. Added $0.19744575 conservatively and left $3.80001875 under the cumulative $5 cap. See outputs/shared_memory_budget/gemini_six_recordings/temporal_change_v1/REPORT.md.

## 2026-11-08 — timestamp-guided retrieval and EU airport focus

Timestamp-guided retrieval completed 24 requests with Frankfurt first. The same four historical and two current frames per request yielded 18/18 fully grounded answers, 5/5 grounded two-frame comparisons and 6/6 control abstentions. Frankfurt scored 6/6 grounded and 2/2 abstentions. This is assistant-reviewed development data with explicit question timestamps and archive access at question time. Verified preflight $0.30692925, cumulative upper bound $1.50691050. The ledger added $0.17103675 and left $3.62898200 under the $5 cap. See outputs/shared_memory_budget/gemini_six_recordings/question_time_v1/REPORT.md. The EU extension note proposes Frankfurt then Schiphol and additional taxi-out time as the application metric, with aligned flight-level timing as a prerequisite. FlowATC remains the anchor.

## 2026-11-08 — four-frame local replay and presentation handoff

Replayed the saved GAIVI 584920 metrics for all eight arms and the two-point constant-velocity baseline on the local CPU. Verified frozen runner and selector hashes, four source videos and 88 frames, all 336 manifest rows, 48 targets, 48 matched four-frame groups and common held-out cases. An independent subagent re-decoded the 88 frames and independently computed the metrics. A second subagent checked the input-to-error walkthrough. Eight local tests passed and the PyTorch-only mask test was skipped locally. Updated the report to distinguish ADE from FDE, and recorded the leave-one-window-out sensitivity. Wrote the Heathrow case figure and prepared the Slot A handoff and code walkthrough. Saved predictions were the reproduction boundary. No cluster job, paid API request or training was required. [Audit](../shared_memory_budget/FOUR_FRAME_AUDIT.md) · [Walkthrough](../../CODE_WALKTHROUGH.md) · [Claude handoff](../nov13/CLAUDE_SLOT_A_HANDOFF.md)

## 2026-11-08 — untimed visual QA and taxi-out pipeline

Completed 12 capped frozen Gemini 3.8 Flash inference calls after freezing questions and evidence and verifying an exact $0.15336750 preflight bound. Conservative ledger increase $0.08836875, cumulative $1.45938675, remaining $3.54061325. All six request pairs matched in counted tokens. The separate blinded answer review gave selected 4/4 and recent 0/4 substantive answers, strict grounding 0/4 each. No tuning. The taxi-out preflight and scorer ran on synthetic fixtures, with 11 focused tests passing. No real taxi-out forecast or training. Updated Claude's handoff with the supplementary evidence and kept FlowATC as the primary paper. [QA report](../shared_memory_budget/gemini_six_recordings/untimed_v1/REPORT.md) · [Taxi-out documentation](../../docs/EU_AIRPORT_SCOPE.md#local-taxi-out-preparation-and-scoring)

## 2026-11-10 — email check and Slot A readiness

Reviewed the EUROCONTROL reply, checked the direct Schiphol thread and searched connected Gmail for the instructor request and decision. Recorded the evidence limits and prepared audited memory-deck copy corrections after the user reported Claude unavailable. The slide PDF remains the review draft. No new experiment or correspondence. [Presentation readiness](../nov13/PRESENTATION_READINESS.md#november-10-fallback-check) · [QR274 email status](../../docs/EU_AIRPORT_SCOPE.md#november-10-email-update)

## 2026-11-11 — FlowATC Slot A checkpoint

Recorded user-confirmed FlowATC approval. Rechecked the saved JFK point errors and replayed the four-frame Heathrow forecast with case heathrow_006. Prepared slide content, Q&A and a preview using the existing slide palette. The rehearsal and submission remain personal course tasks. [Checkpoint](../nov13/PRESENTATION_READINESS.md#november-11-flowatc-checkpoint)

## 2026-11-11 — Claude built the Slot A deck (branch slides/flowatc-nov13, uncommitted)

Built the editable deck, Canvas PDF and rehearsal sheet in `outputs/nov13/flowatc_deck/`. All slide metrics were regenerated from saved predictions. Both read-only audits passed. Post-hoc track-bootstrap intervals, an RMSE check and a sample-count check are labelled as post hoc. Corrections: one JFK training hour (KJFK_63 yielded zero windows), last-step checkpoints, and spaced B4 also drifted in heathrow_006. No training, sampling, paid calls, submission, commit or push. [Deck README](../nov13/flowatc_deck/README.md)
