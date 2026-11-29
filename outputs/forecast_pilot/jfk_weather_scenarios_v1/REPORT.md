# JFK approach and initial-climb weather scenarios

Bluebird 0.4.0 ran three aircraft concurrently. Two descended along the recorded northeast and southeast JFK approach centerlines. A third began airborne at approximately 600 ft pressure altitude and climbed on an outbound path derived from seven development-day JFK tracks. The outbound route starts at the third median observed position and extends its final direction by 7 km. Each run lasted 120 seconds. The two approaches descended about 579 m and 518 m, and the departing aircraft climbed about 914 m in the deterministic controls.

## Weather inputs

All runs use the Bluebird wind and forecast fields. The steady-wind control uses an 8 m/s eastward and 3 m/s southward wind. The shear condition adds 4 m/s eastward and 3 m/s northward per kilometre of pressure altitude, capped at 1.5 km. The gust condition adds random velocity perturbations to that same shear field. Across 12 seeds, the three weather settings give 36 scenario runs with 108 aircraft trajectories. Initial position, route, speed and planned vertical rate are identical for the three settings at each seed. [Scenario configuration and outbound geometry](../../../docs/jfk_weather_scenarios.json)

Each aircraft has an independent three-component gust sequence. Components are east, north and up. In the gust condition the stationary standard deviations are 2, 2 and 1 m/s, with six seconds of correlation time. A zero-mean Gaussian first-order autoregression updates every two seconds, with coefficient `exp(-2/6)` and innovation standard deviation equal to the stationary standard deviation times `sqrt(1 - exp(-4/6))`. These are fixed sensitivity settings rather than severity estimates. The horizontal gust enters the Bluebird wind calculation. The vertical gust is integrated into position as a kinematic velocity perturbation. Two-second inputs are held constant over two one-second aircraft integrations. The simplified filter and position response are distinct from the validated aircraft response that a flight dynamics model would require. [NASA reference on Dryden verification](https://ntrs.nasa.gov/api/citations/20190000875/downloads/20190000875.pdf?attachment=true)

At 60 seconds the Bluebird predictor extrapolates from the current simulated state, with its own route, commanded vertical profile and mean wind field. The prediction excludes future gust innovations. It is compared against the realized state at 90 seconds. Steady and shear controls reproduce the simulator's endpoint to numerical precision because the forecast and simulation share the same deterministic dynamics.

## Results

The first two metric columns are paired shifts at simulation time 90 seconds from runs with identical starting states. The last column shows median forecast error at +30 seconds after the 60-second cutoff. Values summarize the 12 seeds. The same forecast model supplies the deterministic and gust comparisons.

| Aircraft | Shear vs steady, horizontal shift | Gust vs shear, horizontal shift | With gusts, +30 s horizontal / absolute vertical forecast error |
| --- | ---: | ---: | ---: |
| Northeast approach | 393.9 m | 59.5 m | 29.0 / 10.7 m |
| Southeast approach | 158.8 m | 46.8 m | 13.1 / 11.1 m |
| Initial climb | 54.2 m | 26.2 m | 20.8 / 14.0 m |

The shifts and errors reflect the configured weather stress cases. The forecasts here use Bluebird's mean-wind predictor. FlowATC remains the forecasting research anchor and the [recorded-flight evaluation](../jfk_corridor_twin_v1/REPORT.md) measures the separate learned forecaster.

## Fidelity and reproduction

Bluebird's native model targets en-route airspace. This JFK extension models airborne descent and early climb. Runway roll, rotation, touchdown, aerodynamic loads, wake vortices, weather-conditioned learned inference and air traffic controller responses were outside this implementation. Routes are based on recorded geometry. Wind and gust amplitudes are synthetic. Airport station archives can verify surface conditions, while validating in-flight turbulence response requires independent flight-level observations and a flight dynamics model. [Bluebird airspace scope](https://docs.projectbluebird.ai/atc/airspace/) · [NOAA airport observations](https://www.ncei.noaa.gov/products/land-based-station/local-climatological-data)

Install `requirements-bluebird.txt` and run this from the repository root. The archive stores projected east, north and pressure altitude in metres at two-second intervals in seed, time, aircraft and coordinate order. Each forecast array is indexed by seed, aircraft and coordinate.

```sh
python scripts/run_jfk_weather_scenarios.py --out /tmp/jfk-weather-check
```

[Full metrics](weather_results.json) · [Simulated tracks and forecasts](weather_trajectories.npz)
