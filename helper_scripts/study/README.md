# North Atlantic Aircraft Forecasting and Multi-Agent Scenario Selection

[Paper](report/north_atlantic/Venkatesan_report.pdf) · [Reproduction guide](docs/REPRODUCING.md) · [Code index](CODE_INDEX.md) · [Contributions](CONTRIBUTIONS.md)

An aircraft reports its position, turns, then reports again several minutes later. How much did the gap matter? And if you could run only three of eight possible simulations, which three would you choose?

I used recorded North Atlantic flights to test a forecaster and the Bluebird simulator to vary when a flight turned and how often it reported its position.

## What changed when I weighted the flights

Suppose the eight scenarios split evenly between eastbound and westbound traffic. A selection of three has to favor one direction. Giving each flight an equal vote can make that direction count twice as much as the other. I tested what happens when each direction gets its share of the original traffic.

Across 24 new Bluebird profiles, the agents’ three choices missed the full experiment’s average by **88.50 metres** with equal weights and **10.63 metres** with direction weights. A simple rule that balanced directions before choosing flights reached **10.52 metres**. In one case a second map reader correctly identified an overlap that the first reader described as tangency. The analyst kept the same three flights.

The error here measures how well three cases estimate the effect of a reporting gap on a turn. Aircraft position error is a separate measurement.

[Scenario results](outputs/forecast_pilot/atlantic_weighting_v1/REPORT.md) · [Weighting and geometry](docs/SCENARIO_GEOMETRY.md)

## Forecasting across boundaries

I trained a compact adaptation of [FlowATC](https://arxiv.org/abs/2609.16528) near Gander–Shanwick and evaluated it on 1,286 recorded windows at Santa Maria–Shanwick. When the last two reports supplied velocity, sampling historical errors gave a better forecast than learning the correction with conditional flow. Fitting velocity to three reports reversed that ranking.

[Atlantic forecasts](outputs/forecast_pilot/oceanic_center_factorial_v1/REPORT.md) · [Independent Bay Area benchmark](outputs/forecast_pilot/sfo_anchor_v1/REPORT.md) · [Bluebird experiments](outputs/forecast_pilot/oceanic_twin_cadence_v1/REPORT.md)

## Run the analysis

Use Python 3.12 on macOS or Linux. The following commands run on CPU with the included data and saved agent responses. No API key is needed.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/smoke_north_atlantic.py
```

Rebuild the Atlantic comparison in Table 1 and check the Bay Area and agent results in Tables 2 and 4.

```sh
python scripts/score_oceanic_center_factorial.py --output reproduced/center_comparison
python scripts/check_release_studies.py
```

The first command writes `reproduced/center_comparison/REPORT.md`. The second prints the results as JSON. For the full simulation, data preparation and model settings, see the [reproduction guide](docs/REPRODUCING.md).

[Paired wind-information test in §4.2](outputs/forecast_pilot/atlantic_wind_pair_v1/REPORT.md) · [Current LaTeX source](report/north_atlantic/Venkatesan_report.tex). The source ZIP predates the wind test.
