# Code and data audit: November 13 evidence

Audit date: November 7–8, 2026. Auditor: Claude (Opus 5.5) working locally in Claude Code. This is a model review, not independent human annotation or an external replication.

Scope: local checkout at commit `0ae692d` (the requested starting commit, working tree clean apart from this new folder), the approved proposal source, the 13-slide draft, all November 13 run artifacts, the probe packet, the 48 local evidence frames, dataset provenance records and the test suite. Nothing archived was modified. No paid API call, GPU job, model download or dataset upload was made.

Reproduce every quantitative check below with:

```bash
.venv/bin/python outputs/nov13/audit_revision/audit_checks.py
```

That script reads frozen inputs, raw results and offline labels and writes `audit_checks_output.json` beside itself. It makes no other writes.

## Bottom line

1. **The pipeline is what it claims to be, and the archived numbers are reproducible.** All script, input, cache, tokenizer and image hashes match the frozen settings. A CPU replay with the real Qwen tokenizer regenerates all 24 before/after memory states of both the Qwen and Gemini runs exactly. Replaying the 48 recorded model outputs through the unchanged answer contract reproduces every archived field, citation and status. The reported counts (Qwen 2/12 and 2/12; Gemini 6/12 and 8/12; delayed 0/6, 0/6, 0/6, 2/6) recompute exactly from the raw results.
2. **The probes and budget limit what those numbers can show.** At 512 tokens the memory holds about one turn of records, so the FIFO arm cannot have eligible evidence for any delayed question. Retained images are always from the previous chunk, so they never serve a delayed question. The correct option is listed first in 9/9 forced-choice probes. A question-text heuristic computed from the archived menus would be expected to score about 5/12 (FIFO) and 6.5/12 (structured), including about 1.5/6 delayed.
3. **Qwen's failure is mostly source selection, not retention.** Its source selector said `unknown` on 14 of 18 calls. In the oracle diagnostic it said `unknown` in all four cases where exactly one eligible source was offered.
4. **The defensible claim is narrow.** Untrained structured retention preserves names and some old caption sources that FIFO cannot keep at this budget (4/6 versus 0/6 delayed availability; 2/2 versus 0/2 alias pairs, both from a deterministic parser). Whether any solver *uses* retained visual evidence better than a guessing heuristic is not established. The learned-compaction hypothesis is untested.

## Data path verified

| Stage | Artifact | Check | Result |
|---|---|---|---|
| Source footage | Commons Zurich and Schiphol WebM | `source_sha1` in `outputs/audit/cabin_probes_v1/frame_manifest.json` equals the Commons API SHA-1 in `outputs/audit/commons_metadata_20261016.json` (`3b4bdb5b…`, `509dad93…`) | Match. **The videos themselves are not local**, so frame extraction from the source cannot be re-run here. |
| Sampled frames | `data/private/cabin_probes_v1/*/*.png` (48) | SHA-256 against the manifest; PNG size ≤ 448 px; timestamps at or just after (j+0.5)·T/24; four frames per chunk | All 48 match (`audit_checks` A; `scripts/validate_cabin_probes.py` returns `valid: true`). |
| Cached observations | `outputs/nov13/observation_cache.json` (45 captions from run 539998) | Hash equals `frozen_settings.json`; each row's turn/frame matches its slot; `not_reference_labels: true` | Match. Zurich f13 and Schiphol f07/f11 are missing (historical length guard), identically for every arm. |
| Inference packets | `inference_inputs.json` via `causal_turn` (`scripts/validate_cabin_probes.py:11`) | Only the current question and four frames are returned; no label keys; no future frame IDs in questions | Pass. Questions do name current frame IDs and list answer options (see F3). |
| Bounded memory | `FairMemory.ingest/bound` (`scripts/fair_memory.py:41–78`) | Replay of all 24 states with the frozen tokenizer; serialized and rendered counts ≤ 512; reset at turn 1; no evicted record reappears | Exact match to both runs (`audit_checks` B). |
| Answers and citations | `answer_question` (`scripts/answer_contract.py:67`) | 48 recorded generations replayed; the S-number menu in the prompt matches the parser's map; image list equals `matched_image_ids` | Zero mismatches (`audit_checks` C). |
| Offline scoring | `reference_match` (`scripts/review_fair_comparison.py:12`), `offline_review.json`, `semantic_review.json` | Recomputed citation-valid counts; content judgments checked against my own reading of the frames | Counts reproduce. Every citation-valid row also has correct content, so "fully supported" equals "citation-valid" in all four arms. |

