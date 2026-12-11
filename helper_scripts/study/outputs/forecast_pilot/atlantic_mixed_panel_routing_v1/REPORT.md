# Selective Astra review on mixed Bluebird panels

Eight fresh simulated profiles, four per boundary, were selected using only forecast regions derived from three reports available through issue. The forecast horizon was 10 minutes. Each of the eight menus contained both intersecting and separate regions. The 64 issue regions included 29 intersections and 35 separations, with 8 regions inside the rendering ambiguity band. The full decision records were sealed and checked against provider receipts before evaluating either realized post-issue maneuver.

The paired decisions share identical dark maps, proposals, first Luna map reading and exact signed clearances. One independent Astra map reader was called when Luna disagreed with numeric geometry or any of the eight regions fell within the archived rendering ambiguity band. Only the selective final analyst saw Astra's reply. For profiles without a trigger, one Luna choice served both policies.

## Scenario-selection loss

Loss is the absolute difference between the selected pair's mean signed report-gap-by-turn interaction and the full panel mean. Lower is better.

| Policy | Mean loss (km) | Cross-wind pairs | Final geometry correct |
|---|---:|---:|---:|
| Luna only | 0.0894 | 8/8 | 64/64 |
| Selective Astra | 0.0422 | 8/8 | 64/64 |

Selective review routed 2/8 profiles and changed 1/8 pairs. The paired selective-minus-Luna loss was -0.0471 km (exploratory 95% boundary-stratified bootstrap interval [-0.1414, +0.0000] km). Loss fell on 1 profiles, rose on 0 and tied on 7 (two-sided exact sign test p = 1.000). Expected loss for uniformly random cross-wind pairs was 0.1654 km, and for all distinct pairs it was 0.1439 km. The best attainable pairs averaged 0.0010 km.

## Map reading and cost

| Reader and subset | Correct | True intersections | Missed intersections | True separations | False intersections |
|---|---:|---:|---:|---:|---:|
| Luna, all profiles | 61/64 | 29 | 0 | 32 | 3 |
| Luna, routed profiles | 13/16 | 5 | 0 | 8 | 3 |
| Astra, routed profiles | 13/16 | 5 | 0 | 8 | 3 |

The ambiguity band triggered on 2 profiles. Luna disagreements triggered on 2 profiles. These reasons may overlap. The batch used 36 provider calls at an estimated $0.38734. The cost estimate uses returned token counts and the registered provider prices.

Profiles were intentionally selected for mixed geometry and span two simulated meridians. The routed subset is defined by ambiguity or a Luna classification disagreement, so its map-reader comparison is conditional on that selection rule. Each final arm uses a single response per routed profile. The eight paired decisions support an exploratory comparison and leave model-call variability and transfer to recorded flights unresolved.

[Protocol](protocol.json) · [Input manifest](input_manifest.json) · [Frozen choices](frozen_choices.json) · [Results](results.json)
