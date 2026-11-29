# Eastern Atlantic trajectory and crossing-time forecasts

This pilot asks whether recent surveillance positions and archived wind improve forecasts for JFK–Heathrow flights near 11°W. [FlowATC](https://arxiv.org/abs/2609.16528) anchors the learned method. Bluebird supplies a separate mean-wind forecasting benchmark and a simulator for concurrent traffic. The 11°W meridian is a research reference line offshore west of Ireland. It has no air traffic control handover meaning in this study.

## Recorded cohort and matched protocol

| Split | Eastbound | Westbound | Source dates | Purpose |
| --- | ---: | ---: | ---: | --- |
| Development | 127 | 119 | 36 | Fit both flow models |
| Calibration | 45 | 40 | 12 | Fit one 80% disk radius per method, seed and horizon |
| September holdout | 20 | 23 | 6 | Score all frozen configurations on identical flights |

The source is the 2022 [EUROCONTROL and OpenSky trajectory release](https://doi.org/10.4121/8cb8484b-dbe7-4750-8b87-a5b1dbc621b4.v2). The original six-date spot check identified an eastern Atlantic coverage block and no reports from these flights in the central 50°W–30°W band. The pilot uses the first eligible timestamp after a flight crosses the line 0.33° upstream of 11°W. The cutoff uses the route direction, a 50-second measured prefix, and an interpolation-gap limit of 10 seconds. The 11°W reference was selected after a development feasibility check found insufficient continuous windows near 14°W. Separate 10-second motion checks reject implausible position jumps in the prefix and scoring window. Eligible cutoffs are reserved before assessing completeness of the next 180 seconds. One flight contributes at most one window. Splits are disjoint by flight ID and in full UTC observation and evaluation windows.

Each flow arm sees the same six positions and timestamp offsets. Both learn a residual around the constant-velocity line estimated from all six positions. Identical model capacity, seed-matched 1,500-update fits and 20 draws isolate the three weather inputs. The weather inputs are the east and north wind at the cutoff and the along-track change in wind toward the estimated 120-second position. The track-only model receives zeros in those three slots. Weather comes from the six-hour, 1.5° WeatherBench 2 copy of ERA5, using frames six to twelve hours older than the cutoff. These archived fields are retrospective weather context. The experiment does not verify an operational weather forecast or turbulence labels. [WeatherBench 2 data guide](https://weatherbench2.readthedocs.io/en/latest/data-guide.html)

Constant velocity uses either the latest pair or a fitted velocity from the full prefix. Bluebird starts from the same six-point ground velocity and subtracts the local wind to initialize an air-relative speed and heading. Its native predictor propagates the aircraft through the spatial wind field at the cutoff pressure altitude with no filed route. The scoring clock uses +30, +60, +90, +120, +150 and +180 seconds. Point forecasts are ensemble means. Crossing time is interpolated between predicted positions on either side of the meridian. All 43 observed test crossings and every point forecast crossing fell inside the scoring horizon. Sub-second errors describe agreement with archive-based interpolated crossing times only.

## Held-out results

| Forecast | Horizontal average displacement error | +180 s horizontal endpoint error | Crossing-time mean absolute error | +180 s coverage / region area |
| --- | ---: | ---: | ---: | ---: |
| Two-point constant velocity | 578 m | 979 m | 1.994 s | 90.7% / 11.47 km² |
| Six-point constant velocity | 220 m | 409 m | **0.617 s** | 88.4% / 1.26 km² |
| Bluebird mean wind | 230 m | 433 m | 0.667 s | 86.0% / 1.43 km² |
| Track-only flow | **196 m** | **321 m** | 0.654 s | 88.4% / 1.18 km² |
| Wind-conditioned flow | 209 m | 345 m | 0.705 s | 89.9% / 1.24 km² |

Track-only flow lowered mean endpoint error by 88 m relative to six-point constant velocity and led in both directions. Its crossing-time mean absolute error was 0.036 seconds higher. A paired bootstrap over the six test source days gave a descriptive 95% interval of −129 to −38 m for the endpoint difference and −0.005 to +0.110 s for crossing time. Wind-conditioned flow had 24 m higher endpoint error than track-only flow, with a descriptive interval of −4 to +61 m. Its crossing-time error was 0.052 seconds higher. The archived wind inputs showed no improvement in this comparison. The date count, narrow route and lagged weather fields limit generalization. [Full results and per-seed scores](results.json)

## Synthetic traffic

Bluebird 0.4.0 ran two aircraft in each direction through a custom eastern Atlantic sector, four aircraft concurrently for 30 minutes in each run. Every aircraft crossed the research meridian. The simulation used a historical wind field and compared it with the same field plus correlated synthetic gusts at three paired seeds. The median absolute crossing-time shift was 1.60 seconds, and the median horizontal endpoint shift at 30 minutes was 518 m. The scenario measures sensitivity to the configured gusts, with aircraft following scripted routes. It does not validate aircraft response to measured turbulence or simulate controller decisions. [Synthetic scenario settings and scores](bluebird_synthetic.json) · [Replay state archive](bluebird_synthetic.npz)

## Oceanic control areas, delegated service and sovereignty

The six oceanic control areas associated with North Atlantic high-level airspace are Gander, Shanwick, Reykjavik, Santa Maria, New York Oceanic East and Bodø. Store the published oceanic or domestic airspace, any subarea with delegated air traffic service, and territorial sovereignty as independent attributes. An oceanic service provider can control traffic above international waters, and responsibility for portions of an oceanic area can be delegated to a domestic provider. A sovereign layer requires land and territorial-water boundaries. This audit assigns operational geometry labels for the eastern pilot and leaves sovereignty unassigned. [Transport Canada North Atlantic manual](https://tc.canada.ca/sites/default/files/2026-03/aim-2026-1_nat_en.pdf) · [ICAO statement on sovereignty](https://www.icao.int/news/icao-statement-state-sovereignty-over-airspace-and-safety-assessments)

The September 2022 UK publication gives Shanwick and the Shannon, Northern and Brest oceanic transition areas. The Shannon upper information region outline comes from a same-year Irish amendment. These sources support a research overlay with a conservative boundary screen. Of the 43 held-out endpoints, 37 fell in the Shannon upper information region outline, three in the Northern Oceanic Transition Area, one in the Shannon Oceanic Transition Area and two within the boundary screen. These counts describe outline membership. The benchmark meridian gave no confirmed inter-authority handoffs. Date-matched Irish publication geometry, complete aircraft records on both sides of an actual boundary and independent controller handoff records would be needed to score handoffs. [September 2022 UK airspace publication](https://www.aurora.nats.co.uk/htmlAIP/Publications/2022-09-08-AIRAC/html/eAIP/EG-ENR-2.2-en-GB.html) · [Irish airspace amendment](https://www.airnav.ie/getattachment/9a4300f5-2a47-4516-a4b6-befbeec4c495/EI_Amdt_A_2022_012_EN.pdf?lang=en-IE) · [Geometry audit](authority_geometry_audit.json)

The public 2023 OpenSky satellite-contract archive contains 10,173 unique aircraft timestamps in the 50°W–30°W cruise-altitude band used for the cadence check. Its median positive within-airframe gap bounded by one hour was 452 seconds, and zero uninterrupted windows spanned 230 seconds under the coastal protocol's 10-second maximum-gap rule. The data permit evaluation at actual irregular report times or interval-bounded crossing times. Three-minute point scoring over the central Atlantic requires a denser source. Station address counts indicate a reported communications endpoint. They do not establish geometric containment, a controller transfer or aircraft route endpoints. [OpenSky satellite archive](https://doi.org/10.5281/zenodo.10041840) · [Cadence audit](adsc_cadence.json)

## Reproduce

The packaged cohorts come from the archived daily Parquet files listed in the [source study manifest](../jfk_corridor_twin_v1/cohort_manifest.json). The packaged atmospheric slice lists its content hashes in [the weather manifest](weather_sources.json). The core experiment needs only the compact arrays in this directory. Use the Bluebird environment for the simulator command and the PyTorch environment for fitting and scoring.

```sh
python scripts/atlantic_bluebird.py outputs/forecast_pilot/atlantic_crossings_v1
python scripts/run_atlantic_crossings.py outputs/forecast_pilot/atlantic_crossings_v1
```

Rebuild the cohorts with `python scripts/build_atlantic_crossings.py --out <directory>` in an environment with PyArrow and access to the archived daily files. Acquire the weather slice with `python scripts/fetch_atlantic_era5.py <directory>` after installing NumCodecs 0.16.5. Run `python scripts/audit_atlantic_airspace.py <directory>` in the Bluebird environment. Run `python scripts/audit_atlantic_adsc.py <decoded-text-file> <output-json>` against the public archive. A repeat from the raw track archives with the saved weather slice reproduced all nine core cohort, simulator and forecast files byte for byte.
