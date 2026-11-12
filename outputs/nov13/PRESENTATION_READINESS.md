# November 13 presentation readiness

## November 11 FlowATC checkpoint

The user confirmed the FlowATC scope approval. The working pipeline, the 22.18 m constant-velocity JFK baseline and the matched history comparison meet Slot A's evidence requirements. The saved Heathrow case replay passed on November 11. Slide copy and the 10-minute rehearsal plan are complete. Final visual deck and PDF export follow review of the generated design preview. Upload the checked PDF to Canvas by November 12 at 11:59 p.m. Eastern. [Slide content](FLOWATC_SLIDE_CONTENT.md) · [Rehearsal sheet](FLOWATC_REHEARSAL.md)

## November 10 fallback check

The local 13-page PDF matches the pre-audit review draft. The numerical claims reproduce and the memory study meets Slot A's minimum evidence bar with a working pipeline, FIFO baseline and preliminary Qwen comparison. Claude is unavailable for final edits. Apply the wording below before exporting a final PDF. If the instructor confirms the forecasting revision, use its separate handoff. [Review draft](Nov13_Context_Compaction_Slides.pdf) · [Audit](audit_revision/AUDIT.md) · [Approved memory proposal](../forecast_pilot/proposal_archive/approved_memory_proposal.pdf)

| Slide | Suggested final wording |
|---|---|
| 4 and 9, persistence | “Each turn serializes the bounded memory to JSON and reloads it before the next turn in the same process.” |
| 5, control | “Both policies receive the same four most recent past images. Delayed probes require sources at least two chunks old, so delayed evidence can only enter through retained caption text.” Explain that FIFO keeps the newest suffix while the structured rule prioritizes records such as a corrected aircraft alias and a scene caption linked to the query. |
| 6, probes | “Twelve development questions across Zurich and Schiphol. The correct option was listed first on all nine forced-choice probes. The learned selector and the planned independent AirTrackSim evaluation are future work.” |
| 7, main result | “Structured retention kept more old caption sources. Qwen accuracy stayed flat.” Show eligible delayed sources **0/6 FIFO, 4/6 structured**, Qwen fully supported **2/12 each**, and Qwen delayed fully supported **0/6 each**. The FIFO delay result includes a structural zero because it had no eligible old source. Move Gemini to backup as a descriptive frozen-solver diagnostic using the same caption and image inputs. |
| 8, case | “The structured Gemini answer cited a retained caption of the Zurich clouds. The old Zurich image was absent from the delayed input.” |
| 10, closing | “At this budget, the heuristic preserved old caption sources that FIFO evicted. Qwen supported accuracy stayed flat. A next evaluation should balance answer-option order and test independent recording groups.” |

