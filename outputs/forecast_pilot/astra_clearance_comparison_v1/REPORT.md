# Forecast-region clearance with Astra and Luna

The balanced challenge and the representative decision study answer different questions. Both kept the approved clock-only map display, local east–north projection and Bluebird provenance. A forecast disk projects to an axis-aligned ellipse. The region touches or crosses the displayed meridian when its signed clearance, the horizontal distance from the center to the meridian minus the east semiaxis, is zero or negative. Forecast-region intersection is distinct from a realized aircraft crossing.

## Visual discrimination

Each configuration classified all 12 genuine intersections and all 12 genuine separations on archived issue-time geometry. A rule that always declared separation would have classified half correctly. The closest overlap was 0.529 km and the closest gap was 0.549 km. Both configurations also scored perfectly using the map alone. The data therefore show a ceiling on this selected, single-region display. These cases were selected to balance the classes, so the proportions do not estimate real-world crossing rates. [Full challenge and clearance bands](../astra_clearance_challenge_v1/REPORT.md)

## Choosing scenarios

A Luna lead consulted either Luna at low effort or Astra at medium effort. All four arms received the same issue-time images and the same two independent initial proposals. Only the clearance arms received the numerical geometry checks. Twelve independently specified profiles across the two boundaries supplied the 48 decisions. The hidden full-panel scorer ran only after every pair had been committed. Lower loss means the selected pair was closer to the full panel mean.

| Advisor | Map alone, mean loss | Map plus clearance, mean loss |
|---|---:|---:|
| Luna low | 35.56 m | 35.84 m |
| Astra medium | 12.50 m | 11.21 m |

Across configurations, checked minus map-only loss was −0.50 m with an exploratory boundary-stratified 95% bootstrap interval of −2.97 to +2.00 m. Nine profiles tied and the paired sign test gave p = 1.00. The decision panels contained 96 separations and zero intersections; every arm classified them all correctly. The signed numerical distances still differed across candidates and were visible only to the clearance arms.

Astra's mean loss was 23.85 m lower than Luna's when averaging across both evidence conditions. Eight profiles tied. One New York Oceanic East–Santa Maria profile accounted for about 93% of the summed difference; the remaining eleven averaged 1.76 m in Astra's favor. The study tested one consultation per arm at different model efforts. It does not establish a general model ranking. [Decisions, costs, baselines and paired uncertainty](../astra_clearance_decisions_v1/REPORT.md)

The two stages used 184 metered API calls in total, estimated at $5.49018. The independent audit checked all 96 challenge judgments, 384 representative-region judgments, 48 final pairs and 96 candidate interactions. [Independent verification](../astra_clearance_decisions_v1/audit.json)
