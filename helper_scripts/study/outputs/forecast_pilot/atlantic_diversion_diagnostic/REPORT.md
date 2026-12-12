# Diversion coverage on the archived Bluebird crossings

The [registered assumptions and coordinates](protocol.json) specify nine illustrative sites in eastern Canada, Iceland, Ireland, Bermuda and the Azores. Each is assumed continuously available. Diversion travel is direct on the WGS84 ellipsoid at a constant 420 kt in still air. The 120-minute primary limit gives a radius of 840 nautical miles. The archived Bluebird flights retain their original steady and gust conditions. Aircraft-specific authorization, fuel, weather, runway conditions and diversion performance were outside this diagnostic.

| Time limit | Whole tracks covered, Gander–Shanwick | Whole tracks covered, New York Oceanic East–Santa Maria |
|---|---:|---:|
| 90 minutes | 0/64 | 0/64 |
| 120, 150 and 180 minutes, each | 64/64 | 64/64 |

Each track spans 35 simulated minutes; aircraft and profiles recur across wind settings. At 90 minutes the maximum observed excess was 22.14 and 29.61 minutes respectively. The southern boundary had 24/64 endpoints outside at +10 minutes with five-minute reports. Constant velocity, empirical residuals and conditional flow respectively put 37.5%, 37.2% and 37.2% of their generated endpoints outside. Aggregate agreement does not establish calibration flight by flight.

**Between reports.** Distance to the nearest site changes by at most distance travelled (triangle inequality). Along a shortest geodesic between two simulator states, some segment endpoint is within half the segment length. Hence the larger of the two endpoint distances to the nearest site plus half the segment length bounds the distance everywhere between them. A bound within the limit certifies coverage; an observed outside state proves an excursion. Other cases would be unresolved. None of the 128 tracks was unresolved at these limits. This check concerns the archived crossing segments rather than an entire origin-to-destination flight.

Run `python scripts/score_diversion_reach.py` from the study directory for [all results](results.json). The calculation checks both source archive hashes and independently reconstructs simulator target coordinates. Run `python tests/test_diversion_reach.py` for the known-distance, nearest-site-switch and tangency fixtures.

[OurAirports data](https://ourairports.com/data/) · [U.S. extended-operations alternate requirements](https://www.ecfr.gov/current/title-14/chapter-I/subchapter-G/part-121/subpart-U/section-121.624)

## Post-hoc single-airport outages

At 120 minutes and 420 kt, remove one candidate for each run and keep the track fixed. Removing Keflavík left 32 of the 64 Gander–Shanwick tracks outside coverage at least once (largest observed excess 0.86 minutes). Removing St. John’s or Lajes affected 16 of the 64 southern tracks apiece (2.67 and 2.09 minutes respectively). Removing any one of the six other sites left every track covered. All classifications were resolved. These outages are hypothetical. [Both boundaries for all nine outages](single_outages.json)