Label isolation: none of the inference modules (`fair_comparison.py`, `answer_contract.py`, `fair_memory.py`, `scene_memory.py`, `gemini_comparison.py`) reads the offline label file. Their only "reference_labels" string is the cache's `not_reference_labels` guard (`fair_comparison.py:38`, `gemini_comparison.py:294`). The oracle diagnostic reads labels on purpose to choose sources and is labeled as an oracle.

## Findings

Severity: **High** changes how a reported result should be interpreted; **Medium** weakens a claim or its provenance; **Low** is a disclosure or documentation fix. *Confirmed* means reproduced from local artifacts; *Risk* means plausible but not demonstrable here.

### F1 — High, confirmed: the FIFO arm cannot succeed on any delayed question at this budget

- **Evidence.** One turn of candidate records (four captions, the question, user facts and the report marker) costs 376–468 serialized Qwen tokens. Before turns 4–6, FIFO memory contains records from only the previous one or two turns, and records from the turn before last are dialogue or marker records, not scene observations. Delayed eligibility admits only sources at least two chunks old (`scripts/answer_contract.py:48–51`). Result: FIFO's delayed source menu is empty in 6/6 cases; the structured menu contains an approved source in 4/6.
- **Consequence.** "Structured 2/6 versus FIFO 0/6 delayed" compares against an arm that had no opportunity. The FIFO result was fixed before any model call. The delayed comparison tests whether anything two or more turns old survives, not whether the policy chooses well. The draft slides presented FIFO as a meaningful delayed baseline without saying this.
- **Check.** `audit_checks` E (`fifo_delayed_menus`, `one_turn_candidate_tokens`, `turns_present_before`).
- **Not a code defect.** It is a consequence of a 512-token cap that counts JSON keys and image metadata. A future, separately versioned protocol should report a budget sweep or a cap that lets FIFO hold at least three turns.

### F2 — High, confirmed: retained images never reach a delayed question

- **Evidence.** Both policies keep the four most recent past frames (`scripts/fair_memory.py:76`). With four frames per chunk, those are always the previous chunk's frames (`audit_checks` E: retained image chunks are `{t−1}` before every turn t). Delayed eligibility requires chunk ≤ t−2, so retained images are never citable for delayed questions and the old evidence image is never in the prompt.
- **Consequence.** For delayed questions, "memory" is only cached Qwen caption text. Gemini's Zurich delayed success cites `zurich_f01` from a retained caption ("a cloud formation below … the engine of the plane is in the foreground"); the f01 image was not among the eight input images (`audit_checks` I). The draft's "four retained images + four current images" was accurate but implied an evidence memory that does not operate for delayed recall.
- **Why it happened.** Matching images across policies was the right way to isolate text retention, but the "most recent" rule makes the image channel inert for the delayed probes. The earlier run 539998 bundled relevance-ranked image retention with the structured policy. That run did not isolate text, but it did let old images survive.

### F3 — High, confirmed: probe wording leaks answer content

- **Evidence.** In all 9 forced-choice questions the correct option is listed first (`audit_checks` F). Zurich turn 1's yes/no clause has reference answer "yes". Qwen under FIFO answered the Zurich and Schiphol delayed recall questions with the correct wording while memory held nothing from chunk 1 (`audit_checks` I; Qwen offline review rows Zurich/Schiphol FIFO turn 4).
- **Expected score of a no-vision heuristic.** Take the first listed option, cite the frame named in an immediate question, and pick uniformly among eligible old sources for delayed questions. Computed on the archived menus (not run), it is expected to score ≈5.0/12 for FIFO and ≈6.5/12 for structured, including ≈1.47/6 delayed (`audit_checks` G). Gemini scored 6/12 and 8/12, including 2/6 delayed.
- **Consequence.** Answer-content accuracy is close to uninformative on these probes. The citation requirement is the only discriminating part, and for immediate questions it reduces to copying the frame ID named in the question. Gemini's advantage over the heuristic is about one question per arm, from one sample each.

