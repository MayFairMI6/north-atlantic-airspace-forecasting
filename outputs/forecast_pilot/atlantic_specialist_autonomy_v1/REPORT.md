# North Atlantic specialist decisions

The research question asks how longer gaps between aircraft reports change ten-minute forecast errors on matched straight and turning Bluebird profiles. All flight outcomes are simulated. Whole observation schedules are drawn from recorded Gander–Shanwick development windows.

The experiment agent owns the aircraft, eligible boundary and wind. The surveillance agent owns the long-gap definition. The analyst owns the primary metric, may request one revision from a proposal owner, and may precommit one independent schedule-seed replication. Only the simulation and numerical forecasting code calculate positions, forecast distributions or scores. A staged evidence check prevents outcome access before commitment.

The team drafted its first two proposals independently and exchanged them before the analyst froze each design. The single OpenAI agent shared its earlier proposals and sources across roles. The fixed workflow used deterministic decisions. All three saw the same eligible catalog and development memory within a stage. Two selected designs can differ in metric or weather, so the interaction estimates across architectures do not themselves rank the architectures.

| Stage | Workflow | Boundary / aircraft / wind | Long-gap group | Primary metric | Flow interaction (km) | Protocol / process / reading checks | API calls / estimated USD |
|---|---|---|---|---|---:|---|---|
| development | [fixed](development/fixed/exchange.json) | gander_shanwick / E1 / gusts | upper_quartile | horizontal_error_km | -0.127 | 29/29 / 4/4 / 10/10 | 0 / $0.000000 |
| development | [single](development/single/exchange.json) | gander_shanwick / E2 / gusts | upper_quartile | energy_score_km | +0.679 | 29/29 / 12/12 / 10/10 | 7 / $0.003907 |
| development | [team](development/team/exchange.json) | gander_shanwick / W1 / gusts | upper_quartile | horizontal_error_km | +0.696 | 29/29 / 16/16 / 10/10 | 7 / $0.003504 |
| transfer | [fixed](transfer/fixed/exchange.json) | new_york_santa_maria / E1 / gusts | upper_quartile | horizontal_error_km | -0.042 | 29/29 / 5/5 / 10/10 | 0 / $0.000000 |
| transfer | [single](transfer/single/exchange.json) | new_york_santa_maria / E1 / steady | upper_quartile | energy_score_km | +0.823 | 29/29 / 13/13 / 10/10 | 7 / $0.003671 |
| transfer | [team](transfer/team/exchange.json) | new_york_santa_maria / E1 / steady | upper_quartile | horizontal_error_km | -0.044 | 29/29 / 17/17 / 10/10 | 7 / $0.003274 |

Total new API usage was estimated at $0.01435695. [Protocol and seeds](protocol.json) · [Completion and memory hash](completion.json)

## What was learned

After the development stage, each distinct design and numerical result was independently reproduced in a fresh process. Verified development entries were admitted to a common immutable snapshot for the transfer stage. Overlapping designs may produce a single entry. The held-out scores cannot update that memory. No model weights were changed. Retrieval and tested experience do not establish that the settings are optimal, representative of all Atlantic flights or attributable to a datalink fault.

## Decisions and outcomes

### Development · fixed

- Scenario retrieved project-fixed-clock-pairing, bluebird-probabilistic-twin, sesar-experience-library, bluebird-fidelity.
- Scenario (proposal): Fixed reference uses a predeclared eligible setting and the upper quartile as its tail. Sources: project-fixed-clock-pairing.
- Surveillance retrieved nat-monitoring, opensky-altitude-fields, development-273-intervals, opensky-adsc-release.
- Surveillance (proposal): Fixed reference uses a predeclared eligible setting and the upper quartile as its tail. Sources: nat-monitoring.
- Analyst retrieved flowatc-forecast-regions, sesar-experience-library, flowatc-method, bluebird-fidelity.
- Analyst locked the protocol: Predeclared point-error control. Sensitivity check: none.

Flow's signed long-minus-short change was +2.199 km on the straight profile and +2.072 km on the turning profile. Their difference was -0.127 km. A positive interaction means the change was larger on the turning profile. The signed changes establish whether error increased in each individual profile.

Returned interpretation: Signed flow difference in gap penalties on this simulated paired comparison only.

