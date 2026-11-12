# Project decisions and user choices

Current as of November 8, 2026 (America/New_York). This is the shared record for Claude, Codex and other agents. It records user choices separately from recommendations, observed results and unresolved approvals. Read this together with `AGENTS.md` and `HANDOFF.md` before acting.

## How to use and maintain this record

- Current explicit user instructions take precedence. Within this record, apply the latest explicit superseding entry; do not infer a change from an older proposal, README, prompt or artifact.
- Keep stable decision IDs. Add a dated change-history entry when a decision changes, naming the old and new decision and its source. Preserve the old choice in that history rather than silently erasing it.
- Mark provenance as **user choice**, **accepted recommendation**, **course requirement**, **observed evidence**, or **agent recommendation**. A recommendation is not user approval; a user's scope choice is not instructor approval.
- Settled choices should be carried forward without repeatedly asking the user. Reopen them when the user changes direction, a documented requirement conflicts, or new evidence makes the choice infeasible. Explain the specific reason and record it.
- Before a run, read this file and inspect the relevant artifacts and Git status. After material work, update this file if a decision changes, then update `HANDOFF.md` and append `outputs/forecast_pilot/RUN_LOG.md`. For dataset/experiment decisions, also append the existing `outputs/dataset_v2/decision_log.json`; keep the files consistent through links and IDs.
- Record outcomes as evidence, not decisions. Pending and planned work stays pending until checked. Do not assume GitHub is synchronized with local files. Concurrent agents should coordinate edits and reread the latest file before saving to avoid overwriting each other.
- Never store credentials, authentication input or payment details. Paper recommendations do not authorize paid calls, sending email or publishing artifacts.

## Current decisions

| ID | Status and provenance | Decision | Source / boundary |
|---|---|---|---|
| P001 | Settled — user choice | Preserve the broader interests in aviation, visual/spatial reasoning, retained history, dialogue and generative forecasting. Use Slot A requirements to prioritize a manageable experiment. | User priorities: “a combination of everything we discussed”; “look at the requirements on slota guidance.” This is motivation, not evidence that all components are implemented. |
| P002 | Settled — user choice | FlowATC is the selected primary methodological anchor for the forecasting direction. | User: “adopt flowchart” interpreted as FlowATC in context, followed by acceptance. Paper: https://arxiv.org/abs/2609.16528. `outputs/forecast_pilot/priority_decision.json`; dataset decision D029. |
| P003 | Settled — accepted recommendation | T-CFM (2024) is supporting efficiency precedent, not a second primary anchor. Figuet supports short-term probabilistic aviation forecasting and risk motivation. Keep inference efficiency secondary to forecasting quality and history retention for Slot A. | User: “ok do this” after the paper-role recommendation. Supporting does not mean a required reproduction. |
| P004 | Verified — course requirement | Primary papers may be from 2021 or later, including serious arXiv preprints. A 2024 paper is eligible. | `tmp/presentation_research/project_guidelines.txt`, lines 130–132. No verified 2025 cutoff. |
| P005 | Confirmed by user | FlowATC forecasting scope approved for Slot A. | User confirmation on November 11 supersedes the earlier scope contingency. Presentation accommodation details are separate. |
| P006 | Settled — accepted experiment plan | Pilot question: does selective retention improve probabilistic aircraft forecasting under a fixed history budget? Compare six retained states with uniform, recent and change-focused selection, plus constant velocity. | `outputs/forecast_pilot/protocol.json`; D028. The compact MLP differs from FlowATC's architecture and scale. Protocol revisions must be versioned; inspected test data cannot become a fresh confirmatory holdout. |
| P007 | Settled — user choice | Use major international airports. GAIVI is available and tested; the 48-GB MacBook Pro supports preparation/local work. Contingencies concern technical failure, data quality, accuracy and runtime. | Repeated user choices. Current forecasting evidence is JFK only; earlier video examples cover other airports separately. Do not imply completed multi-airport forecasting. |
| P008 | Settled — user choice; memory-study scope | Prepare 108 high-quality training examples with separate validation/test sets; no quota padding. Existing dataset target/split is 108/24/36. | User requested at least 100 and accepted 108; dataset D001. These counts refer to video-memory examples, not forecasting windows. Independent sources and human review remain limitations. |
| P009 | Settled — user choice | Paid API/training expenditure is capped at cumulative $5. Verify remaining costs before any paid training. Prior key creation/comparison was authorized; do not treat that as unlimited future spending. | User reaffirmed “u can keep the 5$ limit.” Earlier comparison ledger: $0.57791475 conservatively accounted; verify current cumulative ledger before use. Forecast pilot had zero paid calls. |
| P010 | Settled — user choice | Keep GPU accounting only where useful for documentation; GAIVI resources can be used for appropriate experiments. | User first said omit GPU records, then allowed them if needed for documentation. No requirement for an extra GPU-usage reporting task. |
| P011 | Settled — user preference; deadline-specific exception is a plan | Prefer one evening work session, mostly Saturday. Slot A preparation plan uses Thursday November 12, 6–9 p.m. Eastern because Saturday November 14 is after the talk. | Saturday/evening/single-session preferences are explicit; Thursday is the current agent plan, not independently confirmed calendar availability. No reminder was created by the latest handoff work. |
| P012 | Verified — deadline and presentation requirements | November 13 Slot A; slides due November 12 at 11:59 p.m. Eastern. Need a working pipeline, main result and one baseline; preliminary results may be labeled. Ten-minute presentation plus six-minute Q&A. | Supplied course guidelines and confirmed slot. Internal 9 p.m. submission target is a plan. Slides for the forecasting direction remain pending. |
| P013 | Settled — user preference | Use a specific, technical title and natural language; avoid generic labels and unnecessary administrative front matter. Preserve fields that the destination actually requires. | User writing choices and supplied global instructions. Preserve required proposal format; the staged FlowATC revision and visual pilot are now in the source, with instructor acceptance pending. |
| P014 | Settled — user instruction | Warn when a change in model/effort is warranted. Maintain shared decisions, choices, evidence and handoff state so Claude can take over. | Current user request. Model observed: GPT-6.1 Sol. High effort recommended for research decisions/audits; active effort not observable. User said “changed”; do not report verified effort telemetry. |

