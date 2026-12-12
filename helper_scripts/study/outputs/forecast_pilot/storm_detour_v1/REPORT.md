# Knowing the obstruction and knowing the selected bypass

I simulated one eastbound Gander route twice, with the registered steady wind and gust sequence. A fixed rectangle prohibited passage 4–64 km east of the projection origin and 10 km either side of its centre line. Two predetermined bypass routes went north or south of it. They were issued through Bluebird's action queue as lists of fixes. This is a geometric weather-avoidance case study. The rectangle is synthetic, with no intensity, motion, vertical development, aircraft-specific separation standard or meteorological observations.

Both wind settings had identical histories through issue across their three route branches. The filed continuation crossed the rectangle. Each flown bypass stayed clear over all 750 line segments from issue to minute 50 in the local azimuthal-equidistant plane. Their minimum clearances ranged from 15.00 to 15.04 km. The forecast itself was scored at ten minutes after issue.

| Model | Filed route only | Obstruction and both bypasses | Selected side disclosed |
|---|---:|---:|---:|
| Constant velocity | 25.79 km | 24.42 km | 3.47 km |
| Frozen Atlantic flow | 25.22 km | 24.42 km | 5.60 km |

These are mean WGS84 endpoint errors across the four realized detours (two sides and two wind settings). With the obstruction only, the two possible paths receive equal mass by construction. Its point forecast is the geodesic midpoint between their predicted endpoints. A midpoint between alternatives is a summary of destinations, not a route to fly. The corresponding two-point energy scores were 13.94 km for velocity and 15.00 km for flow. No distributional spread beyond the two side hypotheses is represented in that diagnostic. Disclosing the actual side removes this branch ambiguity. A single synthetic route cannot establish a general benefit for real storm avoidance.

Freeze order: geometry and assumptions in the [protocol](protocol.json), followed by [issue observations](prefix.json) and [predicted alternatives](predictions.json), then [realized route checks](targets.json) and [error table](results.json). Run `python tests/test_storm_bypass.py` in the study environment for an offline replay. For full regeneration run `python -m forecast_agents.storm_bypass` with actions `prefix`, `forecast`, `targets`, `score` in that order. Use the pinned Bluebird interpreter for prefix and targets, and the visual agent Python environment for forecast and score. All stages run locally.
