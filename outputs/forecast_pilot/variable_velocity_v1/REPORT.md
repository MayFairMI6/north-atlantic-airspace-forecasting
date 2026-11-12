# Variable velocity baseline diagnostic

The learned CFM model predicts each future position separately, so its velocity may change. Constant velocity extrapolates the latest two observed positions. This diagnostic compares it with two deterministic models using the same six retained past positions as each numeric CFM policy.

Fit an anchored straight line or a quadratic to past positions at their actual observation times. The quadratic allows a constant acceleration vector and therefore changing velocity. Choose its acceleration penalty on the frozen JFK validation day only. Preserve the old JFK evaluation sample as development evidence.

| Retained history | Smoothed linear ADE (m) | Regularized acceleration ADE (m) |
|---|---:|---:|
| Spaced | 33.40 | 30.47 |
| Recent | 26.47 | 23.27 |
| Displacement change | 30.61 | 26.47 |

The original last-two constant-velocity reference is 22.18 m ADE and 44.06 m FDE. Recent acceleration is 23.27 m ADE and 47.53 m FDE. It improves on the six-state smoothed linear fit and remains above the original reference. One development day and the original cohort filters bound these comparisons.

Three tests verified exact synthetic acceleration, constant motion, translation invariance and future-observation rejection. CPU-only. See protocol.json and results.json for the frozen ridge grid, validation choices and predictions. Estimating acceleration in the visual experiment would require more observed points per condition and measured camera/annotation error. Reuse a common observed track across visual policies so the memory comparison stays fair.