| P015 | Selected by agent under explicit user delegation, informed by user correction | Keep FlowATC as overall primary anchor because aircraft forecasting is the central domain task. StreamChat supports bounded visual/temporal memory; AVIS supports the separate evidence-versus-reasoning-effort hypothesis. Visual-conditioned forecasting is planned, not demonstrated. | User asked to select the best direction, then emphasized FlowATC's aviation grounding. This preserves P002; the intervening recommendation to return to StreamChat was not adopted or implemented. Dialogue memory remains a separate implemented diagnostic and possible interface extension, not a measured component of current numeric forecasting. |

## Evidence that constrains interpretation

These are findings and limitations, not reasons to silently change the selected question.

- **Forecast pilot:** GAIVI job 584141 completed. Four JFK hourly source files; 371/277/667 training/validation/test windows. Test mean-forecast ADE: CV 22.18 m, uniform CFM 25.11 m, recent 24.28 m, change-focused 25.75 m. Negative point-forecast result; no demonstrated selection advantage. One seed; ground-movement proxy; no map certification or calibration claim. Best-of-20 is an oracle selection metric. See `outputs/forecast_pilot/report.html` and `run_584141/results.json`.
- **Memory study:** repaired comparison has combined joint semantic recall 2/6 but strict reviewed-grounded joint accuracy 0/6. Explicit alias recovery uses rules. No established successful grounded long-term memory or learned retention policy. See `outputs/dataset_v2/video_memory_v5/memory_factorial_v2/report.html`.
- **Integration:** videos and trajectory data are separate pilots with no synchronized multimodal fusion. Optical flow for frame selection is distinct from generative flow matching. Frozen Gemini/Qwen reasoning is distinct from training the trajectory predictor.
- **Outstanding:** instructor scope acceptance, forecasting slide update, personal code/Q&A preparation and independent review. Gemini adaptation, diffusion comparison, calibration and multi-airport transfer remain planned. Existing `outputs/Venkatesan_proposal.tex` is now a staged FlowATC revision draft; approved memory source/PDF are archived in `outputs/forecast_pilot/proposal_archive/`. Instructor acceptance is pending.

## Change history

### 2026-11-08 — initial shared decision register

Created at the user's explicit request to retain settled decisions and user choices consistently across agents. Consolidated current choices from the conversation, dataset decisions D001–D029 and forecasting artifacts. No new experiment, scope approval, paid call, proposal revision or GitHub synchronization is implied by this documentation update. Existing experiment decisions remain in their original log.

