# Structured evidence-linked retention — October 16, 2026

Implemented an untrained deterministic retention baseline and tested it on GAIVI. Six tests pass locally and on GAIVI: corrections and reported-answer separation; missing/contradictory evidence rejection; unknown/colliding alias conflicts; bounded state and eviction; negative rename requests; and restoration in a fresh Python process. The executed runner also checks real Qwen-token limits, causality and state round trips.

## Behavior

Store source-linked name declarations, explicit renames, checked image-plane events with frame endpoints, unresolved conflicts, and separately marked unverified assistant reports. Parse only the documented explicit naming/rename templates; this is not a general natural-language intent parser. Validate event subject, source frames, delta and direction before atomically updating state. Conflicts outrank aliases, events and reports; current-query chunk references affect event priority. Pack whole records using only the previously retained bounded state and current observations, never the diagnostic archive or future questions. Both serialized state and model-readable memory must fit 512 tokenizer tokens. Serialize/reload every turn. Fresh episode/policy initialization is handled by the runner.

## GAIVI outcome

Initial compact-JSON job 539967 completed in 30 seconds: source facts were retained, but the solver failed the final evidence question. Final readable-rendering job 539970 completed in 30 seconds. All four conditions were rerun on the same frozen model and checked-observation inputs. Structured memory used at most 377 rendered tokens; serialized state also passed its <=512-token runtime check.

| Condition | Delayed alias/direction | Earlier alias/source frames |
|---|---|---|
| FIFO | Unknown after evidence eviction | Unknown |
| Recursive summary | Correct-looking direction without retained source support | Unknown |
| Full-history diagnostic | Correct and supported | Correct and supported |
| Structured retention | Correct: Cedar, screen-right; supported | Correct: Aster, frames 23–41; supported |

The final structured run retains the actual chunk-2 event and user-turn-3 correction before answering. The rendering names each role/source explicitly; it supplies no new facts or reference answers. These results apply to one repeatedly inspected development episode with oracle-perception inputs, not a trained method, unseen data, or raw-video generalization.

## Resource accounting

Two new GPU jobs used 60 seconds total = 0.016667 allocated GPU-hours. Total captured project GPU allocation is now 251 seconds = 0.069722 hours; provisional remaining allowance 32.930278 hours. Airport sample audits are CPU-only and recorded separately. No account-wide usage claim is implied.

## Next gate

The implementation/test work can use Medium. Use High before fixing benchmark source independence, international task definitions, or interpretations affecting research claims. Real-video perception mistakes, defensible held-out source groups and the trained scorer remain unresolved. Freeze the development protocol before evaluating new episodes; use multiple independent sources and label audits before drawing performance conclusions. Retain the initial failed-readout run as evidence rather than hiding it.
