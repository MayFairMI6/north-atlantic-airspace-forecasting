# Review: future-guided encoding and interaction-aware CFM

Reviewed November 8, 2026. Source: Wenkang Wan et al., Neurocomputing 698 (2026), 134250, https://doi.org/10.1016/j.neucom.2026.134250. Full HTML methods (3.2–3.7), experiments (4.1–4.5), conclusion and failure appendix were accessible through the user's USF institutional browser session. Earlier automated fetches returned 403; the earlier abstract-only limitation is superseded for this review. No source-code reproduction or independent verification of published results was performed. Do not archive the publisher's full text here.

## Main finding

The paper is directly relevant to numeric-history compaction and context retrieval. It is not aviation, raw-video compaction or conversational-memory research. Its CFM branch is a training-only regularizer; deployed predictions use a query-based multimode decoder. This corrects the impression that it deploys an iterative flow sampler analogous to our current pilot. FlowATC remains the primary anchor for our aircraft-generative-forecasting experiment; this paper is a related-method and novelty checkpoint.

## Mechanism and topic mapping

- **Inputs, section 3.2:** focal and neighboring agents' 2D position, heading and speed, plus vectorized HD map elements. Multiple possible future trajectories have probabilities. Here multimodal means alternative motion outcomes, not a video/language system.
- **History compression, section 3.3:** a two-layer MLP scores differential kinematics (delta x, delta y, delta speed). Top-k selection produces salient time indices. Cross-attention pools selected features into context, while maps use a PointNet-style encoder. This suggests a learnable numeric-retention comparator. It is different from our hand-coded displacement-change selection and different from selecting image patches.
- **Context and streaming, section 3.4:** three layers combine self-attention, future-guided cross-attention and a gating network. Queries generated from observed scene/focal features bias retrieval of historical memory toward likely movement intent. These are neural query vectors, not user questions. Their being called future-guided is not itself evidence of future-label leakage: they are described as generated hypotheses. Implementation causality still requires verification.
- **Inference, sections 3.5–3.7 and table 6:** the IA-CFM branch provides training guidance to a mixed-supervision decoder and is absent at inference. Loss combines main GMM/winner-takes-all terms, intermediate auxiliary supervision and IA-CFM. This is not an inference-time chain of thought, self-consistency rollout budget or the Euler integration used in our pilot.
- **Turns:** evaluated driving maneuvers include left/right turns and yielding. No multi-turn natural-language dialogue, aliases, dialogue corrections or answer-history compression is evaluated.
- **Memory duration:** Argoverse 1 uses 2-second observed histories/3-second forecasts; Argoverse 2 uses 5/6 seconds at 10 Hz. The streaming language should not be taken as proof of hour-scale persistence, cross-session memory or arbitrarily bounded external-memory operation.
- **Visual context:** scene maps and numeric trajectories are inputs. The article's visual figures do not establish raw camera-feature compaction.
- **Interaction:** neighboring road users and lane geometry are modeled. Airport taxiway/hold-short geometry, aircraft turn constraints, clearances and operational procedures are domain adaptations, not properties already demonstrated by the paper.

## Evidence and limits

Table 4: adding SIT alone changes minADE6 from .693 to .690 and minFDE6 from 1.342 to 1.340, with reported training time 8.5 to 6.5 hours. Thus its isolated accuracy gain is small; larger full-system gains should not be attributed only to compaction. Table 5 compares k=2/4/6/8; k=2 performs best on that validation setting, not a universal threshold for aircraft. Figure 3 reports same-model SIT latency reductions of 4.1–11.3% depending on density; the maximum 4x comparison uses a different baseline, QCNet. These comparisons must not be merged.

Full model: 6.3M parameters; reported training 7.5 hours on four A800 80GB GPUs; reported inference latency 26 ms. Table 7 mixes publicly reported and locally measured latency, so hardware-matched speed claims need caution. Main Argoverse results are competitive rather than uniformly best. No uncertainty interval or seed-robustness claim was established by this review. Appendix A describes conservative predictions missing more assertive realized maneuvers. Confidence-sensitive error metrics do not establish full calibration or safety. Data-availability statement says available upon request; underlying benchmarks are public, but processed assets/source-code access was not verified.

Implementation details requiring resolution before adoption: section 4.1.3 names learning-rate/weight-decay symbols without their numeric values in the inspected text; differentiability/training of hard Top-k scoring needs code inspection; memory update/eviction and a strict total-context capacity are not established by the prose reviewed. Because full agent features also appear as pooling queries, Top-k keys/values alone should not be equated to a strict retained-observation budget without auditing all information paths.

Equation-level observation (our analysis): the displayed velocity target and prediction in equation 7 subtract the same noisy state. Their difference in equation 8 algebraically reduces to predicted-anchor minus target-anchor error in normalized coordinates. This auxiliary L1 term is therefore not, by itself, proof of an explicit temporal-acceleration or smoothness penalty. Do not transplant it as the standard CFM derivative target r−z from our pilot without reconciling the parameterization and training-only use.

## What to adopt and when

Before November 13: cite as related work in the discussion/review notes, explain the distinction between a trained temporal scorer and our heuristic, and keep the completed pilot frozen. Do not switch to its full multi-agent/map/auxiliary-decoder architecture. The short deadline does not support claiming a reproduction.

After Slot A: version a compact learnable saliency module on numeric histories; keep the same forecast objective/capacity controls initially. Compare against the heuristic, recent and spaced histories at equal budget; inspect all context paths for leakage; choose k using validation only; use a fresh holdout because existing test results were inspected. Only then consider visual feature selection with aligned video/track supervision. This is a proposed extension, not an accepted result.

StreamChat remains the supporting visual/dialogue-memory reference. AVIS 2026 remains the supporting VLM evidence/reasoning-allocation reference. Neither conversational turns nor AVIS reasoning budgets are covered by this road-forecasting paper. No single paper has been established to cover every discussed interest.
