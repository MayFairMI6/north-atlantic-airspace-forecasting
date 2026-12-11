# North Atlantic Aircraft Forecasting and Multi-Agent Scenario Selection

[Read the paper](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/87be8b6a44014586708a9d5049a1df654a02bda9/report/north_atlantic/Venkatesan_report.pdf) · [Browse the study](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/tree/submission/atlantic-weighting-2026-12-11) · [Reproduce the results](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/87be8b6a44014586708a9d5049a1df654a02bda9/docs/REPRODUCING.md)

An aircraft can turn between two position reports over the Atlantic. How much does that gap affect a forecast? If you can simulate only three flights, which three should you choose?

I trained a forecaster on aircraft approaching the Gander–Shanwick boundary and tested it on 1,286 recorded flight windows farther south, at Santa Maria–Shanwick. I then used Bluebird to compare flights with identical histories up to the forecast time. One continued straight. The other turned.

## Three flights, two estimates

In one test, the analyst picked two eastbound flights and one westbound flight from a menu with equal traffic in each direction. Averaging those choices gave eastbound traffic two-thirds of the weight. Giving each direction half the weight corrected that imbalance.

Across 24 new simulated profiles, weighting the same three choices by the actual traffic mix reduced the average error in estimating the effect of a reporting gap from **88.50 m to 10.63 m**. A simple rule that balanced directions when choosing flights achieved **10.52 m**. At this budget, how the flights were combined mattered more than who chose them.

[Selection experiment](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/87be8b6a44014586708a9d5049a1df654a02bda9/outputs/forecast_pilot/atlantic_weighting_v1/REPORT.md) · [Forecast comparison](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/87be8b6a44014586708a9d5049a1df654a02bda9/outputs/forecast_pilot/oceanic_center_factorial_v1/REPORT.md) · [Geometry and weighting](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/blob/87be8b6a44014586708a9d5049a1df654a02bda9/docs/SCENARIO_GEOMETRY.md)

## Run the study

The forecasting code and data are on the study branch. With Python 3.12 on macOS or Linux, run the following to install the dependencies and check the archived results on CPU.

```sh
git clone --branch submission/atlantic-weighting-2026-12-11 --single-branch https://github.com/MayFairMI6/north-atlantic-airspace-forecasting.git
cd north-atlantic-airspace-forecasting
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/smoke_north_atlantic.py
python scripts/check_release_studies.py
```

## Earlier work

The files on `main` document an earlier experiment on how a video assistant recalls aircraft and events from previous frames. [Aircraft video study and setup](AIRCRAFT_VIDEO.md)
