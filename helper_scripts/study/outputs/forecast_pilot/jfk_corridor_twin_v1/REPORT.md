# JFK approach corridor twin

[FlowATC](https://arxiv.org/abs/2609.16528) anchors the learned trajectory model. The comparison asks whether explicit approach geometry adds value to a 30-second forecast built from six recent positions. The two qualifying JFK arrival corridors are historical track families. FAA geometry covering the 2022 evaluation dates could not be verified in the available releases. The names identify approach directions and carry no runway or clearance assignment.

## Cohorts and controls

| Approach family | Development flights | Calibration flights | Held-out flights |
| --- | ---: | ---: | ---: |
| From the northeast | 561 | 147 | 73 |
| From the southeast | 107 | 31 | 37 |
| From the south, below gate | 78 | 39 | 5 |

The builder locks centerlines on May–August 18 development tracks. It assigns corridors from absolute pre-cutoff horizontal history, subject to a maximum trajectory mismatch and heading mismatch and a margin over the next candidate. The July/August history used here is part of the development pool for this new question. Calibration uses August 20–September 11 source dates. Testing uses the six new September 13–23 source partitions with no reserve dates. Flight IDs and chronological cutoff intervals are disjoint across all three splits. Each retained corridor has four scored test source dates. Only two partitions contain both corridors, with one southeast flight in each. Corridor and calendar effects are therefore difficult to separate. Source-file dates can precede actual UTC cutoff dates for overnight arrivals. The centered six-state history, 30-second horizon and 20-path budget are held fixed across the flow arms.

The corridor-conditioned and track-only models use identical architecture, three matched training seeds and 1,500 updates per fit. The corridor slots encode along-route progress, lateral offset and heading error relative to the static training-derived route. Their track-only counterparts are zero. The two deterministic controls use either the latest observed displacement or extrapolate along the closest corridor. The forecast protocol and source code record settings and manifests. Disks target 80% observed horizontal coverage at each horizon, using pooled calibration flights and a separate radius for each forecast and seed.

## Held-out comparison

Horizontal average displacement error (ADE) averages the errors of the mean forecast at six steps. Horizontal final displacement error (FDE) uses the +30-second endpoint. Energy scores the distribution of whole horizontal trajectories. Lower is better.

| Forecast | Northeast ADE / FDE (m) | Southeast ADE / FDE (m) | Equal-corridor ADE / FDE (m) | Equal-corridor energy (m) |
| --- | ---: | ---: | ---: | ---: |
| Constant velocity | 267.0 / 455.7 | 186.3 / 321.3 | 226.6 / 388.5 | 629.4 |
| Along-corridor baseline | 325.2 / 549.6 | 185.3 / 319.4 | 255.2 / 434.5 | 700.0 |
| Track-only flow | 72.2 / 108.5 | 131.1 / 211.0 | 101.6 / 159.7 | 219.3 |
| Corridor-conditioned flow | 73.1 / 109.7 | 138.7 / 222.8 | 105.9 / 166.2 | 228.3 |

| Forecast | Northeast +30 s coverage | Southeast +30 s coverage | Equal-corridor +30 s coverage | Mean region area (km²) |
| --- | ---: | ---: | ---: | ---: |
| Constant velocity | 76.7% | 83.8% | 80.2% | 1.282 |
| Along-corridor baseline | 74.0% | 83.8% | 78.9% | 1.426 |
| Track-only flow | 92.2% | 77.5% | 84.9% | 0.178 |
| Corridor-conditioned flow | 93.2% | 72.1% | 82.6% | 0.179 |

Track-only has lower error and energy on both approaches and lower equal-corridor ADE and FDE in each matched seed. The measured conditioning features did not improve the forecaster. The learned arms have practically similar disk footprints, with lower southeast coverage for the corridor-conditioned arm. This is a two-corridor result from one airport and does not establish generalization to an unseen corridor. The third candidate failed the predeclared count/date gates, so the planned leave-one-corridor-out comparison was skipped.

## Bluebird and replay verification

BluebirdATC v0.4.0 represents the checked corridor geometry using its airspace, sector, fixes and route modules. The project verified coordinate round trips and five-second timestamps, and ran the imported experimental centerlines as synthetic routes. Separate seeded straight and turn checks verified actual heading changes in the simulator, including about 90° in all three turning runs. A repeat produced identical check output. The simulated cases are engineering checks. The forecast metrics above use only recorded JFK flights.

The offline viewer opens in Bluebird mode. In Recorded JFK, select a corridor, an example flight and one of the four forecast methods. The default is track-only flow. The selected learned arm displays seed 17 and its own validation-fit disk statistics for the held-out corridor, while the report averages across three seeds. The map uses projected coordinates, learned draws and a separate recorded outcome control. Its cells display ensemble shares. The coverage panel reports the distinct prediction disk evaluation. The archived JFK comparison remains selectable.

A repeat fit produced byte-identical forecast paths and scores. The packaged viewer passed desktop and mobile-width checks in Chrome with networking disabled. The original report reproduction tests and submission checksums passed after the new viewer was packaged separately.

The [weather scenario extension](../jfk_weather_scenarios_v1/REPORT.md) runs both approach routes and an initial climb together with Bluebird wind and forecast fields. It tests the simulated effect of wind shear and synthetic gusts separately from the recorded-flight FlowATC experiment.

[Full scores](forecast_results.json) · [Forecast protocol](forecast_protocol.json) · [Cohort manifest](cohort_manifest.json) · [September sources](test_sources.json) · [Bluebird audit](bluebird_checks.json) · [Reproduction guide](../../../docs/jfk_corridor_forecasts.md)
