# Focused VS Code walkthrough: one delayed question, real data, no model call

Goal: be able to open the code live and explain, with real archived values, why structured retention could cite `zurich_f01` at Zurich turn 4 and FIFO could not. Allow about 45 minutes.

## Setup (once)

1. Open `/Users/mayfairmi6/Documents/ChatGPT/generativeai_project` in VS Code. Install the Microsoft **Python** and **Python Debugger** extensions if prompted.
2. Select the interpreter `.venv/bin/python` (it has `tokenizers`).
3. Two launch configurations were added to `.vscode/launch.json`:
   - **Replay archived turn: Gemini · Zurich · structured · turn 4**
   - **Replay archived turn: Qwen · Zurich · FIFO · turn 4**

   Both run `outputs/nov13/audit_revision/replay_recorded_turn.py`. The script rebuilds memory turn by turn with the real Qwen tokenizer and the frozen cached captions. At the target turn it feeds the **archived** model outputs back through `answer_question`. It asserts that every state and answer equals the archive, makes no model or API call, and writes nothing.

Command-line fallback:

```bash
.venv/bin/python outputs/nov13/audit_revision/replay_recorded_turn.py --run gemini --episode zurich --policy structured --turn 4
```

The existing synthetic configuration (`scripts/demo_retention.py`, character budget) still works, but its numbers are characters and its answers are always `unknown`. Use the replay for anything you will say about the experiment.

## Breakpoints and what you should see

Run the **Gemini · structured** configuration first. Each breakpoint is hit once per turn, so use the condition `turn['turn'] == 3` or `== 4` where noted, or press Continue (F5) until the turn you want.

| # | Breakpoint (file:line) | Condition | Inspect | Expected observation |
|---|---|---|---|---|
| 1 | `scripts/validate_cabin_probes.py:15` (`return copy.deepcopy(...)` in `causal_turn`) | `number == 4` | `turn.keys()`, `turn['frames']` | Only `turn, chunk, frames, question` from turn 4; frames `zurich_f13`–`f16`. No labels and no later turns. |
| 2 | `scripts/fair_memory.py:68` (`facts = user_records(turn, records)`) | `turn['turn'] == 3` | step over, then `facts` | `[{'kind': 'rename', 'turn': 3, 'chunk': 1, 'old': 'Lark', 'new': 'Robin'}]`. The rename is parsed from the user's text, never from model output. |
| 3 | `scripts/fair_memory.py:76` (image pool `[-4:]`) | `turn['turn'] == 3` | after stepping: `[f['id'] for f in candidate.data['images']]` | `zurich_f09`–`f12`: the newest four frames. This is why retained images are always the previous chunk (finding F2). |
| 4 | `scripts/fair_memory.py:47` (`for i in order:` in `bound`) | `query.startswith('Correction')` (use the **second** hit: the first is the no-op bound before answering) | `[(records[i]['kind'], records[i]['turn'], records[i].get('frame'), self.priority(records[i], query, records)) for i in order]` | Rename 180, names 170, `zurich_f01` 105 (alias link to Lark plus word overlap), `zurich_f10` 95 (frame named in the query), dialogue 30, report 10. `zurich_f02` was already evicted at turn 2. |
| 5 | `scripts/fair_memory.py:51` (fit test) | same | `count(candidate.wire())`, `count(candidate.prompt())` | Both ≤ 512 until the dialogue and report records stop fitting. Structured **skips** a record that does not fit and keeps going. Under FIFO, line 54 (`break`) stops at the first misfit, which is why FIFO keeps only about one turn. |
| 6 | `scripts/scene_memory.py:147` (word-overlap bonus in `priority`) | `record.get('frame') == 'zurich_f01'` | `words(query) & words(record['text'])` | The lexical overlap that lifted f01. It is a fixed heuristic, not learned. |
| 7 | `scripts/answer_contract.py:51` (delayed filter) | `turn['turn'] == 4` | step over, then `menu` | `{1: zurich_f01, 2: zurich_f08}`, both `via='observation'`, so both are captions only. The retained images (`f09`–`f12`) are excluded because they are one chunk old. |
| 8 | `scripts/answer_contract.py:78` (`images = ...`) | `turn['turn'] == 4` | `[f.get('frame_id', f.get('id')) for f in images]` | `zurich_f09`–`f16`. **The f01 image is not in the prompt**; only its caption is. |
| 9 | `scripts/answer_contract.py:100` (`parse_choices`) | `turn['turn'] == 4` | `g['text']`, then step into `parse_choices` | Archived Gemini text `S1` maps to `['zurich_f01']` with status `available_unverified`. Try `parse_choices('S7', menu, 1)` in the Debug Console: it returns `invalid_or_unavailable_source` because S7 is current, not eligible. |
| 10 | `outputs/nov13/audit_revision/replay_recorded_turn.py:74` (JSON reload) | — | `memory.wire()` vs `memory.prompt()` | Serialized JSON is longer than rendered text. The 512 cap binds on the JSON (F10). |

Now run **Qwen · FIFO · turn 4**:

- At breakpoint 7, `menu` is `{}`: FIFO kept nothing two chunks old. The runner skips source selection (`no_eligible_evidence`).
- In the printed output, `turns_in_memory` is `[2, 3]`, and the turn-2 records are dialogue and marker records, not captions.
- The archived Qwen answer still says "broken white clouds". That content came from the question's first-listed option, not from memory (F3).

## Three counterfactuals to explain aloud (predict, then check)

1. **Make FIFO skip instead of stop.** Change line 54's behaviour in a scratch copy, not the frozen file. Prediction: FIFO would keep a non-contiguous mix and could retain a chunk-1 caption. Answer: this would change the baseline definition, so it needs a new settings version.
2. **Keep the four oldest images instead of the newest.** Prediction: delayed questions would receive real old images, and both solvers' delayed citations become possible from pixels. This is the main redesign suggested by F2.
3. **Raise the cap to about 1,500 tokens.** Prediction: FIFO holds about three turns, so its delayed menus are no longer empty, and the structured advantage shrinks or reverses. It is untested; it would be a budget sweep in the next protocol version.

## Where the scores come from (offline, after inference)

- `scripts/review_fair_comparison.py:12` `reference_match`: a citation is valid only if each cited frame is in the approved group, in order for order questions.
- `scripts/review_fair_comparison.py:76–77`: approved-source *availability* is computed from the eligible menu. That is the "FIFO 0/6, structured 4/6" figure.
- Content correctness is a separate assistant review: `run_581676/offline_review.json` and `gemini_comparison/run_20261107_recovery/semantic_review.json`.
- `outputs/nov13/audit_revision/audit_checks.py` recomputes all of it in one pass.