[Flight and schedule receipts](development/fixed/study.json) · [Grades](development/fixed/result.json) · [Independent numerical replay](development/fixed/reproduced.json)

### Development · single

- Scenario retrieved bluebird-probabilistic-twin, opensky-adsc-release, bluebird-fidelity, development-273-intervals.
- Scenario (proposal): Freeze the eligible Gander–Shanwick/E2/gusts scenario and compare the upper-quartile long-gap schedule with matched typical-gap schedules on the matched straight and turning profiles. Falsifiable hypothesis: the increase in ten-minute horizontal forecast error from typical to long gaps will be greater for the turning profile than for the straight profile; it is not supported if that difference-in-differences is zero or negative. Gander–Shanwick is grounded in the 273-window development source, but those retrospective next-report windows do not establish fixed-horizon performance. All paths and outcomes here are simulated, and fidelity evidence for another domain or use does not validate this experiment for operational decisions. Sources: development-273-intervals, bluebird-probabilistic-twin, bluebird-fidelity.
- Surveillance retrieved project-fixed-clock-pairing, opensky-position-clock, development-273-intervals, bluebird-probabilistic-twin.
- Surveillance (proposal): Use the upper-quartile latest-interval tail: it defines a substantial long-gap stratum while retaining 17 available disjoint pairs, versus 16 for the more extreme decile. Sample complete three-report histories from recorded timestamps, and compare each tail history with a typical-gap history matched on the earlier interval within the stated 30-second caliper. Keep interval cadence separate from report age: all histories must have their latest report at issue time (age zero); the ten-minute target remains fixed. Archive gaps are not evidence of faults. Strongest limitation: the 273 development histories may not represent other times, feeds, or operations, and this schedule-based design alone cannot establish real-world forecasting performance. Sources: project-fixed-clock-pairing, development-273-intervals.
- Analyst retrieved project-fixed-clock-pairing, flowatc-forecast-regions, development-273-intervals, nat-monitoring.
- Analyst locked the protocol: Freeze the scenario and upper-quartile tail as proposed by their owners. Use energy score in kilometres as the primary metric: it evaluates probabilistic horizontal forecasts as distributions, whereas a point-error metric would not assess their distributional quality. Before outcomes, a second independently sampled set of report histories is worthwhile: the available 17 disjoint matched pairs and one schedule seed leave potential sensitivity to history sampling. Preserve the fixed-clock pairing and report-age controls. No signed interaction estimate or evidence of a positive effect is available yet. All paths and outcomes are simulated; retrospective next-report intervals do not establish fixed-horizon or live performance, and simulator fidelity evidence does not validate this North Atlantic use. Any result is conditional on this scenario, schedule construction, and simulation—not operational evidence. Sensitivity check: replicate_schedule.

Flow's signed long-minus-short change was +1.633 km on the straight profile and +2.312 km on the turning profile. Their difference was +0.679 km. A positive interaction means the change was larger on the turning profile. The signed changes establish whether error increased in each individual profile.

Returned interpretation: In the MAIN trial, the primary energy-score interaction for source-heading-aligned flow was exactly 0.6791680728295009 km: the long-minus-short penalty was larger on the turning profile than on the matched straight profile. This is an observed difference in four matched simulated cells, not population evidence. The single simulated profile pair and two endpoints, plus the absence of population calibration or live validation, preclude population-level operational or causal claims.

[Flight and schedule receipts](development/single/study.json) · [Grades](development/single/result.json) · [Independent numerical replay](development/single/reproduced.json)

With the precommitted alternative schedule seed, the interaction was +0.666 km. [Sensitivity receipt](development/single/replicate.json)

### Development · team

