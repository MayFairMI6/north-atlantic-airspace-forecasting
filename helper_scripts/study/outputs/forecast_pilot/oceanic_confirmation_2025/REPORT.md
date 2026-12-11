# Heading-aligned flow on fresh 2025 North Atlantic reports

This confirmation extends the [2024 transfer study](../oceanic_transfer_v1/REPORT.md). [FlowATC](https://arxiv.org/abs/2609.16528) anchors the learned forecast. The model tested here is the compact residual adaptation used in the prior study. The [protocol](protocol.json) was committed as `08cf743` before extracting or scoring target reports.

## Test cohort and inputs

The target is Santa Maria–Shanwick at 45°N, 29°W to 14°W, from **2025-01-16 inclusive to 2025-04-24 exclusive**. We screened [OpenSky satellite-report archive version 1.5](https://doi.org/10.5281/zenodo.15272131), which matches its published checksum. The block supplied 357,298 deduplicated airframe timestamps globally. **1286** eligible target windows on **74** UTC dates matched the next-recorded-position task. Of these, 263 start in Santa Maria and 1023 in Shanwick. These are windows drawn from 520 aircraft identifiers. The aircraft identifiers can recur and the split is by date and site rather than by aircraft. [Cohort audit](cohort.json) · [Source manifest](source_manifest.json)

All arms receive the same three measured positions with their actual timestamps and the same retrospective query time of the next report. Two-report constant velocity uses the last two positions. For flow, the along-heading axis is defined by the last observed displacement, the cross-heading axis is perpendicular and the boundary-side input is zero. Fit and calibration use only the original Gander–Shanwick source blocks. Target observations supply scores after the models, samplers and region-calibration rules are fixed.

## Forecast accuracy and uncertainty

The test’s median query time was 6.57 minutes. Point predictions use the mean of the forecast draws. Lower energy score is better. Coverage is measured inside each source-calibrated disk, whose nominal target was 80%. Flow results average the three frozen seeds.

| Forecast | Mean horizontal position error | Energy score | Region coverage | Mean region area |
| --- | ---: | ---: | ---: | ---: |
| Two-report constant velocity | 5.62 km | 5.62 km | 95.9% | 1,845 km² |
| Transferred residual resampling | 5.35 km | 4.30 km | 95.2% | 1,498 km² |
| Transferred heading-aligned flow | 7.08 km | 5.56 km | 94.6% | 1,832 km² |

Positive values mean higher error for flow. The 95% intervals resample paired windows by UTC issue day.

- Against two-report constant velocity, flow’s mean position error difference was +1.46 km with interval +1.23 to +1.69 km.
- Against two-report constant velocity, flow’s energy score difference was -0.06 km with interval -0.29 to +0.17 km.
- Against transferred residual resampling, flow’s mean position error difference was +1.73 km with interval +1.51 to +1.95 km.
- Against transferred residual resampling, flow’s energy score difference was +1.26 km with interval +1.09 to +1.42 km.

Transferred residual resampling had the lowest pooled position error. Transferred residual resampling had the lowest pooled energy score. The figures describe the frozen tests on this boundary and date block. Calibration remained on the source region. Read coverage alongside area and the nominal 80% target.

## Interval crossing-time check

Of 1449 triggers, 900 were bracketed within 45 minutes. Median width was 9.60 minutes. The two-report and three-report crossing controls landed inside 740 and 684 brackets, respectively. The possible mean absolute-error difference (three minus two) is +59.98 to +116.28 seconds. The other 549 triggers remain unscored for crossing time. Each interval runs from the last observed same-side report to the first observed opposite-side report. The error bounds range over crossing times permitted by the observations. These are geometric crossings. The archive contains no controller handoff timestamps.

## Reproduction

From the repository root, use the GIS environment to rebuild the saved target cohort from the decoded archive and the control-area GeoJSON. The result and this report reproduce from the shipped target arrays and source manifest with the original reference arrays. Use a fresh copy of the output directory for verification.

```sh
python scripts/confirm_oceanic_transfer_2025.py build <decoded-archive> <control-areas-geojson> <output-directory>
python scripts/confirm_oceanic_transfer_2025.py score <output-directory>
python scripts/confirm_oceanic_transfer_2025.py report <output-directory>
```

[Machine-readable results](results.json) · [Source manifest and checksums](source_manifest.json)
