# Validation-led point-forecast mitigation

GAIVI584943 completed0:0 on TITAN RTX,8s. No training or paid API calls. Prior samples reproduced from checkpoints before postprocessing. Scale selected only from Toronto validation ADE over {0,.25,.5,.75,1}. Old Heathrow evaluation was previously inspected, so this is an exploratory diagnostic, not a fresh performance claim.

The mitigation predicts CV + alpha*(CFM sample mean - CV). Alpha0 is exactly constant velocity; it does not establish a visual advantage. This is point-forecast postprocessing, not a calibrated distributional forecast.

| Arm | Validation-selected alpha | Original ADE(px) | Mitigated ADE(px) |
|---|---:|---:|---:|
| track_only | 0.25 | 5.61 | 5.95 |
| current_only | 0.25 | 11.89 | 6.43 |
| recent_b2 | 0 | 7.73 | 6.99 |
| spaced_b2 | 0 | 9.46 | 6.99 |
| feature_change_b2 | 0 | 12.99 | 6.99 |
| recent_b4 | 0 | 7.28 | 6.99 |
| spaced_b4 | 0 | 9.33 | 6.99 |
| feature_change_b4 | 0.25 | 7.65 | 6.41 |

CV ADE is6.99px. Several arms choose alpha0;both current-only and feature-changeB4 improve over their unmitigated values and fall below CV in this inspected sample. Neither beats the equally mitigated track-only baseline (5.95px). Differences are below the assumed8pixel annotation scale. **No visual-retention benefit is established.** Validation selection can reduce harm from an unreliable residual head, but cannot fix weak labels or create absent visual information.

All selected-alpha point metrics recomputed from saved arrays and validation minima checked. Review provenance remains same-agent. Next checks are reviewed event probes, a full-evidence QA control, current-only solvability and new source-level evaluation. Do not select a policy or alpha using old test performance.
