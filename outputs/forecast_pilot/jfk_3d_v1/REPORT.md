# JFK terminal 3D forecast pilot

FlowATC remains the primary paper. It represents altitude as the third coordinate, evaluates vertical error separately and compares conditional flow matching against constant velocity. This pilot uses the project's compact residual MLP at a 30-second horizon. [FlowATC](https://arxiv.org/html/2609.16528v1)

## Coverage and protocol

The measured-only Amelia screen over ten local April 2023 JFK source files yielded zero arrivals and two scoreable departure proxies, with neither departure in test. The 2022 EUROCONTROL PRC archive supplied 455 distinct, scoreable JFK flights. Flight-list origin or destination identifies the airport role. The phase screen additionally requires the observed altitude and distance to the airport to move in the expected directions. [Amelia](https://arxiv.org/html/2407.21185v4) · [PRC archive documentation](https://ansperformance.eu/study/data-challenge/dc2024/data.html)

| Split | UTC dates | Arrivals | Departures |
|---|---|---:|---:|
| Train | May 3–19, six dates | 107 | 104 |
| Validation | May 22–26, three dates | 60 | 65 |
| Test | May 29–June 2, three dates | 58 | 61 |

One window per distinct flight ID. The first qualifying observation within 10 km of JFK serves as the cutoff. It must have a reported speed of at least 60 kt and altitude from 112.5 to 5,000 ft. The 55-second history must show at least 150 ft of vertical movement and 500 m of radial movement in the matching directions. Positions are on a five-second grid, with interpolation allowed only between reports at most 10 seconds apart. Historical interpolation uses reports available at the cutoff. Future reports determine scoreability and truth. A gross 30 m/s vertical-jump screen was added after the first pass exposed a corrupted altitude report. The final run applies it across all splits and counts rejected cutoffs and unscoreable truth separately.

Horizontal coordinates are local east and north in metres. Reported altitude in feet is converted to metres and all three coordinates are centered on the last observation. The MLP receives six recent positions and their relative times. It learns a distribution over six future residuals relative to two-point CV, with a 100 m common scale and a checkpoint selected by validation flow loss. The point forecast averages 20 sampled trajectories, each integrated with 20 Euler steps. CV uses the last two observations. The smoothed-z control uses those same two observations horizontally and a least-squares altitude slope over the same six states supplied to the model. A six-point least-squares CV on all axes is also in the JSON.

## Held-out results

Errors are in metres. ADE averages across the six +5 to +30 second targets. FDE is the error at +30 seconds. Horizontal and 3D errors use Euclidean distance. Vertical error uses absolute altitude error.

| Test group | Method | Horizontal ADE / FDE | Vertical ADE / FDE | 3D ADE / FDE |
|---|---|---:|---:|---:|
| All 119 | Two-point CV | 402.16 / 852.68 | 22.82 / 40.47 | 404.47 / 855.73 |
| | CV with smoothed z | 402.16 / 852.68 | 19.83 / 32.79 | 403.60 / 854.16 |
| | Residual flow mean | 179.58 / 332.45 | 24.83 / 38.81 | 183.71 / 338.04 |
| Arrivals 58 | Two-point CV | 158.43 / 270.33 | 16.84 / 28.51 | 161.16 / 274.41 |
| | CV with smoothed z | 158.43 / 270.33 | 8.58 / 13.69 | 159.23 / 271.40 |
| | Residual flow mean | 122.64 / 192.39 | 18.97 / 28.97 | 125.93 / 196.91 |
| Departures 61 | Two-point CV | 633.90 / 1406.39 | 28.50 / 51.84 | 635.82 / 1408.45 |
| | CV with smoothed z | 633.90 / 1406.39 | 30.52 / 50.94 | 635.95 / 1408.26 |
| | Residual flow mean | 233.71 / 465.62 | 30.39 / 48.17 | 238.64 / 472.23 |

The flow mean lowers pooled 3D ADE by 220.76 m versus two-point CV. The paired flight bootstrap 95% interval for flow minus CV is −280.90 to −160.36 m. Horizontal improvement appears in both phases and is larger on departures. Smoothed-z CV has the lowest pooled altitude ADE. The paired interval for the flow model's vertical ADE penalty against that control is +1.89 to +7.89 m. The result comes from one airport, one model seed, and three test dates. Bootstrap intervals resample flights from these dates. They do not measure uncertainty across new days or airports.

The experiment shows that the horizontal forecast can improve the 3D norm even when the altitude forecast is less accurate. It does not isolate the value of altitude as a model input. That would require matched training with altitude history masked.

[Code](../../../scripts/forecast_jfk_3d.py) · [Coverage](coverage.json) · [Amelia screen](amelia_measured_coverage.json) · [Results](results.json)