Future changes: append the date, decision ID, previous choice, replacement, provenance, reason and affected artifacts. If facts conflict, record the conflict explicitly and resolve it using source evidence before making consequential changes.

### 2026-11-08 — audit findings; P006 preserved

The user requested continued work. Completed 29 grouped offline consistency checks and two targeted unit tests; reconstructed all 1,315 windows and recomputed all metrics. Findings clarify cohort selection and metric definitions; they do not change the selected anchor or experiment. See `outputs/forecast_pilot/CODE_REVIEW.md`. Existing results remain frozen. Before a new confirmatory experiment, version a prefix-eligibility protocol and reserve fresh holdout data. No paid calls or training in this run.

### 2026-11-08 — overall direction resolved after aviation-priority clarification

P002 remains active. The agent's intervening recommendation to return to StreamChat over-weighted subsystem fit; it was not adopted or implemented. Under the user's explicit delegation to select, and subsequent emphasis on aviation grounding, select FlowATC as the overall anchor. Define the direction as aircraft forecasting with selective retention of observed history, with visual evidence as a planned extension. StreamChat and AVIS support individual mechanisms. Current November 13 evidence is numeric forecasting plus separate memory diagnostics; no integrated visual forecasting or dialogue-conditioned forecasting claim. AVIS-inspired extra-reasoning comparison belongs to video QA and remains planned, not a way of sampling flow trajectories. Earlier email draft remains unsent and should accurately describe this staged scope.

### 2026-11-08 — applied staged scope; full-text method review

User accepted applying the staged FlowATC direction. Revised existing proposal in place, preserving the memory proposal in proposal_archive. FlowATC primary plus StreamChat/AVIS/Amelia/Qwen supporting; completed numeric versus planned visual/dialogue components explicit. Full-text review of the future-guided paper found training-only CFM, numeric history and map context, no dialogue or raw visual compaction. See FUTURE_GUIDED_REVIEW.md. No new anchor, training, paid call, approval or submission.

### 2026-11-08 — supporting literature accepted

User explicitly requested adding the future-guided paper as supporting literature. Proposal now cites FlowATC plus four supporting references: StreamChat, AVIS 2026, Amelia and Wan et al. 2026. Qwen remains the named backbone; its technical report is omitted from this compact proposal bibliography to respect the four-supporting-reference limit. Training-only IA-CFM distinction and novelty precedent stated. Email draft updated in chat; not sent. No instructor approval inferred.

### 2026-11-08 — authorized real-video feasibility experiment

User requested aligned major-airport video/trajectory data and a small experiment before November13, retaining FlowATC. Constructed approximate aligned image-point supervision from licensed real clips rather than claiming an acquired video/ADS-B dataset. GAIVI584634 completed numeric-only and three four-feature retention conditions. No visual benefit demonstrated. Weak labels, oracle observed tracks, camera-relative coordinates, overlapping windows and very small source count are mandatory qualifications. Treat this as supplemental development evidence; no anchor change, paid tuning or operational claim. See outputs/visual_forecast_pilot/REPORT.md.

### 2026-11-08 — requested proposal compliance corrections completed

User explicitly requested adding visual results, fixing format/length and a full email draft. Final PDF: two pages of all proposal content including AI declaration, then references only. The current request supersedes the earlier preference to place AI disclosure after references. Kept required name/enrolment fields; question ends its paragraph; one sentence per background paper; dated milestone rows; contribution table plus root CONTRIBUTIONS.md. All run claims distinguish completed numeric/visual pilots from separate dialogue work and planned learned retention/reasoning. Scope approval and Git synchronization remain pending; email draft only.

### 2026-11-08 — final completion plan, Claude presentation ownership and memory-budget assessment

User explicitly assigned presentation creation to Claude and requested a completion plan in the project folder outside Codex. PROJECT_COMPLETION_PLAN.md now records tasks, owners, deadlines, rubric and artifact links. RESEARCH_SCOPE_ASSESSMENT.md distinguishes candidate Gemini data from tuning-ready data and explains that the forecasting pivot reduces the measured role of language-based video reasoning. User emphasized that memory budget is central; a fair recent-versus-selected delayed-QA comparison with a budget sweep would test the original idea. This is a research recommendation, not user acceptance of another anchor/scope change. P002/P015 remain active. No paid training, experiment, email, reminder, submission, commit or push in this update.

