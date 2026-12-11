# Scenario selection using ordered aviation maps

The study scored 96 decisions on 12 simulated Bluebird profiles, with two independent proposal rounds per profile. The analyst used `gpt-6-luna` and all consultations used `gpt-6-luna`. Lower loss means a selected pair's mean signed gap-by-turn interaction was closer to the full eight-scenario panel mean.

The random comparator selects one steady and one gust scenario uniformly. Its exact expected loss was 0.16334 km, averaging all 16 cross-wind pairs within each profile before pooling profiles.

## Conditions

| Policy | Specialist evidence | Mean loss, km | Both winds | Consulted | Changed selection | Grounded claims | Mean time, s | Mean cost, USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Mandatory | Ordered maps | 0.01359 | 22/24 | 24/24 | 13/24 | 58/66 | 10.73 | $0.002792 |
| Mandatory | Numeric | 0.01303 | 17/24 | 24/24 | 18/24 | 67/69 | 11.22 | $0.001247 |
| Adaptive | Ordered maps | 0.01504 | 20/24 | 24/24 | 10/24 | 52/66 | 11.11 | $0.002903 |
| Adaptive | Numeric | 0.01436 | 23/24 | 24/24 | 7/24 | 65/68 | 11.01 | $0.001305 |

Each decision includes its own recorded model time and estimated cost plus one quarter of the shared proposal time and estimated cost. These are sums of SDK turn durations. The table's coverage and consultation denominators count decisions. Grounded claims use the canonical frame geometry.

## Paired differences by profile

| Profile | Adaptive − mandatory, km | Ordered maps − numeric, km | Policy × modality, km | Random expected loss, km |
|---|---:|---:|---:|---:|
| gander_01 | 0.00729 | -0.00696 | 0.01392 | 0.18263 |
| gander_02 | 0.00880 | -0.00091 | 0.00181 | 0.18162 |
| gander_03 | -0.00234 | 0.00165 | -0.00531 | 0.17183 |
| gander_04 | 0.00137 | -0.00137 | 0.00275 | 0.18503 |
| gander_05 | -0.00085 | -0.00085 | 0.00170 | 0.17756 |
| gander_06 | -0.00016 | -0.00146 | -0.00628 | 0.16397 |
| santa_maria_01 | -0.00285 | 0.00034 | -0.00299 | 0.15449 |
| santa_maria_02 | 0.00009 | 0.00734 | -0.01481 | 0.13753 |
| santa_maria_03 | 0.00582 | 0.00013 | 0.00027 | 0.14372 |
| santa_maria_04 | -0.00214 | -0.00128 | -0.00358 | 0.14621 |
| santa_maria_05 | 0.00239 | 0.00239 | 0.01432 | 0.16733 |
| santa_maria_06 | -0.00068 | 0.00836 | -0.00042 | 0.14813 |

The policy and evidence differences each average over the other factor. The interaction subtracts the mandatory map-versus-numeric difference from the adaptive map-versus-numeric difference. The profile table averages both rounds before any paired comparison. Individual decisions, consultation exchanges, alternative wind coverage, boundary splits and exact sign tests are in `results.json`.

The completed study used 336 provider requests. Total estimated cost was $0.197926. Findings apply to the simulated profiles and two boundaries studied.
