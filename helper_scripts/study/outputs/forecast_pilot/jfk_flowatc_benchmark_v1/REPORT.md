# Matched benchmark of block-causal and compact flow models on JFK terminal flights

I could not verify a public implementation or checkpoint for the published FlowATC model in the paper, its arXiv listing, the Berkeley publication page, or repository searches. This benchmark independently implements the block-causal architecture described in [FlowATC Sections 5.2–5.3](https://arxiv.org/html/2609.16528v1#S5.SS2) and evaluates it on the project's frozen JFK task.

## What follows the paper

The Transformer joins clean observed tokens and noisy future tokens. Observed tokens attend only to one another. Future tokens attend to the observed block and to one another. It embeds elapsed physical time and conditions each block on generation time through adaptive layer normalization. Conditional flow matching learns the velocity from standard Gaussian noise to a target under linear interpolation. At inference, twenty draws each use twenty Euler steps.

## What was adapted for the matched comparison

The paper uses irregular reports, six position and velocity features, 43 observed and 43 future tokens, and a smallest model of about 1.5 million parameters. Here both architectures use the same six recent east, north and altitude positions and their timestamps, and predict six three-dimensional positions through 30 seconds. The local Transformer has two blocks and 34,275 parameters. The compact network has 24,466 parameters. Uniform generation-time sampling and the project optimizer schedule are shared by both models. The published training schedule, exponential moving average weights, published checkpoint, and Bay Area data were outside this run. Parameter counts differ, so the comparison measures these configurations under a matched training schedule.

Each architecture is crossed with a direct position target and a residual target that adds a learned correction to two-point constant velocity. Each arm uses 211 training flights, 125 validation flights, three training seeds, the same 1,500-update schedule, and a validation-selected checkpoint. Twelve learned fits ran locally with PyTorch 2.10. The test cohorts are 119 original and 162 later flights, with identical targets and constant-velocity forecasts verified against the archived terminal experiments. The later flights were already used in previous project experiments. All summary results below average the three model-seed scores. They do not form an ensemble across seeds.

## Three-dimensional point forecast errors

Each cell gives mean displacement error across the six forecast times / endpoint error at 30 seconds, in metres. Point forecasts average the 20 paths before seeing the observed future.

| Model | Original arrivals (58) | Original departures (61) | Later arrivals (77) | Later departures (85) |
| --- | ---: | ---: | ---: | ---: |
| Two-point constant velocity | 161.16 / 274.41 | 635.82 / 1,408.45 | 150.91 / 268.36 | 501.34 / 1,124.40 |
| Compact, residual | 119.32 / 184.37 | 258.85 / 512.88 | 112.13 / 182.58 | 283.26 / 588.68 |
| Compact, direct | 108.99 / 161.35 | 249.71 / 495.05 | 108.12 / 175.01 | 305.47 / 616.92 |
| Block-causal Transformer, residual | 117.38 / 180.73 | 279.58 / 546.88 | 109.30 / 172.25 | 332.16 / 676.87 |
| Block-causal Transformer, direct | 112.64 / 190.48 | 254.90 / 513.05 | 107.68 / 187.18 | 295.83 / 612.68 |

All four learned configurations beat two-point constant velocity on aggregate three-dimensional mean error in each phase and cohort. The intervals for each learned-minus-constant-velocity contrast excluded zero. The compact residual model had 48.90 metres lower mean error than the residual Transformer on later departures (paired flight-bootstrap 95 percent interval 30.44 to 66.80 metres lower). The original departures showed the same direction, 20.73 metres lower (3.85 to 37.94 metres lower). For later arrivals the residual Transformer was 2.83 metres lower than the compact residual model (interval 8.78 metres lower to 3.42 higher). Both direct-target architecture contrasts on the later cohort had intervals spanning zero. Later departure mean-error standard deviations across the three seeds were 15.43 metres for compact residual and 47.28 for Transformer residual.

Altitude and horizontal error can favor different configurations. On later arrivals, the direct Transformer had 13.89 metres mean absolute altitude error versus 18.41 for constant velocity and 19.88 for the compact residual model. On later departures, the direct Transformer scored 30.79 metres vertically versus 32.05 for the compact residual model, while the compact residual model had lower aggregate three-dimensional error. The [separate altitude study](../jfk_hybrid_v1/REPORT.md) provides the six-point constant-rate altitude comparison.

## Ensemble diagnostics

Best-of-twenty scores choose a draw using the observed future. The best mean-error path and best endpoint can be different draws. Energy score compares the full set of draws with the observed trajectory, using Euclidean distance over the flattened six-by-three path. Lower values are better.

| Learned model | Later arrivals, best mean / best endpoint / energy | Later departures, best mean / best endpoint / energy |
| --- | ---: | ---: |
| Compact, residual | 83.30 / 77.17 / 229.61 | 159.42 / 276.65 / 640.82 |
| Compact, direct | 113.31 / 82.57 / 227.20 | 180.26 / 243.18 / 662.69 |
| Transformer, residual | 74.48 / 75.08 / 227.62 | 166.47 / 273.54 / 731.36 |
| Transformer, direct | 90.06 / 86.35 / 224.68 | 183.18 / 264.45 / 664.91 |

For later arrivals the residual Transformer had the lowest best-of-twenty mean error, and the direct Transformer had the lowest mean point error. For later departures the compact residual model had the lowest mean point error, best-of-twenty mean error, and energy score. The interval estimates resample flights after averaging each flight's errors over seeds. The seed variation, repeated use of test cohorts, one airport, and unequal parameter counts limit inference about broader architecture performance.

[Protocol](protocol.json) · [Per-seed and per-date results](results.json) · [Benchmark runner](../../../scripts/run_jfk_flowatc_benchmark.py)

Run from the project root with the existing PyTorch and PyArrow dependencies:

```sh
PYTHONPATH=tmp/amelia-zero-shot-runtime:tmp/international-surface-runtime \
  .venv/bin/python scripts/run_jfk_flowatc_benchmark.py --out outputs/forecast_pilot/jfk_flowatc_benchmark_v1
```