### F4 — High, confirmed: Qwen results mostly measure a source-selection failure

- **Evidence.** In job 581676 the Qwen source selector returned `unknown` on 14 of 18 calls, including immediate questions whose frame was named in the question. In oracle job 581869 it returned `unknown` on 9 of 12. That includes all four cases with exactly one eligible source (Zurich 4 and 6, Schiphol 4 and 6), where the correct reply was `S1`. Qwen's own visual wording was often correct; the dedicated citation step failed.
- **Consequence.** Qwen's 2/12 under both policies says little about retention. "Preserving records alone did not improve Qwen" is true but mainly reflects this readout. The two successes (Schiphol turns 1–2) are immediate questions and identical under both policies.

### F5 — Medium, confirmed: the cross-solver comparison is not decoding-controlled

- **Evidence.** Qwen: greedy, seed 17, 128 tokens per visual field and 32 for source selection, about 1.1k–2.3k input tokens per call. Gemini 3.8 Flash: provider-default sampling, one sample, no seed, `thinkingLevel` LOW, a 2,048-token combined output ceiling, about 4.9k–10k input tokens for the same images. `thoughtsTokenCount` was absent in 40/40 responses, so thinking use is unknown. Both solvers read the same Qwen captions; Gemini never perceived the old frames itself.
- **Consequence.** Gemini versus Qwen is a solver-transfer observation, not a model ranking. Gemini run-to-run variance is unmeasured, so a one-question difference cannot be distinguished from sampling noise. The draft disclosed most of this; the slides now state it with the numbers.

### F6 — Medium, confirmed: the Gemini recovery changed code, but only accounting code

- **Evidence.** The failed attempt `run_20261107` ran `gemini_comparison.py` `2814fb40…` and `api_budget.py` `b0fc2c0b…` (commit `0b2cfba`). The recovery ran `11f9b58d…` and `4d35d7f9…` (commit `6ce934d`). `git diff 0b2cfba 6ce934d -- scripts/gemini_comparison.py scripts/api_budget.py` touches only usage validation, response persistence, attempt identity and a generation checkpoint. The prompt, answer contract and memory path are unchanged, and all 24 Gemini memory states equal the Qwen run's.
- **Gap.** The recovery's "reconciled offline without redispatch" step uses `Budget.settle(..., reconcile_received=True)`, which no archived script calls. That manual reconciliation command is not preserved. It affects cost accounting, not answers.
- **Not inspected.** `data/private/gemini_budget/ledger.json` and `account_verification.json` contain account and billing records and were deliberately not read. The $0.578 conservative figure is taken from `budget_summary.json`.

### F7 — Medium, confirmed: the scored data do not match the proposal's core question

- The approved question concerns delayed aircraft-movement and follow-up accuracy, with AirTrackSim'25 as the required core (60 episodes, 36/12/12 split). The scores come from the proposal's secondary probe set: two Commons cabin-window landing videos, 12 questions about clouds, terrain, a water channel, storage tanks and engine lighting. Only one question concerns an aircraft component, and none concern aircraft movement. AirTrackSim is unused for scoring because simulation-run independence is unresolved. Heathrow is an unscored illustration.
- The deck now names the scored data precisely and does not describe the probes as aircraft-movement or airport-operations evidence.

### F8 — Medium, confirmed: "save/reload across restarts" is tested only in-process

