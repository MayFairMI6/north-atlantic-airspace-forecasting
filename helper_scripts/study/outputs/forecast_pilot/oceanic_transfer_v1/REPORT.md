# Transfer across North Atlantic authority boundaries

This extension tests whether the FlowATC-inspired irregular-report model from Gander–Shanwick transfers to a second boundary. It adds a probabilistic benchmark that forms a distribution around two-report constant velocity by sampling observed development residuals. [FlowATC](https://arxiv.org/abs/2609.16528) · [Earlier Gander–Shanwick results](../nat_boundaries_v1/REPORT.md)

## Selection and observation limits

The decoded [OpenSky satellite release v1.4](https://doi.org/10.5281/zenodo.14659997) matches its published checksum. The published research outlines were checked on both sides of five straight boundary segments. The 2024-only screen found no pair with enough development observations. Extending the development window back to July 2023 left the July–August 2024 calibration and September–December 2024 test blocks fixed. The screening floors were 80 positions on 10 days in development, 25 on five days in calibration and 50 on five days in testing. The floors screen for feasible model fitting and comparison. They are not a power calculation. Among pairs passing development and calibration, the selection favors an authority pair wholly distinct from Gander–Shanwick, then ranks by development count before applying the held-out count gate. [2024-only screen](coverage_2024_only.json) · [Final screen and hashes](coverage.json)

| Candidate boundary | Development | Calibration | Held out |
| --- | ---: | ---: | ---: |
| New York Oceanic–Santa Maria | 18 | 2 | 9 |
| New York Oceanic–Gander | 2 | 0 | 2 |
| **Santa Maria–Shanwick** | **309** | **25** | **56** |
| Shanwick–Reykjavik | 47 | 1 | 6 |
| Santa Maria–Gander | 12 | 1 | 12 |

Santa Maria–Shanwick crosses **45°N between 29°W and 14°W** in the evaluated segment. It shares Shanwick with the original pair and introduces Santa Maria and a differently oriented boundary. The 56 position cases cover 31 held-out dates, with 21 starting in Santa Maria and 35 in Shanwick. Some airframes recur across time, including 38 across the development and held-out trigger cohorts. The evaluation does not isolate an authority effect or establish transfer to entirely unseen airframes. [Regional airspace plan](https://www.icao.int/sites/default/files/EURNAT/Documents/EUR%20and%20Nat%20Docs/NAT%20Documents/_eANP%20NAT%20Doc9634/Doc9634-NAT-eANP-Vol-I.pdf) · [Crossing and coverage details](crossing_results.json)

Forecast issue uses the first qualifying three-report prefix within 180 km of the boundary on a single side, moving monotonically toward it. Each report is inside the assigned polygon and between 28,500 and 42,000 feet pressure altitude. A third-area observation, a gap above 30 minutes, or a segment speed outside 110–380 m/s separates sessions. Forecasts receive the elapsed time to the next measured report as a retrospective query. The median held-out query was 12.31 minutes. After that query the requested object is the position, so no result measures the ability to forecast the reporting clock itself.

Of 102 held-out triggers, 38 had reports bracketing a geometric crossing within 45 minutes. Their median bracket width was 14.36 minutes. Two- and three-report constant velocity landed within 37 and 35 brackets, respectively. Bounds on the mean error difference still span zero. The observations do not supply exact crossing times or controller transfers.

## What transferred

The point baselines fit velocity to two or three past reports. The empirical ensemble resamples 32 two-report residual velocities from development in the aircraft-heading frame, then converts the samples back to displacements at the requested horizon. The flow model uses the previous three-report residual formulation with three seeds and 32 draws. Both local methods fit and calibrate on Santa Maria–Shanwick. Both transferred methods fit and calibrate only on Gander–Shanwick, using no Santa Maria–Shanwick labels or tuning. The primary flow coordinates place the first axis normal to the boundary. All methods are scored on the same 56 held-out windows. Pooled calibration targets 80% disk coverage.

| Method | Mean position error | Energy score | Coverage | Disk area |
| --- | ---: | ---: | ---: | ---: |
| Two-report constant velocity | 11.77 km | 11.77 km | 82.1% | 1,291 km² |
| Three-report constant velocity | 15.17 km | 15.17 km | 80.4% | 1,696 km² |
| Local residual resampling | 12.26 km | 9.50 km | 80.4% | 1,209 km² |
| Local flow | 12.50 km | 9.67 km | 79.8% | 1,058 km² |
| **Transferred residual resampling** | **11.72 km** | **8.53 km** | 87.5% | 1,498 km² |
| Transferred flow | 42.69 km | 37.06 km | 37.5% | 776 km² |

Transferred residual resampling led on energy score. Compared with it, primary transferred flow had a 28.53 km higher energy score, with a 17.95–38.37 km paired date-bootstrap interval. The small test cohort and the joint change in geography, dates and observation schedules limit causal interpretation. On the original 455 Gander–Shanwick windows, adding the stochastic comparator narrowed the earlier conclusion. Residual resampling also had a lower energy point estimate than flow, 7.80 versus 8.58 km. The paired interval for flow minus resampling was −0.42 to +2.08 km. Flow used a smaller calibrated region and covered fewer observations. [New pair results](transfer_results.json) · [Original pair with the stronger baseline](reference_check.json)

A retrospective representation check froze all training and calibration in the original pair while changing the coordinate recipe. Using common east and north axes reduced the transferred flow error to 15.98 km. Aligning each window to its observed heading and zeroing the boundary-side feature reduced it further to 13.04 km, with energy 9.90 km and coverage 86.9%. These checks reused the test dates. The original miss is sensitive to representation, and the heading variant still trails residual resampling on energy. A fresh 2025 block would let that revised comparison be evaluated without reusing the diagnostic windows. [Representation check](representation_check.json)

## Reproduce

The forecast command uses the existing PyTorch environment. Use the GIS-enabled Bluebird environment to build the candidate cohorts. `adsc_decoded.txt` must come from the checksum-verified v1.4 release. The GeoJSON is generated as described in the [North Atlantic layer report](../nat_boundaries_v1/REPORT.md). Run the cohort command with `--start 2024-01-01` into a different output folder to reproduce the initial screen.

```sh
python scripts/audit_oceanic_transfer_coverage.py <decoded-text> <control-areas-geojson> outputs/forecast_pilot/oceanic_transfer_v1
python scripts/run_oceanic_transfer.py outputs/forecast_pilot/nat_boundaries_v1 outputs/forecast_pilot/oceanic_transfer_v1
```
