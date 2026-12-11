# Terminal Airspace Forecast Map

The Sydney recorder receives broadcast aircraft positions within 12 nautical miles of Sydney Airport. For an eligible departure it issues two horizontal position forecasts at 30 seconds from the last observation. The first centers the forecast on the mean of 20 paths from the frozen New York flow model. The second extrapolates the last two observed positions at constant velocity. The 30-second radii also come from New York calibration (1,017.7 m and 2,141.9 m, respectively). Trained weights and radii are fixed.

## View the map and scores

Open the **Terminal Airspace Forecast Map.kml** file in Downloads with a network-link-capable geographic viewer, such as Google Earth Pro. It connects only to the recorder on this Mac. Each refresh shows recent positions and unexpired forecast regions. Sparse reception can leave the map temporarily empty. The existing HTML application in Downloads also carries this name and contains the original historical and simulated views.

The [recording directory](../local-results/sydney_live/) contains the accumulating SQLite database. [Latest forecasts and scores](../local-results/sydney_live/forecast_results.json), [forecast geometry](../local-results/sydney_live/forecasts.geojson), [latest received positions](../local-results/sydney_live/latest.geojson) and [provider status](../local-results/sydney_live/status.json) are separate files. The status includes the local map server address and next poll time. The local server exposes the four exports and the map layer. The database remains local.

## How a forecast qualifies

A fast ground report near a Sydney runway establishes departure origin. The 55-second airborne prefix must meet the frozen climb, distance, altitude, speed and continuity rules. The frozen model sees the six most recent positions. At most one forecast pair is issued per eligible leg. Both forecasts must be saved before the first five-second future target. Each pair records its observation cutoff, issue and durable commit times. Network latency shortens the actual lead from issuance to the 30-second target.

Later polls supply observations for scoring. Both methods use the same six five-second targets, with the original maximum ten-second interpolation bracket and altitude plausibility check. The comparison reports horizontal endpoint error and whether the observed endpoint falls inside each frozen disk. A flight with insufficient outcome evidence is marked unscoreable. Missed issue opportunities and unscoreable outcomes remain in the ledger. A zero denominator means there is no prospective error or coverage estimate yet.

To verify real, issued pairs from the recorded receipts, run `local-results/twin-score-env/bin/python live_sydney/audit_live.py` from the repository root. It rebuilds the outcome from the two raw observations around +30 seconds and recomputes both horizontal errors and disk hits.

## Operate the recorder

Run these commands from the repository root on the recording Mac:

```sh
python3 live_sydney/manage.py status
python3 live_sydney/manage.py stop
python3 live_sydney/manage.py start
```

Starting selects the study environment at `local-results/twin-score-env/bin/python`. Keep the reviewed edition and its frozen assets in the adjacent `FlowATC_Reviewed_Edition` folder in Downloads. To run the causal checks on an isolated database, use `local-results/twin-score-env/bin/python -m unittest discover -s live_sydney -p test_forecast.py`.

Every position records an observation time derived from the provider clock and position age. Each poll also records the local receipt time. Pseudonymous track identifiers are stable within this database. The prospective ledger starts only when the live forecast engine is enabled. November's archived experiment is reported separately in the paper.

The first commissioning session requests positions approximately every 6.25 seconds for 20 minutes, subject to provider limits. If no real pair has a score, that initial period may extend by up to 15 minutes with 120 requests reserved. Short three-minute collection periods subsequently start every six hours UTC. Routine polls between those periods are about five minutes apart. Dense collection initially polled at five seconds. After repeated short-window throttling, the cadence was reduced to fewer than ten requests per minute. The forecast grid and scoreability rules stay fixed. The recorder honors throttling and caps requests at 460 per UTC day. Gaps from provider limits, sparse sampling, sleep or network outages reduce scoreable departures. After a Mac restart, use the start command. SQLite's backup command creates a portable snapshot while collection is running.

Contains information from ADSB.lol contributors under the Open Database License 1.0. [Feed documentation](https://www.adsb.lol/docs/open-data/api/) · [Data license](https://opendatacommons.org/licenses/odbl/1-0/).