- The runner round-trips state through JSON each turn (`scripts/fair_comparison.py:123–124, 131`). No `FairMemory` test or run restarts a process from a saved file. The Gemini resume recomputed every state from the frozen inputs rather than loading a saved one. `test_structured_memory.py::test_restart_in_fresh_process` covers the older `StructuredMemory` class only. Describe this as "serialized and reloaded each turn".

### F9 — Medium, risk: label-freeze timing is self-attested

- Hash chain: `reference_labels_offline.json` (`dea887e9…`) → `annotation_freeze.json` (`0c4516fa…`, dated 2026-10-16) → recorded in run 539998 provenance (`frozen_at_utc` 2026-10-17T03:07Z). The chain is consistent, but Git history begins October 27, after the first model runs on these clips. No external timestamp proves the labels predate model outputs.
- I inspected all twelve questions against the frames. The labels are visually correct at model resolution. Zurich f01 and f02 both show broken white clouds beyond the nacelle, f06 shows hazy fields and settlements, and f10 shows a warm-lit top and shadowed lower casing. Schiphol f01 shows the straight channel with industrial basins, f06 white storage tanks and f12 green fields in the lower half. Accepting f01 for the Zurich delayed question (the turn-1 question named f02) is visually justified.
- Both clips were used for adapter debugging before November 7 and the cached captions come from one of those runs. There is no held-out set.

### F10 — Low, confirmed: scoring and format details to disclose

- **Format sensitivity.** Gemini (structured, Schiphol turn 6) returned "…Source-frame ID: schiphol_f01 (S1)." The strict parser rejected it as `invalid_format`. It names a correct source, so a lenient parser would give 9/12. Counting it as unsupported follows the frozen protocol.
- **Inconsistent content rules between the two reviews.** The Qwen review leaves `content_correct` null and writes notes, calling some order answers "wording correct". The Gemini review marks order answers content-incorrect when IDs in the prose are wrong. Fully-supported counts are unaffected.
- **Alias pairs.** 2/2 versus 0/2 come from `user_names` (`scripts/fair_memory.py:81`), a deterministic parser over retained rename records. They measure retention of the rename record, not model reasoning.
- **The 512 cap binds on JSON, not on what the model reads.** Serialized state is always larger than rendered memory (for example 464 versus 357 tokens after turn 1). The model sees at most about 470 tokens of memory text.

### F11 — Low, confirmed: stale or overstated documentation

- `oracle_diagnostic/RESULTS.md` still says the Gemini comparison is blocked; it has since run.
- `slides_manifest.json` and `PRESENTATION_READINESS.md` describe the superseded draft.
- The draft notes say "58 local tests reported". That is reproduced here (58 pass), on Python 3.12.13 locally versus 3.11.17 on GAIVI.

## Leakage, resets and contamination checklist

| Risk | Status | Evidence |
|---|---|---|
| Future frames or questions reach the model | Not found | `causal_turn` returns one turn; runner asserts `r['turn'] < number` and image chunks < number (`fair_comparison.py:115–116`); validator rejects future frame IDs in questions |
| Offline labels reach inference | Not found (except the declared oracle) | No label reads in inference modules; validator scans for banned keys |
| Answer content in the question | **Found** (F3) | Options listed with the correct one first; immediate questions name the evidence frame |
| Episode reset | Pass | Before-state at turn 1 equals the empty state for every arm (`review_fair_comparison.py:36`) |
| Retrieval after eviction | Not found | Each before-state ⊆ previous after-state; after-state ⊆ causal candidate pool (`review_fair_comparison.py:47–56`; replay) |
| Prior answers feeding memory | Excluded by design | Every report record is the constant `REPORT` marker (`fair_memory.py:12, 73`). Free-running error propagation is untested. |
| Development/test contamination | Present by construction | Both clips are development data; captions come from an earlier run on the same clips; there is no held-out split |
| Cross-policy input mismatch | Not found | Matched image IDs asserted at run time; replay shows identical candidate encoding |

## Test coverage

`.venv/bin/python -m unittest discover -s scripts -p 'test_*.py'`: **58 tests pass** locally in 0.13 s. The validator and the CPU preflight replay also pass. The Gemini ledger was not touched (its modification time predates the run).