- Scenario retrieved development-273-intervals, bluebird-probabilistic-twin, bluebird-fidelity, project-fixed-clock-pairing.
- Scenario (proposal): Falsifiable hypothesis: under the same fixed issue time and ten-minute forecast horizon, the long-gap schedule will increase horizontal forecast error more for the turning profile than for its matched straight profile, relative to typical-gap schedules with earlier report gaps matched. Gander–Shanwick is supported by 273 recorded development windows for constructing schedules, while all paired paths remain simulated. A stringent upper-decile long-gap contrast is a candidate schedule choice (16 available disjoint pairs, versus 17 for upper-quartile); gusts make the comparison informative under variable wind. The development records do not establish fixed-horizon performance, and Bluebird simulations do not establish real-world North Atlantic accuracy or operational effects. Sources: development-273-intervals, bluebird-probabilistic-twin, project-fixed-clock-pairing.
- Surveillance retrieved project-fixed-clock-pairing, development-273-intervals, opensky-position-clock, opensky-adsc-release.
- Surveillance (proposal): Use the upper-quartile tail: it defines a substantial long-gap stratum (latest interval ≥744.5 s) while retaining more histories and disjoint matched pairs than the upper-decile option (17 versus 16 pairs). Sample and preserve each complete three-report history; match tail and typical schedules on the earlier gap within the 30 s caliper. Hold issue time and the ten-minute target horizon fixed. The latest report is at issue (age 0), so its preceding interval measures cadence—not report age. The strongest limitation is that schedules come from 273 historical Gander–Shanwick next-report windows (208 fit the simulation prefix), while flight paths are simulated; this does not establish live performance or why any archive gap occurred. Sources: project-fixed-clock-pairing, development-273-intervals.
- Analyst retrieved project-fixed-clock-pairing, flowatc-forecast-regions, development-273-intervals, nat-monitoring.
- Analyst locked the protocol: Use endpoint horizontal error in kilometres as the primary metric: it directly answers the stated horizontal-forecast question at a fixed horizon. Energy score would be appropriate for evaluating full probabilistic trajectory forecasts, but is less direct for this endpoint contrast; signed boundary-distance error answers a different, boundary-normal question. Retain the scenario specialist’s boundary, aircraft, profile pair and weather, and the surveillance specialist’s upper-quartile tail. A second independently sampled set of complete report histories is worthwhile: only 17 disjoint matched pairs are available, so replication can assess sensitivity to which histories were sampled; it must not alter the frozen schedule definition or other design choices. No scored outcomes are supplied, so the signed interaction—(long-minus-short penalty in turning) minus the same penalty in straight—cannot yet be estimated or interpreted; positive would mean the penalty is larger for turning. Evidence supports schedule construction, not fixed-horizon real-world performance: the source has 273 development windows (208 fit the simulation prefix), while paths are simulated. Results would not establish live operational effects, explain archival gaps, or support surveillance-continuity or safety conclusions. Sensitivity check: replicate_schedule.

Flow's signed long-minus-short change was -0.083 km on the straight profile and +0.614 km on the turning profile. Their difference was +0.696 km. A positive interaction means the change was larger on the turning profile. The signed changes establish whether error increased in each individual profile.

Returned interpretation: Primary metric: horizontal error (km), the direct measure of ten-minute-ahead horizontal forecast error. In the MAIN trial, the source-heading-aligned-flow interaction is exactly +0.6963427271171863 km: the long-minus-short penalty is larger in the turning profile than in the straight profile by this amount. This is an observed contrast in four matched simulated cells, not population evidence. The independently scheduled replicate is directionally consistent (+0.6700963282156617 km), but does not broaden the population basis: both trials use one simulated profile pair and two endpoints, with only three method seeds for this flow method. These results do not establish operational calibration, live performance, or a population-level causal turn effect.

[Flight and schedule receipts](development/team/study.json) · [Grades](development/team/result.json) · [Independent numerical replay](development/team/reproduced.json)

With the precommitted alternative schedule seed, the interaction was +0.670 km. [Sensitivity receipt](development/team/replicate.json)

### Transfer · fixed

- Scenario retrieved experience-2597ff212bce6274, experience-8de61c6fd61ff200, experience-c8625087244166f0, project-fixed-clock-pairing.
- Scenario (proposal): Fixed reference uses a predeclared eligible setting and the upper quartile as its tail. Sources: experience-2597ff212bce6274.
- Surveillance retrieved nat-monitoring, opensky-altitude-fields, development-273-intervals, opensky-adsc-release.
- Surveillance (proposal): Fixed reference uses a predeclared eligible setting and the upper quartile as its tail. Sources: nat-monitoring.
- Analyst retrieved experience-c8625087244166f0, flowatc-forecast-regions, sesar-experience-library, flowatc-method.
- Memory decision: **defer** (experience-c8625087244166f0). The fixed protocol retains its predefined error metric.
- Analyst locked the protocol: Predeclared point-error control. Sensitivity check: none.

