# Cabin scene-observation adapter — frozen run v1

Frozen before the first model evaluation on Schiphol/Zurich. Settings and code hashes are in cabin_adapter_run_v1.json. Reference packet remains unchanged.

## Causal observations and provenance

Qwen2.5-VL-3B-Instruct, revision 66285546d2b821cf421d4f5eb2576359d3770cd3, observes four current raw sampled frames without any task question, conversation or reference answer. One description per current frame is requested, with an explicit uncertainty flag. The adapter rejects missing/duplicate/future frame IDs, extra fields including claimed source roles, invalid uncertainty and overlong descriptions. Validation establishes source provenance, not semantic correctness. Invalid extraction is logged and supplies no text observations for that chunk; current raw images remain available. One shared extraction serves every policy.

User aliases/corrections are parsed only from the existing explicit first/second sampled-chunk naming and rename templates. Corrections require a retained, unambiguous alias target; otherwise record a conflict. Model answers remain unverified reports and never create user/visual facts. New observations cannot update past scene truth. Facts are observations of discrete sampled frames, not continuous event intervals or aircraft-motion estimates.

## Bounded comparison

Three untrained policies, seed 17, greedy decoding and 128-token answers. Each gets four current images, at most four retained images and 512 model-token text memory. Serialized state and rendered memory must each fit 512 actual tokenizer tokens, including image-pointer metadata. Policies start empty for each file and save/reload after every turn. Only retained state and current records/images are eligible; diagnostic archives are never queried.

- FIFO: whole-record recent suffix and four most recent past images.
- Recursive summary: complete, EOS-terminated model summary with uncertainty/source roles; streaming uniform hash-priority image reservoir (four). Two bounded summary attempts maximum; otherwise stop that policy and report partial results. Invented frame IDs are rejected. Summary text can still contain semantic errors.
- Structured: prioritize conflicts, explicit names/corrections and then VLM scene records with current-query/alias relevance. Retain whole records, keep reports lowest, and choose up to four image pointers from the prior retained/current pool using the same scene priorities.

Image policies differ, so this is a bundled text/image retention comparison, not a text-only causal ablation. No learned scorer is implemented or trained in this run. No oracle reference facts are supplied as observations. The one-turn loader omits future questions/images; earlier frames can be shown only through retained pointers.

## Checks and interpretation

Use synthetic scenes for adapter tests and tokenizer preflight. Pin code/input/frame hashes before external inference. Do not revise methods to improve these files after observing outcomes; any such use retires them to development. Evaluate all six frozen turns per file, reporting the three delayed turns separately. Score answers and frame citations against the separate frozen reference packet after inference. Distinguish a correct answer, a valid reference-frame citation and actually available retained evidence; correct-looking guesses are not supported memory successes. Report extraction/JSON/EOS/budget failures explicitly.

Two source files and assistant-reviewed reference labels support descriptive counts only; airport, scene and viewpoint remain confounded. AirTrack's source-independence gate is unaffected. The 20-minute single-GPU limit is a job bound, not a performance estimate. Keep minimal job/environment/runtime provenance, without a cumulative usage ledger.


## Version 2: development contract fix

Job 539996 was stopped after repeated schema/ID failures. The model copied the literal placeholder ID or omitted required fields; rejected observations were never promoted into memory. Preserve v1 outputs/settings/executed code. This inspection motivated a contract change, so both clips are now development data for subsequent method claims.

Version 2 freezes cabin_adapter_run_v2.json before rerunning: one raw image per plain-text caption; the adapter binds its caller-owned ID/timestamp rather than trusting generated IDs. Every description remains an uncertain VLM observation. Answers use plain text and exact frame citations, which are extracted without converting guessed numeric IDs. The original question/reference files are unchanged. Text/image budgets and retention rules are unchanged. A seventh synthetic test covers single-image identity binding, truncated output and tampered metadata. No semantic annotation or reference answer is supplied to the extractor. Future independent evaluation needs fresh reserved footage.
