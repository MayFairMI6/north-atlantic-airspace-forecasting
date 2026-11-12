# Selective Observation History for Probabilistic Aircraft Trajectory Forecasting

## 1. Which observations should a short-horizon forecaster keep?

At a fixed history budget, can change-based selection improve future position forecasts over the most recent observations?

- JFK numeric pilot. Six retained states from twelve observed states.
- Heathrow visual pilot. Four retained historical frames plus two current frames.

## 2. FlowATC motivates conditional trajectory sampling

**FlowATC.** A block-causal Transformer conditions on irregular ADS-B history and generates possible future trajectories with conditional flow matching. The paper also evaluates temporal downsampling and a shorter observed prefix.

**Local experiment.** A small multilayer perceptron samples a correction to constant velocity. Compare different ways of choosing the same number of observations.

[Petit et al., FlowATC, 2026, §5 and §6.4](https://arxiv.org/html/2609.16528v1)

## 3. The model learns a correction to constant velocity

- Compute constant velocity from the same two latest positions.
- Form a scaled training residual `r = (future − CV) / scale`.
- Draw Gaussian noise `z` and interpolate `xₜ = (1 − t)z + tr`.
- Train the conditional model to predict velocity `r − z` with squared error.
- Integrate from noise in 20 Euler steps. Scale the sampled residual and add constant velocity.

Twenty independent samples give the mean forecast used for the main error comparisons. The flow time `t` goes from noise to residual. Physical forecast time indexes the future positions.

[Numeric implementation](../../scripts/forecast_flow_pilot.py#L24) · [Visual implementation](../shared_memory_budget/run_584920/code_snapshot/shared_budget_forecast.py#L96)

## 4. Each JFK policy retains six of twelve observed states

| Policy | Selection |
|---|---|
| Recent | Latest six observed states |
| Spaced | Four spaced earlier states and the same latest two |
| Change-selected | Four states ranked by changes in observed displacement and the same latest two |

Amelia-10, four one-hour JFK files on distinct days. 371 training, 277 validation and 667 test windows. Six target positions from +5 to +30 seconds. Each policy uses its own MLP fit with the same capacity, initialization and training budget. Offline window-quality filters use both history and future records. The forecaster receives only past observations.

[JFK data and model audit](../forecast_pilot/CODE_REVIEW.md)

## 5. Constant velocity had the lowest JFK forecast error

| Forecast | Mean ADE (m) |
|---|---:|
| Constant velocity | **22.18** |
| Recent history CFM | 24.28 |
| Spaced history CFM | 25.11 |
| Change-selected history CFM | 25.75 |

667 test windows from one held-out hour at JFK. One seed. ADE averages Euclidean errors of the sample-mean forecast over the six future steps and the evaluation windows.

[JFK saved results, GAIVI 584141](../forecast_pilot/run_584141/results.json)

## 6. Track-only CFM had the lowest Heathrow point errors

| Forecast | Mean ADE (px) | Mean FDE (px) |
|---|---:|---:|
| Track-only CFM | **5.61** | **7.09** |
| Constant velocity | 6.99 | 10.06 |
| Four recent history frames | 7.28 | 9.15 |
| Four feature-change history frames | 7.65 | 10.31 |
| Four spaced history frames | 9.33 | 10.67 |

Visual arms share two current frames and the same two annotated positions as the numeric controls. One previously inspected C-17 recording, 14 overlapping test windows and one seed. Errors are in camera-relative pixels. FDE uses the last forecast point, about three seconds after cutoff.

[Heathrow audit, GAIVI 584920](../shared_memory_budget/FOUR_FRAME_AUDIT.md)

## 7. Both visual forecasts drifted right in one Heathrow case

**heathrow_006**. Feature change swapped the 11.011 s frame for the 10.010 s frame. Both arms received the same two current frames and track observations. The reference cockpit point moved left in image coordinates, while the visual forecasts moved right.

| Forecast | Case ADE (px) |
|---|---:|
| Track-only CFM | 3.04 |
| Constant velocity | 4.80 |
| Recent history | 12.38 |
| Feature-change history | 13.45 |

Use the audited two-panel figure showing image-plane trajectories and Euclidean error by horizon. Source footage by Simon Boddy, CC BY-SA 2.0. [Failure-case figure](../shared_memory_budget/heathrow_006_failure.png) · [Source and license](https://commons.wikimedia.org/wiki/File:RAF_C-17_being_marshalled_at_Heathrow.ogv)

## 8. The pilots favor simple point forecasts

- Constant velocity led JFK. Track-only CFM led Heathrow on both point metrics.
- Recent and feature-change history each won seven Heathrow windows on ADE. Removing one window can reverse their pooled ranking.
- Next evaluation. Fix eligibility using the observed prefix, review labels independently, and test on fresh days and recordings.

[Numeric audit](../forecast_pilot/CODE_REVIEW.md) · [Visual audit](../shared_memory_budget/FOUR_FRAME_AUDIT.md)

## Backup. Training, sampling and metrics

The JFK residual scale is 100 m. The visual residual scale is 32 px. AdamW uses learning rate 0.001. Train for 1,500 steps at JFK and 1,000 in the visual sweep. Each run uses seed 17 and selects checkpoints using validation flow loss.

ADE averages the errors of the mean trajectory across horizons. FDE uses the last horizon. Best-of-20 scores the closest sampled trajectory after observing the true future. The energy score in these runs averages 2D marginal scores across future steps.

[Numeric runner](../../scripts/forecast_flow_pilot.py) · [Archived visual runner](../shared_memory_budget/run_584920/code_snapshot/shared_budget_forecast.py)

## Backup. A question without explicit timestamps

Selected visual history yielded 4/4 substantively correct answers and recent history yielded 0/4. Strict citations for both frozen evidence states scored 0/4 in each arm. Both policies abstained correctly on two controls. Four previously inspected recordings, assistant-reviewed references and a reviewer blind to policy. This experiment scores video answers and citations.

[Untimed visual QA diagnostic](../shared_memory_budget/gemini_six_recordings/untimed_v1/REPORT.md)
