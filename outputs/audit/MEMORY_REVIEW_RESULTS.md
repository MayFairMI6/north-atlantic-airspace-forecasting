# Memory design review and corrected diagnostic — October 16, 2026

Completed GAIVI jobs: 539957 (39 s) and 539958 (28 s), both exit 0, one Titan RTX each. New allocation 0.018611 GPU-hours. Including initial pilot 539954, total recorded project GPU allocation is 0.053056 hours; 32.946944 hours remain against the provisional 33-hour ceiling. CPU audit/model preparation are recorded separately. These totals describe this project's captured jobs, not all work in the account.

## Corrections executed

- Real memory pressure: keep the same 512-token text cap and include shared checked per-frame source records. Before the delayed probes, full prior records exceed the cap; execution checks confirm early chunk-2 sources have left FIFO. No unrelated padding is used. Record-level eviction preserves complete retained records.
- Truncation: allow 768 generation tokens, independently check retained summary <=512, require EOS termination, retry once then halt on invalid output. No silent clipping or substitution. All six summaries in the final run terminated with EOS and stayed below the memory cap. Normal termination does not establish factual completeness.
- Separate perception from memory: raw-frame calibration at 448 and native 1088 produced the same wrong screen direction on this example. In the explicitly labeled oracle-perception diagnostic, every policy receives identical checked coordinates plus an event direction deterministically derived from the current chunk only. Frames 23–41 shift from x=232 to x=252, screen-right. A chunk identifier omitted in the first diagnostic is now explicitly passed.
- Source groups: keep formal train/validation/test assignments unresolved. Different camera views do not prove independent simulation timelines. Neither the 60-episode count nor independent-group coverage is established.

## Observed outcome (one development episode)

| Condition | Delayed alias + direction (turn 5) | Earlier alias + evidence (turn 6) |
|---|---|---|
| FIFO, 512 tokens | Unknown; early records evicted | Unknown |
| Recursive summary, 512-token ceiling | Correct-looking answer, but direction absent from stored memory: unsupported | Unknown |
| Full available history, separately costed | Correct: Cedar, screen-right | Correct: Aster, frames 23 and 41 |

The summaries used only 2–21 retained tokens in the final run and dropped useful facts. The earlier truncation mechanism is fixed; semantic omission/underuse of memory remains a baseline failure to address. The full-history answers show the final checked-event questions are answerable by the frozen solver when history is supplied. These are diagnostics, not accuracy estimates or evidence for learned compaction.

## Next implementation

Implement evidence-linked structured event/dialogue records with explicit old/new aliases, source-frame intervals, observation versus reported-answer roles, and unknown/conflict states. Compare an untrained structured-retention baseline before training a scorer. Test source-fact retention and unsupported claims independently of answer correctness; retain recursive summary as a baseline with logged omissions. Build actual causal observation records and genuine eviction into the end-to-end development protocol. Extend to multiple checked episodes only after the source-group/annotation audit supports defensible splits. Full process-interruption recovery still needs a separate test; current checks validate state serialization/reload boundaries.

High effort was recommended for this design review; no model-effort setting change is asserted. Routine runner work can use Medium; use High again before locking dataset independence, statistical comparisons, or interpretations that affect research claims. No additional GPU jobs were submitted after these two review jobs.
