# North Atlantic study contributions

| Component | Prior work or starting point | Project work |
|---|---|---|
| Trajectory forecasts | FlowATC conditional flow matching, linear velocity extrapolation | Adapted to three irregular oceanic reports; crossed two extrapolation centers with empirical and learned residuals, then audited transfer and calibration. |
| Recorded evidence | OpenSky ADS-C data and published oceanic boundary geometry | Constructed time-matched report windows, separated next-report and fixed-horizon targets, and verified aircraft and date sensitivity. |
| Controlled scenarios | Bluebird simulation framework | Compared matched routes, wind conditions and reporting schedules, and constructed and verified geographic forecast displays. |
| Research agents | OpenAI models and Agents SDK | Designed independent proposals, verified development memory, outcome gating, temporal map reading, controlled consultations and paired scenario-selection evaluations. |

[Source articles and data attribution](report/north_atlantic/Venkatesan_report.pdf) · [Source data descriptions](docs/data.md)

## December 11 additions

The starting release was [2407e5b](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/commit/2407e5bc2511c360e53681a9274ec60bf4df7962). The [Bluebird simulator](https://github.com/project-bluebird/BluebirdATC/tree/d25de6ced993f0e3e1b0a9e07d3b57d9fdd38959) is pinned in requirements-bluebird.txt.

| Component | Origin | Work in this release |
|---|---|---|
| Bay Area paths | [FlowATC, Table 3](https://arxiv.org/abs/2609.16528), [adsb.lol](https://www.adsb.lol/docs/open-data/historical) via [adsb.exposed](https://github.com/ClickHouse/adsb.exposed) | Implemented the six-state Transformer locally, trained a May checkpoint and compared nested draw minima against broadcast velocity. Original April weights and split were unavailable. |
| Fixed two-minute controls | Atlantic six-arm study | Refit at both centers with date- and aircraft-disjoint Bay Area data, then audited interpolation, coverage, and motion strata. |
| Multi-agent decisions | OpenAI Agents SDK, simulated Bluebird profiles | Built clearance routing, paired review and three-choice selection, recomputed losses from archived responses, and limited future live concurrency. |

## Fresh scenario selection experiment

| Component | Starting point | Work in this revision |
|---|---|---|
| Simulator | [Earlier release eb98170](https://github.com/MayFairMI6/north-atlantic-airspace-forecasting/tree/eb9817038351717d046da37c2642f8119dea86ea), pinned Bluebird 0.4.0 | Registered 24 profiles, rotated levels and flight directions, verified matched observation histories. |
| Estimation | [Post-stratification](https://www150.statcan.gc.ca/n1/pub/12-001-x/2022002/article/00001-eng.htm), [medoid selection](https://arxiv.org/abs/1810.05691) | Enumerated finite menus, derived weights, froze a development comparator and tested new agent decisions with the identical estimators. |
| Evaluation | Original OpenAI Agents SDK workflow | Separated the lead analyst from specialist proposals, routed ambiguous cases, audited costs and compared paired losses and repeat stability. |

## Paired wind information

I reused the pinned Bluebird simulator, its archived cadence profiles and the existing FlowATC-derived endpoint draws. I registered a controlled wind reversal and imperfect warning, regenerated matched targets with identical issue histories, and compared paired endpoint errors and interval-mean wind errors. [Protocol and audit](outputs/forecast_pilot/atlantic_wind_pair_v1/REPORT.md).

## Earlier project components

# Contributions

The project adapts the FlowATC paper's forecasting design to a JFK terminal history-retention study. The source repository's forecasting development begins from commit `0ae692d91e4b8febdf9e37b71c42be49e05dc25f`; the preserved Slot A branch tip used for the submission is `839dbf0`. The earlier GAIVI runner is pinned by SHA-256 in [its frozen protocol](outputs/forecast_pilot/protocol.json). The archive's [file manifest](outputs/forecast_pilot/reproduction_inputs/manifest.json) pins the experiment inputs and results included here.

| Component | Source | Project contribution |
| --- | --- | --- |
| Conditional flow matching and block-causal forecasting | [FlowATC, Sections 5.2–5.3](https://arxiv.org/html/2609.16528v1#S5.SS2) | Independently implemented the clean-history and noisy-future token blocks with elapsed time and adaptive normalization. Compared this smaller Transformer with a compact MLP under matched data and training schedules, crossing architecture with direct and constant-velocity residual targets. |
| Selective history | Project implementation | Compared recent, spaced, deterministic change-selected, uniform random and motion-weighted random retention at six of twelve positions with a common two-point CV reference. |
| Real-world inputs | [EUROCONTROL PRC archive v2](https://doi.org/10.4121/8cb8484b-dbe7-4750-8b87-a5b1dbc621b4.v2) | Built date- and flight-disjoint windows for JFK and Heathrow with cutoff-only historical inputs and a separate scoreability screen. |
| Horizontal prediction regions | [Split conformal prediction](https://arxiv.org/abs/1604.04173) | Fitted separate flow-mean and CV radii by phase and horizon. Evaluated coverage and footprint with a paired raw-grid control, JFK-to-Heathrow transfer and Heathrow-local calibration sensitivity. |
| Training, arrays, geography | PyTorch 2.10.0, NumPy 2.5.4, PyArrow 26.0.1, pyproj 3.7.2 | Used library tensor, optimization, I/O and WGS84 functionality; implemented model conditioning, flow training, integration, metric evaluation and replay export locally. |
| Simulated encounter | [BluebirdATC, d25de6c](https://github.com/project-bluebird/BluebirdATC/tree/d25de6ced993f0e3e1b0a9e07d3b57d9fdd38959) | Used the upstream simulator unchanged. Implemented the 5 s sampling and time-window checks, shared cutoff-only baseline, projected-separation audit and the replay interface. |
| Reproduction | Project implementation | Packaged selected artifacts, original experiment scripts and CPU commands to verify scores, replay checkpoints and train actual models on a small subset. |

The project used coding assistants, including Codex and Claude, in developing and reviewing code and preparing project materials. The experimental and evaluation records document the data choices, model and calibration settings, outcomes and limits.
