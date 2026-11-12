# Forecasting pilot review and code walkthrough

November 8, 2026. Same-agent source review and offline audit; independent human review remains pending. FlowATC stays the selected anchor. No training, tuning or paid call was performed.

## Audit result

`scripts/audit_forecast_pilot.py` passed 29 grouped checks. It verified raw-file checksums and frozen training/window-builder hashes; reconstructed all 1,315 train/validation/test windows from raw coordinates; checked disjoint source days and nonoverlap within source/agent; checked saved predictions against frozen test history, truth and constant velocity; perturbed future labels without changing conditioning; verified six unique retained indices and the shared latest two states; and independently recomputed all seven reported metrics for all three policies in float64. The two existing targeted unit tests also pass. Machine-readable results: `code_data_audit.json`.

Mean-forecast ADE remains CV 22.18 m, uniform CFM 25.11 m, recent CFM 24.28 m and change-focused CFM 25.75 m. The comparison supports a working pipeline and a negative preliminary result. It does not establish a benefit of flow matching or selective retention. No new numbers were selected to improve the claim.

## Interpretation corrections

1. Window inclusion examines future altitude, speed, interpolation fraction and position jumps as well as history. This is a retrospectively filtered clean, low-speed cohort. Inputs to the predictor remain past-only, but results cannot be described as evaluation on all operationally eligible prefixes. A future experiment should define eligibility using history, independently flag future tracking quality, and report coverage. Use a fresh holdout after developing that protocol.
2. `energy_score` averages empirical 2D energy scores over six future times. It is a marginal distribution score, not a joint trajectory score or evidence of temporal dependence/calibration. The numerical implementation uses all sample pairs, including self-pairs (V-statistic); retain its definition when comparing models. Lower scores alone do not certify safety.
3. The `uniform` indices are [0,2,4,6,10,11], forcing the latest two states. Call it a spaced schedule with a shared recent tail rather than perfectly uniform sampling. The `event` rule ranks displacement-change scores retrospectively within the observed prefix; it does not detect events instantaneously. It also receives the full prefix before retaining six states.
4. Numeric track IDs do not overlap across splits, but physical aircraft may recur across days. This supports a day split; aircraft-identity independence is not established. Within-track windows remain correlated.
5. Sixty one-second records cover a 59-second timestamp span. The twelve sampled observed states run from -55 to 0 seconds; future states are +5 through +30 seconds. Explain “60-second history window” as the record window, not sixty seconds between the first/last sampled states.
6. Validation CFM loss selects checkpoints; it is not validation ADE or forecast calibration. MLP size, data scale, history selection and residual parameterization differ from FlowATC. The single-seed result cannot identify which design choice explains the negative result.

These limitations require accurate presentation wording, not retroactive editing of the frozen experiment. Keep frozen results/hashes intact.

## Walk through the code in VS Code

Open the project folder and follow these five stops. Read the short functions before using breakpoints; training requires PyTorch and is not needed for this local walkthrough.

1. `scripts/build_forecast_windows.py`, lines 15–26: continuous tracks, fixed nonoverlapping chunks, whole-window filters, kilometre-to-metre conversion and subtraction of the final observed position. Point out explicitly where cohort selection sees future measurements.
2. `scripts/forecast_flow_pilot.py`, lines 6–17: selection indices and conditioning. Six states × (x, y, relative time) make 18 conditioning values. Future residual has six positions × two coordinates = 12 values. The constant-velocity forecast uses the final five-second displacement times steps 1 through 6; every policy retains both required states.
3. Same file, lines 24–37: model has 12 noisy residual coordinates + 18 history values + one flow time = 31 inputs; two hidden layers of width 128; 12 output velocities. Let r=(future−CV)/100 and z be standard Gaussian noise. At random flow time t, x_t=(1−t)z+t r. The supervised velocity target is r−z. MSE trains v_theta(x_t,history,t). Flow time is a noise-to-data interpolation coordinate, distinct from physical forecast time.
4. Same file, lines 38–44: load the best validation-loss checkpoint, start twenty independent Gaussian states per history and integrate twenty Euler updates x←x+v/20. Convert back to metres and add CV. The model predicts a distribution of residual paths, not optical flow between video frames.
5. Same file, lines 45–50 and `scripts/audit_forecast_pilot.py`: sample mean gives the point forecast. ADE averages position errors over six times; FDE uses +30 seconds. Best-of-20 uses the true future to choose a sample; it is unavailable as a real decision rule. Show marginal energy-score computation separately.

Safe local commands (no training or network):

```sh
.venv/bin/python -m unittest discover -s scripts -p test_forecast_pilot.py
.venv/bin/python scripts/audit_forecast_pilot.py
```

## Questions to practice aloud

- Why is a generative model interesting if CV already wins? Because uncertain branching futures motivate distribution prediction; this pilot has not established that advantage and requires better evidence.
- Is change-focused retention learned? No. It is a deterministic retrospective rule over observed displacement changes; each forecasting model is trained separately.
- Does this demonstrate dialogue or long-term visual memory? No. It studies compressed numeric history over a short window. The separate memory pilot supplies motivation and limitations, not a fused result.
- Can a sample distribution have better marginal energy score but worse mean ADE? Yes. They evaluate different forecast properties; the sample mean also need not minimize Euclidean-distance loss. This is not a calibration claim.
- Why not add Gemini/diffusion now? The selected Slot A priority is explaining a working pipeline, baseline and result. Additional model comparisons remain planned and subject to existing budget/protocol gates.
- What would you change next? First define a prefix-eligible evaluation cohort and a fresh split; then expand independent training days and seeds before interpreting a history-selection effect. Do not tune on the already inspected test set.

## Review gates

Before slides: preserve negative-result wording; cite FlowATC as inspiration, not reproduction; include selection-cohort limitations; confirm scope acceptance or use approved memory fallback. Before a new experiment: version the protocol, specify a fresh holdout and change one scientific question at a time. Before any paid tuning: verify cumulative cost within the remaining $5 allowance. Independent human review and personal understanding remain required; an automated audit is not a substitute.
