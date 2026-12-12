# What does a route clearance add to a ten-minute forecast?

A flight approaching an oceanic boundary can follow its filed bend, skip it on a direct clearance, or turn off route before being directed back. I simulated all three continuations from the same observed history. An instruction visible when the forecast was issued improved the predicted position relative to continued use of the filed route. The size of that improvement depends strongly on the route-following approximation. Direct-to often leaves a flight close to its previous ground track, a strong baseline of its own.

## Design and controls

At minute 25 the predictor received three position reports at minutes 15, 20 and 25. The target was the simulated position at minute 35. Each of 24 profiles supplied four aircraft in steady wind and gusts across Gander–Shanwick and New York Oceanic East–Santa Maria: 192 matched histories, each branching into three, for 576 aircraft continuations. The new filed route contains a northern dogleg and a downstream rejoin fix. All 48 four-aircraft roster/weather families passed the common-history check.

- **Filed.** Bluebird continues the existing route. With no amendment, visible- and withheld-clearance predictions must equal the filed-route prediction.
- **Direct.** The minute-25 clearance sends the aircraft straight to a downstream filed fix, bypassing the dogleg.
- **Vector then rejoin.** At minute 25 the pilot receives a true-heading vector for five minutes and the intended rejoin fix. The simulator issues the direct-to action at minute 30. The heading command is the planned 20-degree offset rounded to an absolute five-degree heading, yielding observed command magnitudes of 17.55–22.48 degrees. All 192 vectored flights tracked toward the downstream fix; none had reached it by minute 35.

The latest-two-report velocity and frozen Gander conditional-flow model provide the baseline endpoint. Each prior flow fit contributes 32 draws; the point forecast here averages all 96 draws. The filed-route update adds the geometry predictor's filed-minus-straight displacement. The visible-clearance update adds the instructed-minus-filed displacement to the filed forecast. A clearance withheld until minute 30 contributes nothing to a minute-25 forecast. All withheld predictions matched their filed counterparts exactly. Each candidate and comparator used the same realized endpoint, including when comparing whether an instruction was available.

## Primary estimator and the waypoint failure

The original registered estimator steered toward the next fix at constant observed ground speed with a 1°/s turn cap. It sometimes circled instead of progressing to the next leg: 96 of 192 filed paths accumulated at least 270° of turning in the issue-only diagnostic. This inflated the apparent reduction from clearance disclosure to 61.10 km for direct and 65.24 km for vector/rejoin under flow. These large differences characterize a faulty filed-route comparator.

Before publishing or scoring target tracks, the initial release was stopped. A separate sensitivity estimator began each turn with a geometric fly-by lead, bounded by the outbound leg length. It passed the waypoint-sequencing check for all 192 histories while preserving the track-only forecasts and their draws. Both versions and the release chronology are retained. The sensitivity comparisons below better describe how much information the clearance provided within these synthetic scenarios.

| Flown continuation | Model | Track only (km) | Filed or withheld (km) | Visible instruction (km) |
|---|---|---:|---:|---:|
| Filed | Frozen flow | 11.36 | 3.70 | 3.70 |
| Direct | Frozen flow | 3.73 | 13.19 | 2.99 |
| Vector then rejoin | Frozen flow | 16.50 | 17.79 | 3.61 |
| Filed | Constant velocity | 13.08 | 3.96 | 3.96 |
| Direct | Constant velocity | 2.32 | 10.94 | 0.82 |
| Vector then rejoin | Constant velocity | 16.92 | 16.86 | 2.96 |

Entries are mean horizontal WGS84 endpoint errors over 192 cases per continuation. The corrected frozen-flow mean error reduction relative to filed-only was 10.202 km for direct (95% interval 9.996–10.407 km) and 14.188 km for vectors (13.752–14.634 km). Each of 4,000 paired bootstrap draws resamples whole profiles within boundary at seed 924. Excluding the two development profiles gave 10.203 and 14.249 km respectively. Relative to *track only*, the direct reduction was 0.747 km; errors rose on 48 of 192 cases. Vector disclosure beat track only by 12.896 km on average and improved every case. The known-clearance CV predictor had lower absolute error than flow for both amended routes.

Direct disclosure reduced mean absolute along-route and cross-route errors by 10.356 and 1.496 km against the filed forecast. For vectors these reductions were 4.575 and 13.354 km. The coordinates use a common issue-to-next-filed-fix direction in every matched comparison; the magnitude is WGS84 geodesic distance at the verification time.

## One flight through the calculation

Gander profile 01, gusts, aircraft A1. The three observed coordinates (latitude, longitude) were (52.3150°, −32.8765°), (52.3364°, −31.7981°), and (52.3478°, −30.7211°). At minute 25 the new instruction was **“Proceed direct A1RE.”** The next filed fix was A1IN, followed by the dogleg. The direct clearance pointed to (52.3369°, −28.2393°). The repaired filed-only flow forecast put the aircraft near (52.3882°, −28.7356°), while timely clearance put it near (52.3710°, −28.5955°). Against the simulated target (52.3414°, −28.5602°), error fell from 13.032 to 4.077 km. Withholding the instruction reproduced 13.032 km.

## Interpretation

This tests **the value of knowing an instruction** on synthetic routes with known execution. The same deterministic route correction applies to both baseline models. These data show no independent advantage for flow over velocity when both use the clearance. The experiment also treats instructed true heading as the desired ground direction; wind correction and aircraft-specific turning behavior remain imperfect. A natural next test would use independent observed, timestamped clearances and target positions, and vary how long the maneuver is executed or whether a command is declined.

[Original design](design.json) · [Registered forecast seal](forecasts/freeze_manifest.json) · [Fly-by sensitivity protocol](forecasts_flyby_v2/protocol.json) · [Release chronology](audit/outcome_release_receipt.json) · [Full results](results.json) · [Independent audit and worked example](score_audit.json) · [Synthetic storm detours](../storm_detour_v1/REPORT.md)
