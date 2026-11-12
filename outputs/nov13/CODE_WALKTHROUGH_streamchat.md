# Understanding bounded memory for delayed video questions

The November 13 review draft now contains ten main slides and three backup slides in `outputs/nov13/Nov13_Context_Compaction_Slides.pdf`. A text companion, including preparation notes, is `outputs/nov13/Nov13_Slides_Review_Text.txt`. The deck awaits the requested independent Claude code/data audit and editorial review. Treat this guide as preparation, not a script to read during the presentation.

The project asks whether a small persistent memory can preserve the visual evidence and dialogue corrections needed for questions asked several video chunks later. StreamChat is the primary approved paper connection. The research motivation is learned persistent event and dialogue compaction; the present controlled comparison is an **untrained structured selector versus FIFO**. A learned scorer has not been trained.

The controlled path uses cached, uncertain VLM captions, the same record encoder, the same four retained images plus four current images, and one answer contract for both policies. The real experiment caps persistent text at 512 tokenizer tokens and checks both serialized state and rendered memory. The complete question prompt includes additional current inputs and instructions; 512 is not a cap on that entire prompt. Both Schiphol and Zurich are development clips. Independent simulation groups and a defensible held-out evaluation remain unresolved.

## Start with a local debugger fixture

`scripts/demo_retention.py` runs with Python's standard library and the project's pure Python memory modules. It opens no images, loads no model, reads no reference labels, and contacts no service. All frame names and captions are invented. Its generation callback always returns `unknown`; deterministic user-name fields exercise dialogue bookkeeping. Its cap uses `len(text)`, so every budget number is **CHARACTERS**, not Qwen tokens. It supplies no accuracy estimate or evidence about model quality.

Run `python3 scripts/demo_retention.py` from the project directory. The default cap is 1800 characters. The output shows eight policy/turn rows. At turn 4 both policies receive the same image IDs; the retained text can differ. The printed `retained` list is the state **after** answering and ingesting that turn. Inspect `before` in the debugger to understand what an answer actually had available.