What the tests do well: provenance guards (fake or future observations rejected atomically), menu and parser guards, no recovery after eviction, budget gates for the API, and label/packet causality.

What is untested or only mirrors the implementation:

- Every memory test counts characters with `len`. No unit test exercises the real tokenizer, the 512-token capacity in practice, or the FIFO "about one turn" consequence (F1).
- No test checks that the S-number shown in the prompt maps to the frame the parser returns. The audit replay checks it on all 48 archived calls; a unit test should too.
- No test makes the image channel's age visible (F2) or checks option-order balance in the probe packet (F3).
- `FairMemory` has no fresh-process reload test (F8).
- Some tests restate the implementation rather than an external requirement. For example, `test_compound_fields_and_unknown_are_explicit` asserts exactly three generator calls.
- The run-level reviewer (`review_fair_comparison.py`) is the strongest integrity check. It runs after inference, not as a unit test.

Suggested additions (not made, to keep the frozen baseline unchanged): a tokenizer-based capacity test, a menu-numbering property test, a probe-packet lint for option order, and a `FairMemory` restart test. Add them under a new settings version.

## Literature checks (mechanism claims used in the deck)

- **StreamChat** (arXiv 2501.13468, HTML version). It is training-free (abstract; §1). §3.1.1: optical-flow frame filtering; short-term memory sampled with an Ebbinghaus-style forgetting weight; long-term memory as a tree of k-means-clustered visual features with generated captions as indices. §3.1.2–3.1.3: each question–answer pair is embedded with MiniLM-L6 and retrieved with FAISS. §3.2 and App. F: three parallel threads on two GPUs. Backbone: LongVA with a CLIP-L encoder (§4.1). StreamBench has six question types (§2.2). §6 and App. E list limitations: basic matching retrieval, tree VRAM growth, and errors propagating from earlier dialogue turns. The official repository is MIT-licensed and needs at least 2×80 GB GPUs. **No StreamChat code is used in this project** (no import or reference in `scripts/`).
- **AVIS** (arXiv 2606.11576, abstract only). It adapts per-query compute: training-free key-diversity visual-token pruning, plus adaptive self-consistency whose rollout count comes from a learned difficulty predictor. It is relevant only to the proposal's K=1 versus 3 attempt sweep, which has not been run. Full-paper sections were not read.
- **Qwen2.5-VL** (arXiv 2502.13923, abstract). Native dynamic-resolution ViT with window attention and absolute time encoding. Here the 3B model is frozen, sees images capped at 448 px, and supplies both captions and one solver's answers.
- **AirTrackSim'25** (Zenodo 17287924). Synthetic Heathrow, rendered from a TurboSquid LHR model, multi-view, images and annotations only. Noncommercial use with citation; no redistribution of data or modified data. Associated paper: Mansour et al., MATCOS 2025.
- **TartanAviation** (arXiv 2403.03372, abstract). Images, ATC speech and ADS-B from towered and non-towered airfields. Not acquired; no score uses it.

## Access and coverage limits

- **GitHub.** Not accessed; the private repository was audited through the local clone at the same commit.
- **GAIVI.** Not accessed. Job states, durations and the 33 cluster test results are taken from archived provenance files.
- **Model weights.** Only the Qwen tokenizer is local, so no Qwen output was regenerated. The Gemini API was not called. Answer reproducibility here means re-parsing recorded outputs, not regenerating them.
- **Source videos.** The Commons WebM files and the Heathrow YouTube video were not available or not viewed. **The Heathrow example's visual claims (tail colours, timestamps) rest on the earlier assistant inspection recorded in `heathrow_queue/classroom_demo.json`; I did not verify them.** View 10:02, 16:44 and 23:25 yourself before presenting.
- **Private billing and account files** were deliberately not opened.
- **Course lecture PDFs** were not re-read; `LECTURE_RELEVANCE.md` page references are unverified here.
- **Rubric.** `CIS6930_Project_Guidelines.pdf` physical pages 9–11 were read.