Rehearse one kept or evicted record, the citation-menu check, and the difference between an available source and a supported answer. Use the memory-study replay walkthrough for Q&A. Upload the checked PDF to Canvas by November 12 at 11:59 p.m. Eastern. The default format is a 10-minute presentation and six minutes of Q&A. [Replay walkthrough](audit_revision/VSCODE_WALKTHROUGH.md) · [Course rubric](../../docs/project_guidelines_reference.txt#L556)

The November 7 readiness notes below preserve the earlier review context.

Checked against the local `CIS6930_Project_Guidelines.pdf`, physical pages 9–11, on November 7, 2026. User has confirmed proposal approval and the November 13 Slot A booking.

**The preliminary experiment evidence and a 13-slide review draft are available. Claude's requested full code/data audit, final revisions, personal rehearsal and submission remain pending.** Slot A requires a working pipeline, a main result and one baseline; preliminary numbers are acceptable when labeled, and ablations may remain planned. This does not establish completion of the approved learned-compaction research objective.

| Requirement | Current evidence | Remaining work |
|---|---|---|
| Question and primary paper | Approved bounded visual/dialogue memory question; StreamChat anchor | Explain the memory need with a simple causal example. |
| Working implementation | GAIVI job 581676 completed; causal memory packing and shared answer/source contract | Walk through the code personally; distinguish project adaptation from StreamChat reproduction. |
| Main preliminary result and baseline | Qwen FIFO 2/12 versus structured 2/12 fully supported; both 0/6 delayed | Present the negative result clearly, with the metric defined. |
| Additional diagnostic | Qwen oracle 3/12, 1/6 delayed; Gemini FIFO 6/12 versus structured 8/12, delayed 0/6 versus 2/6 | Explain the oracle and solver-transfer controls and their limits. |
| Controlled comparison | Same cached captions, image IDs, questions and text budget across retention policies | Say that text retention changes; decoding differs between Qwen and Gemini. |
| Failure analysis | Missing/incorrect captions, unavailable or unselected citations, unresolved order/name-plus-evidence answers | Show one actual failure and distinguish retained evidence from supported answers. |
| Lecture relevance | Eight unique locally available course decks reviewed, 619 pages | Explain relevant retrieval, token/context and MLP/loss concepts; do not claim unrelated generative mechanisms are implemented. |
| Reproducibility | Frozen settings, code, inputs, outputs and offline audits archived; code walkthrough/debugger fixture available | Be able to locate which run produced each displayed number. |
| Slides | Ten main slides + three backups; rendered and visually reviewed; PDF and text companion saved | Complete Claude audit/review, revise as needed, and submit PDF by November 12, 11:59 PM. |
| Unscripted understanding | Walkthrough guide available; personal understanding has not been assessed | Rehearse the 10-minute talk and six-minute Q&A without notes. |
| Heathrow extension | Original cockpit video visually inspected; six timestamped classroom questions/reference answers and linked handout prepared | Review labels personally. Dataset rights/acquisition, continuous chunking and a versioned contract remain prerequisites for model results. |

The guideline allocates 30 points to live Q&A/fundamentals, 15 to technical exposition, 12 to results/evidence and 8 to delivery/discussion. Early-slot leniency does not relax understanding of code and fundamentals. A live demo is optional.

## Evidence to put on the results slide

| Frozen solver | FIFO fully supported | Structured fully supported | Delayed FIFO / structured |
|---|---:|---:|---:|
| Qwen2.5-VL-3B | 2/12 | 2/12 | 0/6 / 0/6 |
| Gemini 3.8 Flash | 6/12 | 8/12 | 0/6 / 2/6 |

Two reused development videos; assistant-reviewed labels; no independent human annotation. These are descriptive results, not significance or cross-airport generalization claims. Gemini's two delayed successes concern earlier Zurich clouds and a Schiphol water channel, not aircraft queue order. The learned MLP, independent source splits, learned-method ablations and final held-out evaluation remain unfinished.

The most defensible current finding is that preserving records alone did not improve Qwen's supported answers; a different frozen solver could use some of that retained evidence. The proposed learned-compaction hypothesis remains untested. Source availability, deterministic alias parsing and correct grounded answers are separate measurements.

## One remaining preparation session

Keep preparation in one three-hour evening session before the slide deadline. The preferred Saturday before November 13 is November 7; November 14 would be too late. This document does not create or change any reminder.

- 60 minutes: review the draft against Claude's independent code/data audit and sharpen the task, StreamChat connection, matched comparison and negative result.
- 60 minutes: use `CODE_WALKTHROUGH.md` and the existing synthetic debugger fixture to trace one turn, eviction, source selection and scoring. The fixture's character budget is not the experiment's tokenizer budget.
- 40 minutes: deliver the 10-minute explanation and practice unscripted questions about data leakage, citations, token limits, the planned loss and why the result is preliminary.
- 20 minutes: verify every number/source attribution, export the slides, inspect the PDF and submit before November 12 at 11:59 PM.

Do not make readiness depend on clearing a new dataset or buying more inference. The real-Heathrow experiment is useful but remains gated; the next priority for Slot A is slides and demonstrated code understanding. Existing API accounting is approximately $0.578 conservatively committed out of the $5 cap, with no new spend in this review. No pending model process was found in the current checkpoint; this review did not independently poll GAIVI's scheduler.

References: `RESULTS.md`, `oracle_diagnostic/RESULTS.md`, `gemini_comparison/RESULTS.md`, `LECTURE_RELEVANCE.md`, and `heathrow_queue/README.md` in this directory.