The workspace includes an F5 launch configuration named “Synthetic retention walkthrough (characters only)” and tasks for the fixture and comparison contract checks. Debugging requires the official Microsoft Python and Python Debugger extensions, recommended in `.vscode/extensions.json`: [Python](https://marketplace.visualstudio.com/items?itemName=ms-python.python) (`ms-python.python`) and [Python Debugger](https://marketplace.visualstudio.com/items?itemName=ms-python.debugpy) (`ms-python.debugpy`). They have not been installed by this workflow. Select a local Python 3 interpreter after installing them, place breakpoints, then press F5. Running the fixture directly does not need those extensions. This configuration does not start the remote model experiment.

## Follow the information, in this order

| Read or step into | Inspect | Explain before continuing |
| --- | --- | --- |
| `scripts/validate_cabin_probes.py`: `causal_turn` | `number`, `episode_id`, returned `turn`, its four `frames` | The inference packet contains the current question and images. It excludes future turns and answer labels. Loading the full source file in the runner does not authorize passing it to the model. |
| `scripts/scene_memory.py`: `bind_caption` | caller-owned `frame`, `current`, `finish_reason`, returned `uncertain` | The caller attaches source identity. A completed caption still represents an uncertain model claim; provenance validation does not establish visual truth. |
| `scripts/fair_memory.py`: `FairMemory.ingest` | `facts`, `records`, `pool`, `candidate.data['images']` | Both policies construct the same kinds of candidate records in the same order. Answers are excluded from controlled replay, with an explicit unverified placeholder. Only prior bounded state and current observations can become the next memory. |
| `scripts/fair_memory.py`: `FairMemory.bound` | `order`, `selected`, `trial`, both counts, `query` | FIFO keeps a recent suffix and stops when the next record cannot fit. Structured selection orders candidates by a fixed priority heuristic and can skip an oversized candidate. Both check serialized and rendered budgets. Once evicted, a record cannot be recovered by querying an archive. |
| `scripts/answer_contract.py`: `answer_question`, `evidence_menu`, `parse_choices` | `spec`, `menu`, `offset`, `fields`, `images`, `status` | Both policies use the same readout. A citation must select an available eligible source. Delayed tasks filter eligibility to evidence at least two chunks old. Availability and formatting do not prove that the cited frame supports the answer. |
| Offline review after inference | answer fields, source provenance, offline reference evidence, review decision | Labels belong in later evaluation. Structural completeness, citation availability, and semantic correctness are separate judgments. The controlled output explicitly marks semantic correctness as requiring offline review. |

Place the first demo breakpoint on `before = memory.state()` and use a condition such as `number == 4`. Step over that line to inspect `before`. Put another breakpoint on `after = memory.state()` and step over it to compare persistent state. Useful watches are `policy`, `number`, `memory.policy`, `len(memory.wire())`, `len(memory.prompt())`, `image_ids`, and `answer['source_status']` after `answer` exists. In `bound`, step through one accepted and one rejected candidate rather than following every iteration.

Read `scripts/fair_comparison.py` after the pure functions. It verifies frozen input, cache, script, tokenizer, and image identities, then checks matched image inputs and state budgets. Answer generation precedes ingest. The next turn receives the restored bounded state, rather than a reconstructed full history. The actual remote run and frozen files should stay unchanged during learning exercises.

Use `scripts/review_fair_comparison.py` for the controlled runner: it checks actual tokenizer counts, matched images, causal candidate pools, resets, source availability and reference citation matches after inference. It does not automate visual truth or semantic correctness. The separate `outputs/nov13/run_581676/offline_review.json` records the post-run content adjudication and its limitations. The historical `scripts/review_cabin_run.py` expects a different result layout; do not feed controlled outputs to it unchanged.

## Three counterfactual exercises

1. **Change only the fixture budget.** Run `python3 scripts/demo_retention.py --cap 2400`, then try `--cap 1200`. Predict which record kinds disappear first under each policy. Inspect both text counts and matched image IDs. A cap below image-metadata overhead can correctly raise an error. Changing a character cap explores control flow; it does not reproduce a token-budget experiment.
2. **Remove a naming declaration in a local fixture copy.** Replace the first “Call…” sentence with a plain visual question. Predict the rename conflict and inspect `facts`, `aliases`, and the later name fields. A current explicit rename can provide its new name without proving the earlier binding survived. Keep this exercise confined to the synthetic fixture or an unsaved scratch copy; never edit frozen inputs or production logic for the running comparison.
3. **Challenge citation validation in the debug console.** Pause inside `answer_question` after `menu` exists. Inspect `menu`, then evaluate `parse_choices('S999', menu, 1)` and `parse_choices('unknown', menu, 1)` from the `answer_contract` module context. Try a real eligible number, if one exists. Explain why an accepted source receives `available_unverified`, and why a real source with the wrong visual content can still pass this check. Do not turn these fixture calls into claimed model predictions.

## Prepare concepts for the November 13 discussion

The approved Slot A format is ten minutes plus six minutes of questions, with no notes. Use debugging as preparation, rather than planning a live debugging dependency or memorizing this document. Practice explaining five ideas in your own words: the delayed question that creates a memory need; what crosses each turn boundary; which variable changes between policies; why source availability differs from correctness; and what remains necessary before claiming a learned method or generalization.

For a ten-minute explanation, allow roughly two minutes for the task and StreamChat motivation, three for causal data flow and bounded state, two for the matched comparison, two for verified observations and limitations, and one for the next experiment. Include run outcomes only after inspecting the completed artifacts. Be ready to answer why four matched images help isolate text retention, how captions can lose visual detail, why corrections are user facts, and why two development clips do not establish performance on independent scenes.

A proposed learned scorer could replace hand-set priorities using training-only supervision and validation-based selection. Its architecture, loss, optimization, and data split need to be specified and tested. Neither fixed priority scores nor the base model's attention weights constitute a trained retention policy. The lecture connections and precise physical PDF pages are in `outputs/nov13/LECTURE_RELEVANCE.md`.

## One 75-minute code preparation session

Open this repository folder in VS Code. Use the local Python interpreter and the existing “Synthetic retention walkthrough (characters only)” F5 configuration. Do not start a remote/API experiment for this exercise.

| Minutes | Action | What you should be able to explain |
|---|---|---|
| 0–10 | Read the proposal question, `outputs/nov13/PROTOCOL.md`, and the results table. | The approved learned-memory question versus the current untrained baseline. |
| 10–25 | Put breakpoints at `scripts/demo_retention.py:54` and `:61`, conditional on `number == 4`. Step over each assignment before inspecting its value. | What the answer received (`before`) versus what survives for the next turn (`after`). |
| 25–40 | Step into `scripts/fair_memory.py:41` and inspect `order`, `selected`, `trial`, and `query`. Read the fixed scorer at `scripts/scene_memory.py:141`. | How selection and capacity enforcement differ; why this is not a learned scorer. |
| 40–50 | Read `scripts/answer_contract.py:41`, `:55`, and `:67`. Inspect the evidence menu and validated IDs. | A source may be available and well formatted but still fail to support the answer. |
| 50–65 | Trace `scripts/fair_comparison.py:113`, `:121`, `:122`, and `:123`; then open `scripts/review_fair_comparison.py:19`. | Causal input, answering before ingest, bounded reload, and offline labels. |
| 65–75 | Open the archived results and explain the Zurich turn-4 success and an alias-without-evidence failure aloud. | How an output becomes a reported metric, and which claims the sample cannot support. |

The local fixture was run successfully on November 7. At turn 4, both policies had the same eight input image IDs (four past and four current). After ingest, FIFO retained no turn-1 scene records; structured retention still retained synthetic_f01–f04 as text observations. Both produced Alpha/Cedar through deterministic dialogue bookkeeping, while source status stayed `unknown`. This fixture does **not** demonstrate a better model answer. Its synthetic character counts must never be substituted for the real experiment's Qwen-token counts.

Use these watches: `policy`, `number`, `before`, `after`, `image_ids`, `len(memory.wire())`, `len(memory.prompt())`, and `answer['source_status']`. `before`, `after`, and `answer` exist only after their respective assignments. If F5 asks for extensions, install the official Microsoft Python and Python Debugger extensions; plain `python3 scripts/demo_retention.py --cap 1800` remains a sufficient fallback.

## Questions to practise without reading an answer

1. **What is the actual contribution so far?** A causal bounded-record implementation, shared answering/citation contract, matched FIFO/heuristic comparison, and failure analysis. Learned compaction is proposed, not demonstrated.
2. **Why is this context compaction?** It reduces persistent observation/dialogue records under a hard capacity constraint. It is selection-based compaction; the controlled run does not implement recursive abstractive summarization or KV-cache compression.
3. **What exactly is 512 tokens?** Both the serialized persistent text state and rendered retained-memory/source menu are independently checked against that limit using the Qwen tokenizer. Current inputs, instructions and images are additional prompt content. Gemini also reports provider token accounting separately.
4. **Does a valid citation establish correctness?** No. The parser checks an eligible available source ID. Offline review must also check answer content and whether the required visual evidence supports it. Text that merely mentions a frame ID is not a validated citation.
5. **Where could leakage enter?** Future frames/questions, answer labels, regenerated memory from an archive, cached captions with incorrect source binding, or reuse of tuned development clips as a supposed test set. Show the relevant boundaries; tests alone do not establish visual truth.
6. **Why does Qwen stay at 2/12?** In this run, improved retention did not yield more supported answers. Missing/inaccurate perception and readout/citation failures remain plausible bottlenecks. The 3/12 evidence diagnostic is small and changes inputs; it does not isolate a unique cause.
7. **What does Gemini establish?** With the same retained states and images, structured retention yielded 8/12 versus 6/12 supported answers, including two delayed successes. This is descriptive solver-transfer evidence on two development videos, not a statistical or universal model ranking.
8. **Where is the learning?** Not in the current selector. The proposed MLP predicts keep/drop value from frozen features; class-balanced BCE trains it, and deterministic packing enforces the budget. Source-independent training/validation/test groups are prerequisites.
9. **How does this relate to StreamChat?** The paper motivates streaming memory and multi-round interaction. This is a smaller record-based adaptation, not a reproduction of its feature-memory method. AVIS supports only a future reasoning-attempt experiment.
10. **Why add Heathrow?** It connects delayed visual detail and name corrections to aircraft in a real taxi/departure scene. The current timestamped exercise is illustrative: it supplies no model score, queue-order ground truth or cross-airport generalization result.
11. **Why not fine-tune the backbone immediately?** Keeping it frozen isolates the memory-policy question and limits compute. A separate scorer can be learned later; changing the backbone and memory policy together would confound the comparison.
12. **What would refute the proposal?** On defensible held-out sources, learned compaction failing to outperform the strongest bounded baseline on delayed/follow-up accuracy would leave the hypothesis unsupported. Neither the present negative Qwen result nor the two Gemini successes settles that learned-method test.

## Ten-minute rehearsal map

Use slides 1–10 for the main talk: 30, 60, 65, 75, 65, 50, 85, 70, 55 and 45 seconds respectively (600 seconds total). Slides 11–13 are backup. The approved format also includes six minutes of unscripted questions. If you show code, trace one before-state → answer → after-state path; do not rely on a live model run. The classroom Heathrow handout links to original-player timestamps, so keep the verbal example understandable if playback is unavailable. Rehearsal and submission remain the presenter's work; a prepared deck is not evidence that either has occurred.
