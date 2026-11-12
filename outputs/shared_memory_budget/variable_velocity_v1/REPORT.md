# Matched-position video acceleration diagnostic

GAIVI job 587329 completed in 40 seconds on an NVIDIA TITAN RTX. Both reference models received the same four past positions and timestamps. Both conditional-flow sweeps used the same 14 numeric inputs, frame manifests, model capacity, initialization seed and training steps. Only the reference used to form the learned residual changed.

| Condition | Linear-reference ADE (px) | Acceleration-reference ADE (px) |
|---|---:|---:|
| Reference forecast alone | 5.11 | 9.60 |
| track_only | 7.62 | 8.32 |
| current_only | 11.84 | 22.25 |
| recent_b2 | 10.13 | 16.23 |
| spaced_b2 | 11.50 | 18.32 |
| feature_change_b2 | 9.17 | 17.50 |
| recent_b4 | 9.83 | 17.02 |
| spaced_b4 | 10.84 | 19.65 |
| feature_change_b4 | 11.12 | 20.24 |

The acceleration penalty was chosen using Toronto validation. The four-position linear reference achieved lower error than the acceleration reference on the 14 overlapping Heathrow development windows. Both regressions were anchored at the last observation. These are camera-relative image points with approximate annotations. Physical speed and acceleration are outside the scope of this result.

The 16-arm audit reproduced all saved metrics and checked that both sweeps used identical observed points and visual inputs. The original two-position result and its runner remain in their original artifacts. Qwen QA uses Haneda footage and is a separate diagnostic.