### 2026-11-08 — proposed shared visual-memory budget extension

User asked for changes needed to keep FlowATC primary and meaningful video reasoning. MEMORY_BUDGET_EXTENSION.md recommends common retained frame IDs for a forecasting head and frozen-VLM delayed-event QA, fixed current information, matched historical budgets and separate metrics. Current numeric and QA results cannot establish this integration. Same-clip labels, mask-aware budgeting, source review and a new protocol are prerequisites. This is a design recommendation awaiting adoption; no new anchor, proposal revision, approval or experiment.

### 2026-11-08 — user adopted shared visual-memory extension (P016)

User: “do it”, accepting FlowATC primary with shared retained video evidence for primary forecasting and secondary delayed-event QA. Proposal updated and compiled within two body pages plus references. Shared manifest, fixed-capacity masks and frozen-Qwen adapters implemented. GAIVI584920 completed0:0 in27s on TITAN RTX;all six tests passed;all four metrics per eight arms recomputed. Recent beats feature-change at B2 andB4, and no visual arm beats CV or track-only. Review queue has48 unannotated development cases;the target24 reviewed probes/six recording groups is not fulfilled by these placeholders. Instructor scope acceptance pending. No paid calls/tuning, email, Git commit or push.

### 2026-11-08 — point forecast mitigation, acceleration comparator and Haneda diagnostic

Keep the original test predictions frozen. Select the point forecast residual scale on Toronto validation, then report its effect on the previously inspected Heathrow sample as exploratory. Job 584943 completed and its metrics were recomputed. Add a regularized constant-acceleration comparator to the numeric pilot. Use only retained past positions and choose its penalty on JFK validation. The recent acceleration comparator remains above CV in ADE. Five Haneda probes are prepared from one licensed source, with assistant review and frame coverage computed. Full QA inference awaits GAIVI renewal. Preserve independent review and source diversity as gates for the planned joint evaluation.

### 2026-11-08 — Haneda and matched-position velocity results

Jobs 587327 and 587331 completed. Four-frame feature change matched recent history at 1/3 correct answers. Its initial citation success was sensitive to a prompt that named the first identifier. A neutral recheck held the answers fixed and rejected all six mixed abstention and source strings. Keep both runs. Job 587329 completed paired video sweeps using the same four observed points, with 5.11 px linear and 9.60 px acceleration reference ADE. Both findings are developmental. A Gemini oracle test would address remaining reader ambiguity after repairing the citation contract and verifying cost.

## 2026-11-08 — Gemini Haneda oracle gate and matched-budget comparison

Gemini 3.8 Flash passed the Haneda oracle gate with 3/3 grounded answers and 2/2 control abstentions. Matched four-history-frame selection achieved 1/3 grounded answers versus 0/3 for recent frames. The retained 20-second frame accounts for the difference. All 15 outputs passed the structured citation contract. Conservative gross charge $0.10020750 and cumulative balance $4.32187775. Single-recording result with assistant review. See outputs/shared_memory_budget/gemini_haneda_v1/REPORT.md.

## 2026-11-08 — matched six-recording Gemini comparison and relocation

Gemini 3.8 Flash completed 48 matched requests over 24 questions and six recording groups. Recent and change-selected history scored 2/18 and 4/18 correct answers, with 1/18 and 2/18 fully grounded answers. Both had 6/6 correct control abstentions. All formats valid. Free preflight upper bound $0.61386450. Added $0.32441325 to conservative gross usage, leaving $3.99746450. The project moved to Downloads with the original path linked for compatibility. See outputs/shared_memory_budget/gemini_six_recordings/REPORT.md.

## 2026-11-08 — temporal coverage follow-up

Time-quarter change selection completed 24 Gemini requests. Mean historical span increased from 13.50 s for global change to 17.67 s. It scored 3/18 correct and 2/18 grounded, compared with 4/18 and 2/18 for global change. All selectors have 0/5 grounded two-frame questions. The new rule retained both reference timestamps in 0/5. Verified preflight $0.30692325. Added $0.19744575 conservatively and left $3.80001875 under the cumulative $5 cap. See outputs/shared_memory_budget/gemini_six_recordings/temporal_change_v1/REPORT.md.

## 2026-11-08 — timestamp-guided retrieval and EU airport focus