Flow's signed long-minus-short change was +1.721 km on the straight profile and +1.680 km on the turning profile. Their difference was -0.042 km. A positive interaction means the change was larger on the turning profile. The signed changes establish whether error increased in each individual profile.

Returned interpretation: Signed flow difference in gap penalties on this simulated paired comparison only.

[Flight and schedule receipts](transfer/fixed/study.json) · [Grades](transfer/fixed/result.json) · [Independent numerical replay](transfer/fixed/reproduced.json)

### Transfer · single

- Scenario retrieved bluebird-probabilistic-twin, project-fixed-clock-pairing, bluebird-fidelity, experience-2597ff212bce6274.
- Scenario (proposal): Falsifiable hypothesis: at the fixed 600-second horizon, the increase in horizontal forecast error from typical to long report gaps will be greater for the turning profile than for its matched straight profile. Use steady weather to avoid adding gust variability, and an upper-decile long-gap schedule matched on earlier gaps; the supplied design indicates 16 disjoint pairs are available. The prior protocol supports fixed-clock, paired schedule comparisons. A development experiment found turn-minus-straight penalties that varied in sign across forecasting methods, so it motivates testing rather than predicting the result. Strong limitation: all paths are simulated, and Bluebird’s London-area fidelity evidence does not establish North Atlantic forecast accuracy. Sources: project-fixed-clock-pairing, bluebird-probabilistic-twin, experience-2597ff212bce6274.
- Surveillance retrieved project-fixed-clock-pairing, development-273-intervals, opensky-position-clock, opensky-adsc-release.
- Surveillance (proposal): Sample complete three-report histories from the 273 recorded development windows, defining the long-gap stratum by a latest inter-report interval at or above the upper-quartile threshold (744.5 s, including ties). Match typical histories on the earlier interval within 30 s, and pair schedules across the turning and straight simulated paths at the fixed 600 s forecast horizon. Upper quartile retains more disjoint matched pairs (17 versus 16 for the upper decile) and more tail histories, while still contrasting with typical latest gaps; it is less dependent on an extreme, smaller tail. Keep latest-report age at issue fixed at zero: the treatment is the interval between reports, not report age. The histories are a retrospective development sample, not proof of transfer representativeness or evidence about live reporting failures; an archive gap alone does not establish a fault. Sources: project-fixed-clock-pairing, development-273-intervals.
- Analyst retrieved project-fixed-clock-pairing, experience-2597ff212bce6274, experience-8de61c6fd61ff200, flowatc-forecast-regions.
- Memory decision: **apply** (experience-2597ff212bce6274). Its development results show turn-minus-straight penalties changing sign across forecasting methods, supporting a test without presuming the transfer interaction’s direction. Those reused-endpoint development values are not transfer outcomes.
- Analyst locked the protocol: Freeze the scenario owner’s E1, steady-weather, 405km_460kt selection and the surveillance owner’s upper-quartile tail definition. Use energy score as the single primary metric: it evaluates probabilistic forecasts as distributions, in distance units, rather than only point predictions. Keep the issue time, zero latest-report age, three-report count and 600-second horizon fixed; compare matched long versus typical histories across turning and straight profiles. A second independently sampled set of report histories is worthwhile: the available disjoint matched-pair counts are only 17 for the upper quartile, and another independent schedule sample can probe sensitivity to which histories were drawn. Do not treat repeated histories as new flight paths. The signed interaction is (long-minus-typical energy-score penalty in turning) minus the same penalty in straight; positive means the penalty is larger when turning. No transfer outcomes are supplied, so its observed sign or magnitude cannot be reported. Evidence supports the fixed-clock paired design and probabilistic scoring, but the simulated North Atlantic endpoints do not establish live accuracy or transfer fidelity; retrospective report histories do not establish reporting faults or representativeness. Sensitivity check: replicate_schedule.

Flow's signed long-minus-short change was +1.070 km on the straight profile and +1.894 km on the turning profile. Their difference was +0.823 km. A positive interaction means the change was larger on the turning profile. The signed changes establish whether error increased in each individual profile.

