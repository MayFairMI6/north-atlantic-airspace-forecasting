# Selective history for terminal aircraft forecasting

This study asks which six of twelve observed positions to keep when forecasting an aircraft's next 30 seconds. It compares five history policies at JFK, tests compact and block-causal flow models under the same data and training schedule, and measures how the frozen JFK forecast and its horizontal regions transfer to Heathrow. The offline replay includes a separate check of timing and separation on simulated Bluebird tracks.

This research branch adds a JFK corridor replay and compares four forecasts on two recorded arrival approaches. The [corridor results](outputs/forecast_pilot/jfk_corridor_twin_v1/REPORT.md) give the held-out comparison. The [reproduction guide](docs/jfk_corridor_forecasts.md) covers the forecast, offline replay and separate Bluebird check.

The [eastern Atlantic pilot](outputs/forecast_pilot/atlantic_crossings_v1/REPORT.md) compares wind-conditioned and track-only FlowATC-inspired forecasts on recorded JFK–Heathrow flights, with a Bluebird wind-aware benchmark and a separate synthetic traffic simulation.

The [North Atlantic authority extension](outputs/forecast_pilot/nat_boundaries_v1/REPORT.md) builds versioned control-area and territorial layers, scores interval-observed Gander–Shanwick crossings, and compares forecasts at irregular recorded times on both sides.

The [Santa Maria–Shanwick transfer study](outputs/forecast_pilot/oceanic_transfer_v1/REPORT.md) tests a distinct boundary on later dates and adds residual resampling as a probabilistic baseline for both pairs.

The [2025 confirmation](outputs/forecast_pilot/oceanic_confirmation_2025/REPORT.md) freezes the heading-aligned model and its comparators on the original source region before evaluating fresh Santa Maria–Shanwick reports.

The [transatlantic proposal](docs/TRANSATLANTIC_PROPOSAL.md) sets out the revised claim and Bluebird’s simulation role. The [independent-boundary screen](outputs/forecast_pilot/oceanic_independent_fixed_horizon_v1/REPORT.md) documents the available evidence at fixed horizons and the data needed to score them.

The [reporting-cadence simulation](outputs/forecast_pilot/oceanic_twin_cadence_v1/REPORT.md) compares frozen forecasts on 32 paired Bluebird runs at two boundaries. The [Unity replay](unity/NorthAtlanticReplay/README.md) plays one audited scenario offline.

## Install and run

Use Python 3.12 from a checkout of this repository. The pinned environment uses CPU PyTorch on Apple Silicon macOS and supported Linux systems.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m flowatc smoke
python -m flowatc reproduce
```

**The smoke test** trains a compact residual model and a block-causal direct model for 100 updates on 16 archived training windows, selects checkpoints on eight validation windows, generates trajectories on eight later test windows, and prints 3D ADE, FDE and an occupancy check. It also verifies split separation and checks that modifying future observations leaves the inputs and baseline unchanged. The default training seed is 17. Set another with `python -m flowatc smoke --seed 41`.

**The headline command** checks the hashes and splits, then calculates tables from individual forecasts, recorded outcomes and simulated positions. It recalculates displacement errors, paired bootstrap intervals, ensemble scores, calibration radii, grid coverage and disk areas. It compares them with the frozen results. Use `python -m flowatc reproduce --json` for all horizons, score components and intervals. Both commands run without data downloads, cluster access or credentials once dependencies are installed.

On later JFK departures, the recent six positions gave 271.31 m 3D ADE, versus 303.80 m for spaced and 501.34 m for two-point constant velocity. The recent model's Heathrow August ADE was 451.95 m, versus 358.91 m for constant velocity. On the new September dates, the JFK-fit flow disk covered 80.0% of JFK departure endpoints and 49.7% of Heathrow departure endpoints at +30 seconds, with an area of 3.254 km². The raw 100 m grid covered 10.4% and 3.0%, respectively.

## Rerun models and review the replay

```sh
python -m flowatc replay
python -m unittest discover -s tests -v
```

Checkpoint replay regenerates all five JFK history-policy point forecasts, all twelve matched architecture fits' ensembles on both test cohorts, and the recent-history draws for the August Heathrow transfer, the JFK calibration block and both September test sets. The comparison uses a 5 mm tolerance for CPU arithmetic differences.

```sh
python -m flowatc refit-benchmark --out local-results/benchmark
```

This command retrains the twelve matched architecture fits at 1,500 updates per fit on packaged windows, then writes the checkpoint, validation result and both test ensembles for every fit. It takes longer than the smoke test. The original experiment entry points are listed in the [code index](CODE_INDEX.md). They can rebuild the windows from the raw source archives using [the acquisition instructions](docs/data.md).

Open [the offline replay](outputs/forecast_pilot/airspace_replay_v1/Aircraft_Forecast_Replay.html) in a browser. The Bluebird mode uses simulated positions shared by two aircraft in one projected coordinate frame. The JFK mode shows individual archived forecast draws in a frame centered on the observation cutoff. The cell display shows ensemble shares. September coverage is summarized separately from the plotted flight.

## Evaluation and provenance

- One cutoff and set of future positions per recorded flight. Original JFK terminal splits are 211 train, 125 validation and 119 test flights, followed by 162 later test flights. The later test flights from June 4–10 had already been inspected in earlier project experiments. The August Heathrow and September region results are out-of-sample transfers for the JFK model.
- JFK policy fits use training seed 17. The architecture comparison uses training seeds 17, 29 and 41. Validation noise is controlled by seed 29 in both experiments, and forecast noise by seed 41. The paired flight bootstrap uses seed 42. September region intervals resample source dates with seed 41.
- Point forecasts average 20 paths before scoring. ADE averages Euclidean position error across the six five-second horizons and FDE uses the last horizon. Best-of-20 intentionally uses the observed future as a diagnostic. Energy score uses whole sampled paths.
- The raw grid includes tied cells at the cumulative 80% draw-mass boundary. The disk radius is the ordered horizontal calibration error at rank `ceil(0.8 * (n + 1))` for each phase and horizon. Empirical coverage is measured separately at each horizon. Correlation within dates and the change of airports limit the interpretation of the nominal calibration target.
- The terminal policy, architecture, transfer and region runs used a local CPU with PyTorch 2.10.0. The clean-checkout verification ran on Apple M5 Pro. The earlier 2D surface pilot used NVIDIA TITAN RTX on GAIVI with PyTorch 2.5.1+cu121. The [GAIVI job script](scripts/gaivi_forecast_pilot.sbatch), [frozen runner](outputs/forecast_pilot/run_584141/code_snapshot/forecast_flow_pilot.py) and [run metadata](outputs/forecast_pilot/run_584141/results.json) preserve its original job setup.
- The [data and artifact guide](docs/data.md) gives source dates, licensing, checkpoints and exact reconstruction steps. The [contribution record](CONTRIBUTIONS.md) describes the paper-derived design, locally written methods and third-party software.

## Report

The [final report](report/Venkatesan_report.pdf) contains five body pages in the official two-column CVPR layout and one references page. To compile its editable source with Tectonic:

```sh
cd report
tectonic Venkatesan_report.tex
```

The prebuilt coverage figure was generated using `report/build_figure.py` and the individual experiment's [September results](outputs/forecast_pilot/occupancy_regions_v1/test_results.json). The CVPR style is from the [official CVPR 2026 author kit, commit 12909ae](https://github.com/cvpr-org/author-kit/tree/12909ae437f6dbc7435069cfdb4ca44c18e6a02f).