Timestamp-guided retrieval completed 24 requests with Frankfurt first. The same four historical and two current frames per request yielded 18/18 fully grounded answers, 5/5 grounded two-frame comparisons and 6/6 control abstentions. Frankfurt scored 6/6 grounded and 2/2 abstentions. This is assistant-reviewed development data with explicit question timestamps and archive access at question time. Verified preflight $0.30692925, cumulative upper bound $1.50691050. The ledger added $0.17103675 and left $3.62898200 under the $5 cap. See outputs/shared_memory_budget/gemini_six_recordings/question_time_v1/REPORT.md. The EU extension note proposes Frankfurt then Schiphol and additional taxi-out time as the application metric, with aligned flight-level timing as a prerequisite. FlowATC remains the anchor.

## 2026-11-08 — Frankfurt and Schiphol taxi-out feasibility

User reaffirmed FlowATC as the anchor and reported an existing OpenSky account. Use Frankfurt and Schiphol for an aligned video and taxi-out feasibility study. The 2026 PRC challenge documents the right flight-level fields for both airports, with access pending. Public OPDI files were queried for footage leads. The likely Schiphol candidate starts on the runway in OPDI and has no verified off-block label. The existing Frankfurt clip predates the PRC training year, and the newer footage lead lacks confirmed date, continuity and reuse. No verified pairs or EU taxi-out accuracy results yet. Freeze a matched four-history-frame comparison at the same pre-takeoff cutoff with two identical current frames. The acquisition, validation and fallback plan is in [EU airport scope](docs/EU_AIRPORT_SCOPE.md).

## 2026-11-08 — OpenSky Trino access confirmed by user

Prepared private, read-only ground-coverage queries for the candidate Schiphol flight and a known Frankfurt control. The Frankfurt video's stated June 2025 date conflicts with the listed storage period for its reported aircraft. Keep it unpaired pending original capture evidence. Browser sign-in and live query results are pending. The EU taxi-out evaluation still requires verified timing endpoints and aligned footage.

## 2026-11-08 — authenticated Trino probes completed

Verified read-only access via browser sign-in. Schiphol has 696 ground observations and a 21-second maximum ground gap, expanding the prior runway-only public lookup. Frankfurt's control has 71 ground observations and a 373-second gap. Keep raw exports private. Use Schiphol first for segment-level synchronization, with an unedited original or a verified continuous excerpt and operational timings required before paired scoring. No verified video-to-operational-timing pairs or forecast results at this checkpoint. FlowATC remains primary.

## 2026-11-08 — Schiphol synchronization and forecast gate

The user asked to run matched four-frame forecasting only if alignment and operational timing were verified. Original video playback and the exact-date flight record support the likely identity. The viewed climb is around 3:56–4:03 and the Trino sustained climb around 14:24:11–14:24:20 UTC. Centerline geometry verifies runway 36C for the track. A one-event provisional offset lacks independent pre-cutoff verification. The first ADS-B airborne flag precedes the climb. Operational AOBT and ATOT remain unverified and the PRC archive returned a sign-in error. No matched forecasting run was started. See [EU airport scope](docs/EU_AIRPORT_SCOPE.md).

## 2026-11-08 — second Schiphol landmark and parallel workflow

User requested an end-to-end check without intermediate confirmation, with parallel subagents whenever feasible and explicit model/effort settings. Used Sol High for the independent official-timing search and Astra Medium for the alignment audit while the main thread inspected footage and queried the authenticated Trino catalog. The video shows the runway 36C lineup at about 3:22–3:27. Its provisional clock offset and the climb offset do not overlap under the nominal event brackets, with a two-second gap sensitive to event uncertainty. The independent search found an archived 14:10 UTC departure candidate mapped from an ETD field. Official AOBT and ATOT were not obtained. Keep the case outside scored runs, continue with the PRC/APDF movement row and independently timed footage when available, and retain FlowATC and the four-frame paired design. [Revised plan](docs/EU_AIRPORT_SCOPE.md)

## 2026-11-08 — operational record and unedited footage requested

User authorized outreach for QR274 actual OUT/OFF and the creator's original footage in parallel. Sent and verified Gmail messages to EUROCONTROL PRU and Schiphol's post-operational contact. Posted and verified the Spanish request on the creator's original YouTube video, asking to arrange a private transfer and confirm research and presentation reuse. Recorded the reply locations and acceptance checks in [EU airport scope](docs/EU_AIRPORT_SCOPE.md). Continue directly with source verification when replies and the file are available. FlowATC stays primary. Keep the four-frame comparison conditional on verified timing and alignment.

