# North Atlantic authority boundaries and irregular-report forecasting

[FlowATC](https://arxiv.org/abs/2609.16528) remains the methodological anchor. It learns distributions over aircraft futures using conditional flow matching and handles irregularly sampled observations. This extension uses a compact FlowATC-inspired residual model, three timestamped observations and one requested forecast time per trajectory. The new question is whether that distribution adds value in oceanic surveillance, where reports can be many minutes apart.

## Airspace and territorial map layers

The map includes the six oceanic flight information region outlines associated with North Atlantic high-level airspace, the adjacent Nuuk region, the Shannon and Brest delegated transition areas, and separate land, internal-water and territorial-sea layers. The primary layer describes published lateral flight information regions. Its high-level overlay applies flight levels 285–420, the stated eastern transition exemptions and the New York Oceanic East definition north of 27°N. The New York outline comes from the September 7, 2023 Federal Aviation Administration archive. The overlay also applies that archive's Bermuda-area exclusion below or at flight level 500. The published Santa Maria arc was reconstructed geodesically using the Portuguese airspace publication. [ICAO regional air navigation plan, Table ATM I-1](https://www.icao.int/EURNAT/EUR%20and%20NAT%20Documents/NAT%20Documents/_eANP%20NAT%20Doc9634/Doc9634%20NAT%20eANP%20Vol%20I.pdf) · [FAA September 2023 archive](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription_2023-09-07/) · [Portuguese airspace publication](https://ais.nav.pt/wp-content/uploads/AIS_Files/AIP_AIRAC_002_2024/LP_Amdt_A_2024_002_en.pdf)

The source dates are in the [versioned configuration](../../../docs/nat_boundary_sources.json). This is a composite research overlay. Eastern transition geometry was checked against the September 2023 UK publication. The Shannon upper information region remains an indicative context layer sourced from the companion eastern pilot. The older UK publication used in that pilot predates the April 2023 Civil Aviation Authority correction to the published Shanwick definitions. The layer set does not establish every delegation for every effective date or replace official aeronautical data. Geographic control and sovereignty are independent. Marine Regions version 4 waters and Natural Earth 1:10 million land are independent cartographic inputs. The territorial map is simplified for display, while reference-point checks use the unsimplified geometries. [UK correction notice](https://www.aurora.nats.co.uk/htmlAIP/Publications/2023-04-06/html/eAIC/EG-eAIC-2023-023-W-en-GB.html) · [Territorial seas](https://doi.org/10.14284/633) · [Internal waters](https://doi.org/10.14284/631) · [Natural Earth](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-countries/)

The two scored origin areas meet at **30°W between 45°N and 61°N**. The study retains the interior latitude range 46–60°N to stay clear of the ends of the shared boundary. GeoJSON checks cover representative points in all six regions, the Bermuda exclusion and the separate territorial layer. A second check verifies every held-out origin against the correct oceanic geometry. [Geometry audit](geometry_audit.json)

## Crossing-time intervals at 30°W

Use real 2023 OpenSky Automatic Dependent Surveillance–Contract basic position reports. Airframe identifiers link successive reports within a session. Exact time duplicates are merged, conflicting coordinates at the same time are excluded, and a break occurs if a report gap exceeds 30 minutes or implies an implausible average speed. Forecast at the first qualifying three-report prefix on one side within 180 kilometres of the boundary while moving toward it. The last pre-boundary and first post-boundary reports bracket the crossing if both are observed within 45 minutes of issue. A forecast uses the actual prefix time gaps. The bracket uses future observations only for evaluation. [OpenSky public archive](https://doi.org/10.5281/zenodo.10041840) · [Crossing protocol and scores](results.json)

| Split by issue date in 2023 UTC | Triggered windows | Bracketed crossings |
| --- | ---: | ---: |
| Development, before August 17 | 396 | 248 |
| Calibration, August 17 to September 13 | 130 | 69 |
| Held out, September 14 onward | 527 | 433 |

The held-out crossings include **365 Gander-to-Shanwick** and **68 Shanwick-to-Gander**. The median bracket width is **11.97 minutes**, with the 10th and 90th percentiles at 5.52 and 20.10 minutes. The other 94 triggers lack a verified crossing inside 45 minutes and remain unscored for crossing time. Date splits purge windows overlapping the boundaries. Airframes can recur on later dates, and 103 appear in both development and held-out trigger groups. Airport pairs were unavailable in this archive.

Two-report constant velocity and a three-report velocity fit each put **431 of 433** predictions inside the measured brackets. To compare their unknown absolute errors, compute the minimum and maximum of the paired difference over each allowed crossing interval. Check the interval endpoints and either prediction inside the interval. Averaging those extrema gives a permissible three-minus-two absolute error difference of **−2.57 to +2.54 seconds**. The two-report method necessarily wins one crossing and the three-report method wins one. The remaining 431 are tied or ambiguous. This bounds the comparison without assigning unobserved timestamps. The crossing is a geometric event and the archive contains no independent record of actual controller handover time.

## Forecast position at the next recorded time

The next contest uses the first subsequent report in the same screened session, including reports on either side of the boundary. This supplies a measured position for scoring. Each model is asked for a forecast at the elapsed time of that report, which is supplied as the query in this retrospective test. Model features include only the three preceding positions and their timestamps, initial side and the requested horizon. The benchmark does not require the model to forecast when the next report will arrive. The local metric approximation is common to the observed and predicted positions.

The flow and linear residual models use the same historical features and three-report constant-velocity reference. Conditional flow matching learns a two-dimensional endpoint residual from Gaussian noise. The compact model uses 900 updates, three training seeds and 32 draws per forecast. Pooled calibration data set a radius for each method and seed with an 80% nominal coverage target. Train, calibration and test report-position counts are 273, 73 and 455. The held-out median query horizon is about **10 minutes**. [Forecast protocol and scores](report_forecast_results.json)

| Method | Mean horizontal error, all | Gander origin, 383 | Shanwick origin, 72 | Energy score | Region coverage / area |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two-report constant velocity | **10.20 km** | **9.88 km** | 11.94 km | 10.20 km | 88.6% / 1,845 km² |
| Three-report constant velocity | 11.12 km | 10.46 km | 14.65 km | 11.12 km | 91.0% / 2,444 km² |
| Linear residual | 11.81 km | 12.29 km | 9.25 km | 11.81 km | 84.8% / 1,006 km² |
| Flow residual | 11.14 km | 11.72 km | **8.03 km** | **8.58 km** | 82.4% / **776 km²** |

Lower energy score is better. It rewards mass near the observed location and accounts for the spread across draws. The flow model had the lowest energy score and the smallest calibrated disk. The disk contained fewer observations than the wider constant-velocity disks while exceeding its nominal 80% coverage. The strongest deterministic forecaster had 0.93 km lower mean point error pooled over the two authorities. A paired source-day resampling interval for flow minus two-report constant velocity was −0.27 to +2.27 km on point error and −2.70 to −0.49 km on energy score. The side-specific differences are descriptive. Authority is associated with direction and reporting patterns, so the split cannot isolate an authority effect.

The [Santa Maria–Shanwick transfer study](../oceanic_transfer_v1/REPORT.md) adds a probabilistic residual-resampling comparator to these same Gander–Shanwick windows. Its energy-score point estimate was lower than flow's, with a paired interval that included zero.

## Bluebird geometric crossing check

Two adjacent simulation sectors share a clipped part of the published 30°W boundary at cruise levels. Bluebird propagated four concurrent aircraft during each of six 15-minute simulations, two in each direction. Steady synthetic wind was active in every run. Paired gusts changed the geometric crossing time by a median absolute **0.34 seconds** under the chosen disturbance. These scripted simulations verify the boundary and the shared simulator clock. They do not supply the forecast labels above. [Simulation settings and results](bluebird_border_checks.json)

## Reproduction

Run the first two commands from the project root in the PyTorch and pyproj environment. Use the Bluebird environment for simulation. Research geometry additionally uses PyShp 2.3.1. The public OpenSky input is `adsc_decoded.txt` from the archive linked above. The GIS source manifest gives the public data providers. The full Marine Regions and Natural Earth downloads stay outside Git. Through the Marine Regions web feature service, request layers `eez_12nm` and `eez_internal_waters` in longitude/latitude with `BBOX(the_geom,-83,17,32,82)`. Save those files and the Natural Earth ZIP in one source directory.

```sh
python scripts/audit_gander_shanwick_crossings.py <decoded-text> outputs/forecast_pilot/nat_boundaries_v1
python scripts/run_oceanic_report_forecasts.py outputs/forecast_pilot/nat_boundaries_v1
python scripts/simulate_gander_shanwick.py outputs/forecast_pilot/nat_boundaries_v1
python scripts/build_nat_boundary_layers.py --airspace <faa-arb-zip> --territory-sources <territory-directory> --map-out <gis-output-directory> --audit-out outputs/forecast_pilot/nat_boundaries_v1/geometry_audit.json --held-out-positions outputs/forecast_pilot/nat_boundaries_v1/held_out_positions.npz
```