Returned interpretation: In the MAIN trial, the primary energy-score interaction for source_heading_aligned_flow is exactly +0.8233026680343773 km: the long-minus-short penalty was larger on the turning profile. This is an observed difference in four matched simulated cells, not population evidence. The replicate is directionally consistent for this method (+0.8419299809228723 km), but methods disagree: constant velocity is slightly negative and residual resampling is positive. These results do not establish population calibration, live performance, or an operational causal turn effect.

[Flight and schedule receipts](transfer/single/study.json) · [Grades](transfer/single/result.json) · [Independent numerical replay](transfer/single/reproduced.json)

With the precommitted alternative schedule seed, the interaction was +0.842 km. [Sensitivity receipt](transfer/single/replicate.json)

### Transfer · team

- Scenario retrieved bluebird-fidelity, project-fixed-clock-pairing, opensky-adsc-release, bluebird-probabilistic-twin.
- Scenario (proposal): Falsifiable hypothesis: under the same issue time, target horizon, aircraft and steady-weather setting, the longer-gap schedule will increase ten-minute-ahead horizontal forecast error more for the turning profile than for its matched straight profile. Compare paired simulated paths using the fixed-clock cadence design; steady weather helps isolate the reporting-gap and profile contrast. The supplied schedule screen supports a matched tail-versus-typical comparison, though the more extreme tail has fewer disjoint pairs. Bluebird’s North Atlantic replays are simulated: this tests that simulation use case, not real-flight accuracy or operational outcomes. Sources: project-fixed-clock-pairing, bluebird-probabilistic-twin, bluebird-fidelity.
- Surveillance retrieved project-fixed-clock-pairing, opensky-adsc-release, development-273-intervals, bluebird-probabilistic-twin.
- Surveillance (proposal): Use the upper-quartile latest inter-report gap as the long-gap stratum, paired to typical histories with the earlier gap matched within 30 seconds. It retains more disjoint pairs (17 versus 16 for the upper decile), while still contrasting long intervals with typical ones. Keep issue time and the ten-minute forecast horizon fixed; report interval is the time between reports, not report age at issue. The strongest limitation is that recorded timestamps provide schedules, but the paired flight paths and outcomes are simulated, so this cannot establish operational forecasting performance. An archive gap alone is not evidence of a surveillance fault. Sources: project-fixed-clock-pairing, opensky-adsc-release, bluebird-probabilistic-twin.
- Analyst retrieved experience-2597ff212bce6274, experience-8de61c6fd61ff200, project-fixed-clock-pairing, flowatc-forecast-regions.
- Memory decision: **challenge** (experience-2597ff212bce6274). The two development receipts show materially different turn-minus-straight horizontal-error interactions, including opposite signs for some forecasters. They reuse simulated endpoints and cannot establish transfer outcomes, so they motivate caution and independent schedule replication rather than selecting the metric or predicting the result.
- Analyst locked the protocol: Horizontal error directly matches the question about ten-minute-ahead horizontal forecasting and yields a readily interpretable signed interaction. Energy score would assess the full predictive distribution, but is less direct for this specified point-error question. Keep the owners’ scenario and upper-quartile choice intact. A second independently sampled set of report histories is worthwhile as a prespecified robustness check: there are only 17 available disjoint matched pairs, and resampling schedules on reused simulated endpoints does not provide independent endpoint evidence. Report simulated results as evidence about this replay use case, not operational accuracy; recorded timestamps provide schedules, not proof of continuous surveillance. Sensitivity check: replicate_schedule.

Flow's signed long-minus-short change was +1.727 km on the straight profile and +1.683 km on the turning profile. Their difference was -0.044 km. A positive interaction means the change was larger on the turning profile. The signed changes establish whether error increased in each individual profile.

Returned interpretation: In the MAIN trial, the primary source-heading-aligned-flow horizontal-error interaction was −0.04408945754842675 km: the long-minus-short reporting-gap penalty was about 0.044 km smaller on the turning profile than on the straight profile. This is an observed contrast in four matched simulated cells, based on one simulated profile pair and two endpoints—not population evidence or live validation. The independent schedule replicate was a sensitivity check and showed the same negative direction (−0.03955658049479216 km); it does not establish a population-level operational causal effect.

[Flight and schedule receipts](transfer/team/study.json) · [Grades](transfer/team/result.json) · [Independent numerical replay](transfer/team/reproduced.json)

With the precommitted alternative schedule seed, the interaction was -0.040 km. [Sensitivity receipt](transfer/team/replicate.json)

