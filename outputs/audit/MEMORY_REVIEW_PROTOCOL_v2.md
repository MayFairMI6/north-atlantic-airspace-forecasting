# Corrected diagnostic protocol — October 16, 2026

Purpose: separate raw-vision failures, source-evidence retention, and summary-output truncation before implementing the learned policy. This is development-only and cannot establish the main research hypothesis.

Visual calibration: four independent questions (two tasks at 448 and native 1088 input long edge), no prior memory, checked coordinates, or reference labels. Both tasks describe the terminal-side aircraft explicitly. Keep the original reference labels; disagreement triggers review, not relabeling to fit outputs.

Memory diagnostic: six causal chunks; each policy receives the same four checked track-box observations per chunk. This is an explicit oracle-perception diagnostic, not end-to-end vision. Record-level FIFO and generated summary have the same 512-token retained-text ceiling. Full history is a separately measured unbounded diagnostic reference. No retained memory images and no trained retention model yet.

Memory pressure: tokenizer preflight passed. Prior source observations alone reach 1,342 tokens at turn 5 and 1,681 at turn 6, above 512; individual records fit the ceiling. During execution, require actual history >512 and require chunk-2 source observations absent from FIFO before delayed probes. Save retained/evicted turns and actual token counts. Source records create the pressure; no unrelated filler text is injected. This controlled annotation-rich load is not a naturalistic benchmark.

Summary acceptance: prompt a concise complete summary; allow up to 768 generated tokens so the 512-token retained cap is checked independently of generation termination. Accept only nonempty EOS-terminated summaries <=512 tokenizer tokens. Retry once with a shorter summary request; if both attempts fail, save explicit failure and halt rather than clip or substitute another policy. Log both attempts, tokens, finish reason, time and memory. EOS proves output termination only; factual completeness/faithfulness needs review against visible prefix records.

Answer provenance: reported prior answers remain distinct from checked observations and user corrections. The inference runner never opens offline reference-label files. Reset between policies, use greedy outputs (96-token diagnostic answer cap), fixed model revision and seed, and persist/reload state each turn. Read prior input only; no future questions/labels in policy prompts. Save/reload verifies state round trips, not full interrupted-process recovery.

Acceptance: all 18 memory answers and four visual calibrations complete; bounded states stay <=512; all accepted summaries terminate with EOS; FIFO loses early source records before probes; report successes, guesses/unsupported claims, errors, timing and allocation. If any condition fails, report an incomplete diagnostic rather than benchmark evidence. Keep all twelve sequences quarantined from formal split assignment pending defensible source-group evidence; different views do not prove independent flights.

Resource boundary: one Titan RTX, 20-minute wall-time maximum (<=0.3334 GPU-hours). No further expansion or training is authorized by this diagnostic itself. Existing course jobs remain untouched.