For subsequent project correspondence, use **Aravinda** as the signature. The user supplied this preference after the two operational-data emails had already been sent. Preserve the sent records. The public creator request contains no written signature.

## 2026-11-08 — four-frame replay and Slot A handoff

The user requested reproduction and audit of the saved four-frame comparison, a Claude handoff and a code walkthrough, with FlowATC retained and no dependency on pending replies. The matched run 584920 inputs and metrics replayed successfully. Use the corrected metric statement in the presentation: recent B4 beats CV on FDE and trails it on ADE. Track-only CFM has the lowest ADE and FDE. Recent and feature change each win seven overlapping windows on ADE, and the mean ranking is sensitive to leaving out one window. Preserve the JFK numeric result as the main completed experiment. The Heathrow pilot is developmental and distinct from timestamp-assisted QA and the proposed EU taxi-out comparison. Claude still owns slide preparation. [Four-frame audit](outputs/shared_memory_budget/FOUR_FRAME_AUDIT.md) · [Slot A handoff](outputs/nov13/CLAUDE_SLOT_A_HANDOFF.md)

## 2026-11-08 — timestamp-free visual QA and taxi-out preparation

The user asked to complete tasks 2 and 3 as far as possible without awaiting replies. FlowATC remains the sole primary paper. The timestamp-free visual QA diagnostic used four existing recording groups and two controls, matched four-history/two-current inputs, and a separate answer reviewer blind to the policy. Selected history yielded 4/4 substantive answers against 0/4 recent, with 0/4 strict two-state grounding in both arms. The post-run review identifies two visually valid relative comparisons outside the frozen groups. The real taxi-out comparison still depends on verified aligned departures. Its local target preparation and paired scoring now pass synthetic tests. These extensions are optional context for Slot A. The four-frame forecasting audit, numerical result, baseline and code walkthrough supply the technical presentation inputs. [QA diagnostic](outputs/shared_memory_budget/gemini_six_recordings/untimed_v1/REPORT.md) · [Taxi-out preparation](docs/EU_AIRPORT_SCOPE.md#local-taxi-out-preparation-and-scoring)

## 2026-11-10 — presentation fallback and QR274 response

The user reported that Claude is unavailable. Connected Gmail contained no matched sent instructor request or response on revised scope or accommodation. The USF course channels were outside the check. The existing November 10 contingency remains applicable if the revision stays unconfirmed. The archived memory deck is a pre-audit draft. Its metrics reproduce and the required copy corrections are recorded in the readiness file. FlowATC remains the forecasting anchor. EUROCONTROL declined flight-level release and said it would forward the request to EHAM. Its expected late-November OPDI endpoints are derived estimates. This reply does not supply the official labels or advance QR274 to scoring. [Presentation readiness](outputs/nov13/PRESENTATION_READINESS.md#november-10-fallback-check) · [QR274 email status](docs/EU_AIRPORT_SCOPE.md#november-10-email-update)

## 2026-11-11 — FlowATC scope approval and Slot A preparation

The user confirmed FlowATC approval. The approved forecasting presentation uses JFK as the main result and the Heathrow C-17 comparison as a feasibility case. The technical evidence and replay are complete for Slot A. Prepared the slide content and rehearsal sheet. Deck build and PDF export follow the project's visual preview review. [Slide content](outputs/nov13/FLOWATC_SLIDE_CONTENT.md) · [Rehearsal sheet](outputs/nov13/FLOWATC_REHEARSAL.md)

## 2026-11-11 — Slot A deck built; data-coverage correction (observed evidence)

Claude built the deck and rehearsal sheet in `outputs/nov13/flowatc_deck/` with the approved question, primary outcome (mean-forecast ADE/FDE) and interpretation unchanged. Correction to the evidence statement above ("Four JFK hourly source files"): only three hours contributed windows. Training is one hour (April 9), and the April 2 file yielded zero windows after the original-report and altitude/speed filters. All three JFK arms selected their final checkpoint. Post-hoc track-bootstrap intervals are added as within-hour uncertainty only. The user owns rehearsal and Canvas submission. Nothing was committed or pushed. [Deck README](outputs/nov13/flowatc_deck/README.md)
