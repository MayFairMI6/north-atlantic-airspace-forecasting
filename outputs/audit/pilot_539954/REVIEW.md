# GAIVI pilot 539954 — completed diagnostic

Scheduler: COMPLETED, exit 0, one GPU for 124 seconds = 0.034444 allocated GPU-hours. Preparation 539951 completed in 194 seconds with zero GPUs. Qwen2.5-VL-3B revision 66285546d2b821cf421d4f5eb2576359d3770cd3, Transformers 4.51.3, Torch 2.5.1+cu121; see saved environment/model manifests. Peak tensor allocation approximately 8.03 GB; this excludes some device/context overhead and is not a Mac memory measurement.

The runner completed both six-turn policies and persisted/reloaded JSON memory at each boundary. It never opened offline references or GT files. Four current images, long edge <=448 pixels; no retained memory images, no learned retention, greedy 64-token answers, seed 17. This is a reduced harness diagnostic, not the full proposed experiment.

Both policies answered screen-left for turns 1 and 2, versus checked screen-right references, and repeated the incorrect direction at delayed turn 5. Both answered Cedar at turn 3 and left at turn 4. FIFO returned Aster and frames 23–41 at turn 6; summary answered unknown. Turn 5 omitted the requested current alias as well as giving the wrong direction. Formal scoring/human review remain pending; no accuracy estimate is claimed.

## Required High design review before expansion

1. FIFO memory never exceeded 466 tokens: all six turns fit the 512-token cap. The run does not test FIFO forgetting. Keep the proposal's main cap, but build actual causal event/dialogue records and longer/intervening histories sufficient to force eviction before claiming compaction gains. Select the final stress protocol on development/validation only, with evidence-delay and eviction checks logged.
2. Summary generation was capped at 128 tokens. From turn 2 onward, summaries repeatedly reached that cap and stopped mid-content; the final pre-query summary omitted the rename and later dialogue. This confounds summary quality with truncation. Support complete bounded summaries, log generation lengths/termination, and treat cut-off summaries as failures requiring diagnosis, not evidence of an intrinsic compaction limit.
3. Early visual-direction mistakes propagate into delayed answers. Audit visibility at 448 pixels, target disambiguation, and image-plane versus world-motion labeling; separate perception correctness from memory fidelity with clearly labeled checked-observation diagnostics.
4. Keep source timelines unassigned until independence can be justified. First-frame differences alone do not prove independence.

No additional jobs or full benchmark runs have been submitted after this diagnostic.
