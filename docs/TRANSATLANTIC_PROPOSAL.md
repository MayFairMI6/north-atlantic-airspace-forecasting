# Probabilistic aircraft forecasting across North Atlantic airspace boundaries

Aircraft position reports can arrive several minutes apart over the North Atlantic. An offline airspace twin can show where an aircraft might be between reports, but its prediction regions are useful only if their coverage and size remain meaningful when the forecast moves to a different boundary. **Can a conditional flow model trained at Gander–Shanwick transfer to another oceanic boundary and improve on constant velocity and historical-error resampling without local retuning?**

FlowATC is the primary paper. It uses conditional flow matching to generate future aircraft trajectories from irregularly sampled observations. The Atlantic study adapts this idea to a smaller model that learns a horizontal correction to a constant-velocity forecast from three timestamped positions. The model expresses the correction along and across the aircraft’s latest observed heading and generates 32 possible positions at a requested elapsed time. The empirical comparator resamples historical forecast errors in the same heading frame and scales them to the requested time. Two-report constant velocity uses the latest two positions as a deterministic baseline. [FlowATC](https://arxiv.org/abs/2609.16528) · [Transfer method](../outputs/forecast_pilot/oceanic_transfer_v1/REPORT.md)

## Evidence from the 2025 transfer test

The frozen comparison used **1,286 windows across 74 days** at the Santa Maria–Shanwick boundary from January 16 through April 23, 2025, UTC. Fit and calibration used Gander–Shanwick data. All methods were scored on the same windows at the time of the next recorded position, supplied retrospectively as the forecast query. The dataset can therefore measure position error at those times. Shanwick is common to both boundaries, and some aircraft identifiers can recur across dates. [OpenSky satellite-report archive](https://doi.org/10.5281/zenodo.15272131) · [Frozen protocol](../outputs/forecast_pilot/oceanic_confirmation_2025/protocol.json)

| Forecast | Mean horizontal position error | Energy score | Region coverage | Mean region area |
| --- | ---: | ---: | ---: | ---: |
| Two-report constant velocity | 5.62 km | 5.62 km | 95.9% | 1,845 km² |
| Transferred residual resampling | **5.35 km** | **4.30 km** | 95.2% | **1,498 km²** |
| Transferred heading-aligned flow | 7.08 km | 5.56 km | 94.6% | 1,832 km² |

**Revised claim.** On this boundary and date block, residual resampling transferred more effectively than the tested flow adaptation. Compared with resampling, flow had 1.73 km higher mean position error and a 1.26 km higher energy score. The paired date-bootstrap 95% intervals were 1.51–1.95 km and 1.09–1.42 km, respectively. All three source-calibrated regions exceeded the nominal 80% coverage level. Resampling used the smallest area, so coverage and area should be read together. The result concerns the compact Atlantic adaptation and its matched comparators. [2025 benchmark report](../outputs/forecast_pilot/oceanic_confirmation_2025/REPORT.md) · [Data and artifact checksums](../outputs/forecast_pilot/oceanic_confirmation_2025/source_manifest.json)

The same archive supplied 900 geometric crossing brackets with a median width of 9.6 minutes. Each bracket runs from the last report on the origin side to the first on the other side. Crossing-time comparisons use the range of errors consistent with those observations. Verification of controller handoffs would require independent records of the transfers. [Crossing-time audit](../outputs/forecast_pilot/oceanic_confirmation_2025/cohort.json)

## Bluebird’s role in the twin

Bluebird runs the simulated airspace. The completed Gander–Shanwick checks propagated four concurrent aircraft in both directions through adjacent sectors in six scripted runs. These runs verified the shared boundary and clock and measured sensitivity to configured gusts. The eastern Atlantic pilot also used Bluebird’s mean-wind predictor as a comparator on recorded JFK–Heathrow tracks. The 2025 transfer scores use recorded OpenSky positions. The replay can show forecast regions against the six North Atlantic oceanic control areas, with distinct layers for delegated air traffic service and territorial sovereignty. [Bluebird simulator](https://github.com/project-bluebird/BluebirdATC) · [Airspace and simulation checks](../outputs/forecast_pilot/nat_boundaries_v1/REPORT.md) · [Eastern Atlantic pilot](../outputs/forecast_pilot/atlantic_crossings_v1/REPORT.md)

## Independent-boundary feasibility

The archive screen covered New York Oceanic East–Santa Maria and Reykjavik–Bodø at +5, +10 and +15 minutes. Neither shared a source authority. The best-supported case was +10 minutes at New York Oceanic East–Santa Maria, with 10 usable windows against the frozen minimum of 50. The independent fixed-horizon comparison remains a follow-up for denser position data. Once a cohort qualifies, compare the three frozen methods on the same windows and report position error, energy score, and coverage alongside region area. Continue to use intervals for geometric crossing times. [Independent-boundary screen](../outputs/forecast_pilot/oceanic_independent_fixed_horizon_v1/REPORT.md)

Bluebird can probe sensitivity to wider report gaps and controlled wind disturbances. Unity can provide a three-dimensional replay of timestamped Bluebird aircraft states and forecast regions, so the same scenario can be viewed from different altitudes and angles. Recorded observations remain the basis for real-world forecast scores.
