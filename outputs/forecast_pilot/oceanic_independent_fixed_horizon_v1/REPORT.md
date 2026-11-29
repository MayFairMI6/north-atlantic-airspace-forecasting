# Fixed-horizon data availability at independent North Atlantic boundaries

**The archive does not support the frozen fixed-horizon benchmark.** Neither eligible boundary in the six-area North Atlantic high-level overlay supplied 50 verifiable windows across at least five issue days at a single scheduled horizon. FlowATC remains the methodological anchor. The intended comparators were two-report constant velocity, transferred residual resampling, and the transferred heading-aligned flow adaptation. The study stopped before forecast scoring or model fitting. [FlowATC](https://arxiv.org/abs/2609.16528) · [Frozen protocol](protocol.json)

## Data and eligibility

The checksum-verified OpenSky Automatic Dependent Surveillance–Contract archive, version 1.5, supplied **683,582 deduplicated report times** for **4,767 aircraft identifiers** in the full post-reference block from October 21, 2023 through April 23, 2025, UTC. All reports used for the screen came after the Gander–Shanwick reference evaluation. The recent block begins January 16, 2025. The versioned geometry contains two shared boundaries among the six study areas after Gander and Shanwick are excluded. The evaluated interiors are New York Oceanic East–Santa Maria at 40°W, 28–44°N, and Reykjavik–Bodø at 0°, 64–72°N. Adjacent areas outside the six study areas are outside this screen. [OpenSky public archive](https://doi.org/10.5281/zenodo.15272131) · [Geometry provenance](../../../docs/nat_boundary_sources.json)

The forecast issue time is the first qualifying three-report approach to the boundary in a continuous track session. The label at each scheduled time must be a report stamped at that time or an interpolated position between two consecutive **post-issue** reports at most 120 seconds apart. Both reports must remain in the same screened session and date block. The interpolation follows the geodesic between the measured positions. The frozen rule accepts no extrapolation. All 16 eligible horizon labels use interpolation. There were zero exact-time labels.

| Boundary | Scheduled horizon | Eligible windows, full block | Issue days, full block | Eligible windows, recent 2025 | Up to 10-minute bracket, full block |
| --- | ---: | ---: | ---: | ---: | ---: |
| New York Oceanic East–Santa Maria | +5 min | 1 | 1 | 0 | 91 |
| New York Oceanic East–Santa Maria | +10 min | 10 | 10 | 10 | 114 |
| New York Oceanic East–Santa Maria | +15 min | 3 | 3 | 3 | 92 |
| Reykjavik–Bodø | +5 min | 0 | 0 | 0 | 8 |
| Reykjavik–Bodø | +10 min | 0 | 0 | 0 | 20 |
| Reykjavik–Bodø | +15 min | 2 | 2 | 2 | 23 |

New York Oceanic East–Santa Maria supplied **539** approach triggers, and Reykjavik–Bodø supplied **168**. At the best-supported horizon, +10 minutes at New York Oceanic East–Santa Maria, 151 windows bracketed the query at all, 114 had a bracket at most ten minutes wide, and only 10 met the two-minute limit. The missing evidence is dense observed positions near the scheduled forecast times. A ten-minute bracket is useful for measuring availability. Its interpolated position depends heavily on the assumed path between the reports. [Counts by boundary, horizon and date block](cohort.json)

## Geometric crossing intervals

The archive bracketed **196** geometric crossings at New York Oceanic East–Santa Maria within 45 minutes of issue, with a median bracket width of **9.60 minutes**. Reykjavik–Bodø had **106**, with a median width of **11.09 minutes**. A boundary-crossing interval and a position at a fixed time require different observations. The crossing brackets locate a geographic transition between two reports. Verification of controller handoffs would require separate records. [Crossing counts and interval bounds](cohort.json)

## Reproduction

From the repository root, use Python with NumPy, pyproj and Shapely. The geometry can be rebuilt using the inputs and command in the [North Atlantic boundary report](../nat_boundaries_v1/REPORT.md). Pass a fresh output directory to rebuild the counts, saved eligible windows and source manifest from the decoded archive.

```sh
python scripts/screen_independent_oceanic_horizons.py <decoded-archive> <control-areas-geojson> <output-directory>
```

The [source manifest](source_manifest.json) pins the archive, geometry and saved outputs. The [2025 next-recorded-position result](../oceanic_confirmation_2025/REPORT.md) retains its original Santa Maria–Shanwick scope and scoring times.
