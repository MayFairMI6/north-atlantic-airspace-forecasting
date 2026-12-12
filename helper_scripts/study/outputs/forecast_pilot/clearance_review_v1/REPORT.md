# Which route ambiguities are worth reviewing?

The lead analyst and specialist team selected two of eight flights to review before seeing the assigned clearances or realized Bluebird targets. A review reveals a simulated log entry at issue and selects the corresponding conditional forecast. Each remaining flight retains the equal-weight mean across its possible continuations. The main score is the ten-minute horizontal position error averaged over **all eight flights**.

I registered 24 fresh route-clearance panels and 24 fresh storm panels, 12 per boundary in each study. Route panels vary starting distance, speed, bend geometry, roster and gust seed. They offer filed, direct-to and vector/rejoin continuations. Storm panels simulate four separate eastbound lanes per profile under steady wind and gusts. They vary polygon location and width and the spacing of its two bypasses. Each panel uses original-boundary regional winds and three reports ending at minute 25. The target is minute 35.

The simple rule reviews the two cases with the largest mean pairwise WGS84 distance between their branch endpoints. The solo analyst and the two specialists saw identical numeric evidence. The team lead also received the independent specialist recommendations. All review methods use the same frozen Gander flow forecast as the starting point, with geometric offsets for each continuation. Model fit and simulated clearance log remain fixed across selectors.

## Mean ten-minute position error

Each number is in kilometres and lower is better. Every column averages 24 validated panels.

| Review policy | Route clearances, flow | Storm detours, flow | Route clearances, constant velocity | Storm detours, constant velocity |
|---|---:|---:|---:|---:|
| Review none | 8.507 | 30.138 | 7.868 | 30.337 |
| Uniform random two, exact expectation | 7.232 | 23.870 | 6.452 | 23.462 |
| Endpoint spread | 6.660 | 22.175 | 6.080 | 21.863 |
| Solo analyst | 6.660 | 22.175 | 6.079 | 21.863 |
| Specialist team | 6.633 | 22.175 | 6.051 | 21.863 |
| Hindsight best pair | 6.288 | 21.782 | 5.641 | 21.671 |

For route clearances, the team-minus-spread difference in flow error was **−26.49 m** (paired 95% interval **−79.60 to +0.12 m**). Excluding the two route pilot profiles yielded −28.90 m (−86.84 to +0.14). Against the solo analyst the team changed selections on three panels: it lowered error on one, raised it on two, and lowered the overall mean because the improvement was larger than the losses. The interval spans zero, so the study does not establish a team benefit.

In all 24 storm panels the solo analyst, specialist team and endpoint-spread rule selected exactly the same two cases. Flow error fell by 7.963 km per panel case relative to review none, equivalent to 31.85 km of summed endpoint error reduction per review slot. Constant velocity gave a similar ranking. Flow energy score under the simple rule fell from 5.634 to 4.628 km for route clearances and from 16.585 to 12.350 km for storm detours, using full conditional or unconditional ensembles in the local horizontal projection. Paired intervals use 4,000 whole-profile resamples at seed 924, stratified by boundary.

## Two cases from the sealed decisions

- **Route Gander 06.** Both selectors reviewed A1 in gusts. The team added A2 in gusts, while the rule added A2 in steady wind. The gust case contained a vector/rejoin clearance and went from 15.92 to 3.44 km of flow error when reviewed. The steady case kept its filed route and improved from 10.42 to 3.03 km when reviewed. Taking the gust case improved the eight-flight panel mean by 0.637 km. This one panel accounted for almost all the estimated team advantage over endpoint spread.
- **Storm Gander 01.** All selectors reviewed A4 under both winds. Its two forecast branches ended about 80 km apart. In the gust run the log disclosed the upper bypass and the error fell from 34.38 to 5.64 km. The lead's rationale was endpoint separation, the same decision criterion as the rule.

## Audit and limits

All 48 panels and 384 cases passed the simulator and forecast gates. The storm test verified all 384 flown bypass alternatives (two per aircraft–weather case), with a minimum clearance of **13.85 km** after rounding, measured on line segments between simulator states, while the filed counterfactual entered it. The full route and storm runs match their frozen issue evidence. A case retains the same target across the reviewed and unreviewed comparisons.

The simulated logs supply timely, correct branch disclosure without communication error or delay. The forecast spread rule has direct access to the candidate geometries, and the storm panels use stationary synthetic polygons and eastbound lanes. These experiments assess the decision to inspect a log at a fixed budget. They do not establish performance with incomplete or uncertain real clearances.

The run used **192 GPT-6 Luna requests**, at a token-priced estimate of **$0.08429** against the $5 cap. All requests and issued decisions were frozen before generating the study targets. The offline independent audit reconstructed 576 panel-level point comparisons within (3.33\times 10^{-10}) m. Saved receipts replay without API credentials.

[Protocol](protocol.json) · [Pilot checks](pilot.json) · [Decisions and provider receipts](decision_seal.json) · [Scores and worked cases](results.json) · [Independent audit](independent_point_audit.json) · [Offline reproduction](../../../docs/CLEARANCE_REVIEW_REPRODUCING.md)
