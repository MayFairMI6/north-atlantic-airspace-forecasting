# Rehearsal notes for the Slot A deck (v3)

Practice material only. The course rule is no notes, no script and no reading from the slides, and you present from the submitted PDF. Everything below is checked against the saved results and code; where something was **not tested**, the answer says so, because the Q&A rubric rewards reasoning and an honest "I did not run that".

Deck: `FlowATC_Selective_History_Slot_A.pdf` (slides 1–14 main, 15 appendix divider, 16–61 appendix A1–A46).

## 1. Pacing (10 minutes, then 6 of Q&A)

| Slide | Message to land | Time |
|---|---|---|
| 1 | Title only. Say the question in one sentence over it. | 0:00–0:10 |
| 2 | Which six of twelve? What the comparison tests; budget = retained inputs. | 0:10–0:40 |
| 3 | We build on FlowATC: same flow-matching objective, a much smaller residual network, an equal-budget question. Two FlowATC experiments (coarser sampling: 157 → 84 ms, +4.9% best-of-20 error; shorter history: flat to 21 of 43, no speedup), then the one-sentence link. Keep to about 35 s. | 0:40–1:10 |
| 4 | Three ways to choose, what is kept the same, JFK split sizes, cohort caveat. Motion score: displacement into vs out of each candidate, immediate time neighbours on the same recorded track, computed before choosing six. | 1:10–1:50 |
| 5 | CV residual; the target is the position correction divided by 100 m (dimensionless); each of the 20 noise draws takes 20 Euler steps and gives one six-point path; rescale to metres, add CV, average the 20 positions at each time. ADE = mean of the six time-specific errors, FDE = the +30 s error. Order: inputs are selected first (slides 4 and 8), the model then generates the 20 paths, slide 13 combines them. | 1:50–2:40 |
| 6 | Window 145 from retained positions to score. Say it is a favourable example for flow. | 2:40–3:15 |
| 7 | Preliminary pilot, JFK surface cohort: constant velocity had lower position error than every learned policy on the same 667 test windows (22.18 m vs 24.28 m for recent flow). | 3:15–3:50 |
| 8 | Two ways to choose four older positions from one motion score: deterministic change selection (highest four) vs motion-weighted random (four smallest exponential keys). Say: first we choose the six inputs; the model then generates 20 paths that share that history; slide 12 combines the paths. Both randomized policies trailed recent history (surface 24.96 vs 24.46 m). The detailed seed check (recent best in 10/10 reruns; 0/30 beat CV) stays in A2. | 3:50–4:30 |
| 9 | Matched benchmark, later terminal cohort: constant velocity vs compact residual flow vs a FlowATC-style block-causal Transformer (residual). Held fixed: six recent positions and timestamps, 30 s 3D targets, 211/125 flights, 1,500 updates, three seeds, 20 paths. Departures: compact 283.26 vs Transformer 332.16 m (48.90 m lower; 30.44 to 66.80); arrivals 112.13 vs 109.30 (interval spans zero). Independent implementation, 24,466 vs 34,275 parameters, inspected flights, one airport. | 4:30–5:20 |
| 10 | **Move to a separate experiment: airborne terminal departures.** Smoothing: flags 98.6% → 51.5% (85 later departures), but coverage gap 9.33 → 27.01 pp (separate 104). Different cohorts. | 5:20–6:00 |
| 11 | The correction, one equation: smoothed draw + A·z·sin(πt/30). z from the rank of the raw draw. Mean fixed (scores sum to zero); cutoff and +30 s fixed (sine is zero). The project forecaster generates the draws using the FlowATC objective. The correction is applied afterward. Say: "Average five times within each path, then rank the twenty paths." | 6:00–7:00 |
| 12 | Results: gap and flags, raw → corrected, at Heathrow, Schiphol, Frankfurt 1 and 2. Dwell on later Frankfurt (18.12 → 8.61 pp; 98.33% → 73.30%; all six dates; 71.7% vs 72.3% retained). One sentence on frozen Heathrow. **Flex slide.** | 7:00–8:00 |
| 13 | Reading the 20 paths: weight each path by its neighbours’ support, s_i = sum of exp(−d_ij/2h), w_i = s_i/sum s, p-hat(t) = sum w_i p_i(t). Say aloud: paths with more support from their neighbours get more influence. Later arrivals 118.45 → 117.07 m (0.16 to 2.63 lower); departures 271.31 → 271.86 m (spans zero). Modest arrival gain, no gain across phases. Separate from slide 8’s exponential keys. Weights act after generation: all six times including +30 s, one weight per path reused at every time, no observed future. **Flex slide.** | 8:00–8:50 |
| 14 | Scope: widest interval 83.77% vs 90.48% target; 73.30% still flagged; mean and +30 s preserved by construction; gain is between the endpoints. | 8:50–9:40 |

Total 9:40. If you run long, shorten slides 12 and 13. Never cut the caveats on slides 4, 7, 9, 10 or 14. Backup for Q&A (A1–A46): A1–A2 surface run and seeds; A3–A5 random selection, selector pseudocode, timer argument, terminal follow-up; A6–A7 density weighting; A8–A14 surface checks (geometric median, baselines, kinematic, three-airport summary and table, direct regression, transfer); A15–A17 JFK terminal summary and architecture benchmark; A18–A21 terminal history, dates and horizons, rule, altitude ablation; A22–A26 smoothing and blend corrections; A27–A31 smooth-spread correction in full, amplitude selection, Heathrow and Schiphol, Frankfurt, metric definitions; A32–A34 Heathrow video; A35–A36 actual-time study; A37–A38 weather and turbulence; A39 Grid-Coded RAG; A40–A44 video-QA diagnostic, Gemini cited frames, Qwen frame retention; A45 caveats; A46 references.

**Comparison with two-point constant velocity: name the cohort and say "lower position error on the same test windows."** On the JFK surface cohort, constant velocity had lower average error on the same 667 test windows (22.18 m vs 24.28 m for recent flow). On the later terminal departures (85 flights), the recent-history flow-corrected forecast had lower average three-dimensional error on the same test windows (271.31 m vs 501.34 m; later arrivals 118.45 m vs 150.91 m). Do not merge the two cohorts into one statement.

Open Q&A with: "The strongest objection is that CV wins, so I cannot yet claim retention matters above the baseline; I can show where the evidence stops." Then let them ask.

## 2. Exact replay commands (read-only, no GPU, no network)

Run from `/Users/mayfairmi6/Downloads/generativeai_project`.

**Heathrow, saved case `heathrow_006`** (verifies all eight arms and both CV metrics; checked again on Nov 12, `all_passed: true`):

```sh
.venv/bin/python scripts/report_shared_budget.py \
  --data outputs/shared_memory_budget \
  --run outputs/shared_memory_budget/run_584920 \
  --verify-only --case heathrow_006
```

**JFK, saved window 145** (prints retained indices, the CV path, the mean of the 20 samples, the realized future, ADE/FDE and best-of-20):

```sh
.venv/bin/python outputs/nov13/flowatc_deck_v3/replay_jfk_window.py 145 recent
```
Expected: CV errors 6.9 / 15.5 / 25.8 / 37.4 / 50.2 / 64.8 m (ADE 33.43, FDE 64.81); mean forecast 9.8 / 19.7 / 28.5 / 34.9 / 46.7 / 55.9 m (ADE 32.55, FDE 55.90); best-of-20 ADE 19.94 m. Swap the last argument for `uniform` (spaced) or `event` (change-selected).

**JFK geometric-median check** (reproduces `jfk_geometric_median_v1/results.json` byte for byte; checked Nov 12). `--out` is the path of the results file it writes, so give it a fresh path:

```sh
.venv/bin/python scripts/score_jfk_geometric_median.py --out /tmp/jfk_median_replay.json
cmp /tmp/jfk_median_replay.json outputs/forecast_pilot/jfk_geometric_median_v1/results.json
```

**JFK terminal 3D scores from the saved arrays** (read-only; matches the report: fresh arrivals 20.84 → 12.45 m vertical and 118.45 → 116.43 m 3D, fresh departures 30.16 → 45.43 m and 271.31 → 276.74 m):

```sh
.venv/bin/python outputs/nov13/flowatc_deck_v3/replay_jfk_hybrid.py
```
The full rerun (`scripts/run_jfk_hybrid.py --out <fresh dir containing protocol.json>`) rebuilds the cohorts from the raw archive and retrains the dedicated horizontal model, so use the saved-array replay for rehearsal.

**Unit tests and audit for the JFK pipeline** (from `outputs/forecast_pilot/CODE_REVIEW.md`):

```sh
.venv/bin/python -m unittest discover -s scripts -p test_forecast_pilot.py     # 2 tests, OK on Nov 12
.venv/bin/python scripts/audit_forecast_pilot.py                               # 29 checks, passed Nov 12 (audits the frozen code_snapshot, see 3.1)
```

## 3. Code map

### 3.1 JFK forecaster: archived runner for historical references, live script for current code

Use `outputs/forecast_pilot/run_584141/code_snapshot/forecast_flow_pilot.py` (the byte-identical archived runner the audit loads) when citing the frozen run and `CODE_REVIEW.md`. Use `scripts/forecast_flow_pilot.py` when walking through the code as it is now; it adds the `prepare_history()` helper, so its lines shift.

| Step | Archived runner | Live script | What to say |
|---|---|---|---|
| Input selection `indices()` | 6–11 | 6–11 | Recent = `arange(6,12)`. Spaced = `[0,2,4,6,10,11]`. Change-selected scores each earlier point by the norm of the change between the step into it and out of it (`np.diff` of the displacements), takes the top four, adds 10 and 11. Past-only. |
| Conditioning and CV | 12–16 (`prepare`) | 12–19 (`prepare_history`) | Per kept position: x/100, y/100 and time/60 → 18 numbers. CV = (last − previous position) × k, k = 1…6. |
| Residual target | 12–16 (`prepare`) | 22–26 (`prepare`) | `residual = (truth − CV)/100`, flattened to 12 values. The only place the future enters training. |
| Network | 28 | 38 | 31 → 128 → 128 → 12 with SiLU; 22,156 parameters. 31 = 12 noisy residual + 18 history + 1 flow time. |
| Flow loss | 32–33 | 42–43 | `z ~ N(0,I)`, `t ~ U(0,1)`, `x_t = (1−t)·z + t·target`, loss = MSE(model([x_t, cond, t]), target − z). Batch 128, AdamW 1e-3, clip 1. |
| Checkpoint | 34–37 | 44–47 | Every 100 steps: fixed-noise validation flow loss; keep the best. A loss, not a validation ADE. |
| Euler sampling | 38–44 | 48–54 | 20 draws per window, 20 steps: `x = x + model([x, cond, j/20])/20`; then ×100 and add CV. Sampling seed 41. |
| Metrics | 45–50 | 55–60 | ADE/FDE of the sample mean, best-of-20 (`minADE20`), marginal energy score (includes self-pairs). |

**Historical reproducibility.** The audit checks and loads the [original forecasting script](../../forecast_pilot/run_584141/code_snapshot/forecast_flow_pilot.py) using the original protocol hash. All 29 checks passed. The live helper and frozen runner produce identical preprocessing arrays across all 1,315 windows and all three policies. The table above uses live-script line numbers. [Archived code walkthrough](../../forecast_pilot/CODE_REVIEW.md)

Supporting files: `scripts/build_forecast_windows.py` lines 15–26 (tracks → fixed non-overlapping chunks, whole-window filters, km→m, subtract last observed position); `outputs/forecast_pilot/code_data_audit.json` (29 grouped checks, same-agent review).

### 3.2 Heathrow visual forecaster (pixels)

| Step | Where |
|---|---|
| Frozen ResNet18 features | `scripts/visual_forecast_pilot.py:35` |
| Selector `select_history` (recent / spaced / feature change) | `scripts/shared_visual_memory.py:31` |
| Causality checks `validate_input` | `scripts/shared_visual_memory.py:104` |
| Slot packing `forecast_features` | `scripts/shared_visual_memory.py:125` |
| Network `make_network` | `outputs/shared_memory_budget/run_584920/code_snapshot/shared_budget_forecast.py:13` |
| Tensor packing | same file, line 35 |
| Euler loop | same file, line 119 (20 steps) |
| Replay and audit | `scripts/report_shared_budget.py`; walkthrough in `CODE_WALKTHROUGH.md` |

### 3.3 JFK geometric-median check

`scripts/score_jfk_geometric_median.py`: `geometric_median()` (line 19) runs modified Weiszfeld updates on each [sample, coordinate] cloud and certifies the optimum to 0.00001 m; `objective_gap()` (line 44) is that certificate; `compare()` (line 68) pairs the track-level bootstrap; `main()` (line 84) checks the frozen window hash, reproduces the published mean and CV metrics, then writes the results file. The median is computed independently at each of the six horizons from generated positions only; the observed future enters scoring only.

### 3.4 JFK terminal 3D hybrid

`scripts/run_jfk_hybrid.py`: `hybrid()` (line 20) copies the full-flow forecast and replaces only the altitude column, so the east–north forecasts are identical by construction; `validate_route()` (line 40) picks, per phase, the altitude method with the lowest vertical ADE on the original validation flights (smoothed CV for arrivals, flow for departures); `evaluate()` (line 51) scores aggregates, per source date and at +5, +15 and +30 s with paired flight bootstraps; `horizontal_model()` (line 82) trains the exploratory dedicated model; `main()` (line 141) checks the original test reproduces exactly from the frozen checkpoint, requires the fresh dates to follow all original dates and asserts the flight IDs are disjoint. `scripts/forecast_jfk_3d.py`: `cv_fit()` (line 206) is the six-observation least-squares altitude slope anchored at the last observed position.

## 4. Studies and sources, and the different questions they answer

| Study | Data and unit | Question it answers | What it cannot say |
|---|---|---|---|
| JFK tracks | ADS-B surface tracks, metres, 667 test windows, +5…+30 s | Equal-budget retention policy | Anything about all operational prefixes (cohort filters used the future) |
| Three airports | Same kind of tracks, 4,840 windows, nine fresh dates | Does the retained count or the policy matter elsewhere? | A locked confirmatory test (dates were scored in follow-ups) |
| JFK median check | Same 667 windows, 20 saved samples each | Does summarizing the samples by a geometric median instead of the mean close the gap to CV? | Calibration; why CV still wins; anything beyond one fitted seed and one test hour |
| JFK terminal 3D | 77 arrivals and 85 departures on four fresh dates (original test 58 and 61); metres | Does the best altitude forecast depend on flight phase? | Other airports; a case where the phase is unknown; the exploratory dedicated model is not part of the replication |
| Heathrow video | One C-17 clip, camera-relative pixels, 14 windows, ≈3 s | Do retained frames help when two annotated positions are shared? | Metres; generalisation; anything beyond weak labels |
| Heathrow–Schiphol ADS-B | 766 windows, eight dates, metres | Do actual report times fix timing artefacts in a routing rule? | Visual-memory value; serving latency |
| Airborne turbulence | MADIS EDR, coverage scan only | Is a measured target available? | Any forecast result |
| Grid-Coded RAG (Liu et al., published) | Grid-hit % on 62 held-out flights, 0.25° grid, +1 to +5 min | How archive retrieval compares with global Markov and CV in grid hits | Anything in metres; not run here; no independent FAISS gain shown |

## 5. Numbers to know cold

- JFK, ADE/FDE m: CV 22.18/44.06; recent 24.28/48.16; spaced 25.11/49.63; change 25.75/51.27. 667 windows, 82 aircraft, seed 17, 22,156 parameters, 1,500 updates.
- Splits: 371 / 277 / 667 windows from 65 / 68 / 82 recorded aircraft tracks; training day April 9; one contributing hour per split. One recorded track can yield several forecast windows. Each policy was evaluated on the same 667 test windows from 82 tracks. Splits are separated by source day, and the same physical aircraft could appear on more than one day.
- Seed sweep (seeds 1–10, same splits): recent best 10/10; order recent < spaced < change 8/10 at 200 samples, 7/10 at 20; 0/30 fits beat CV. Recent ADE 24.58 ± 0.23 (20 samples), 23.05 ± 0.31 (200). Gap to CV at 200 samples is 0.87 m, about 2.8 seed standard deviations.
- Three airports (4,840 windows): recent two/four/six 42.02 / 41.16 / 40.56 m; six vs two −1.46 m (1.06 to 1.83); CV 33.19 m; six-recent trails CV by 7.37 m. Fixed six: spaced − recent +0.10 m (−0.22 to +0.43); change − recent +0.30 m (+0.05 to +0.55).
- Baselines: JFK straight-line fit 26.47, constant acceleration 23.27, CV 22.18 m. Three airports: CV 33.19, direct regression 38.07, flow 40.56 m. Fresh JFK (2,115 windows): CV 29.83, jerk 31.11, acceleration 31.61, line 33.28 m.
- Heathrow video, px ADE/FDE: track-only 5.61/7.09; CV 6.99/10.06; recent 7.28/9.15; feature change 7.65/10.31; spaced 9.33/10.67; current-only 11.89/17.93. 14 windows; 7 wins each; gap flips sign if one window is dropped (−0.72 to +0.18 px). `heathrow_006` ADE: track-only 3.04, CV 4.80, recent 12.38, feature change 13.45 px.
- Actual times (766 windows): dispatches 453 → 117 (−74.2%); ADE 46.94 → 43.98 m; actual-time CV 32.22 m; routing with that fallback 32.70 m (+0.48, interval −0.57 to +1.53).
- Geometric median (recent history, same 667 windows × 20 samples): ADE 22.18 m CV, 24.28 m sample mean, 24.77 m median; median − mean +0.49 m (paired 95% +0.29 to +0.70); spaced +0.49 (+0.31, +0.67), change-selected +0.54 (+0.35, +0.76); the median lowered distance to its own samples by 0.25–0.26 m; it had lower ADE in 270 of 667 windows (recent); the gap grows from +0.09 m at +5 s to +1.22 m at +30 s.
- JFK terminal 3D, fresh test (77 arrivals, 85 departures; ADE over +5 to +30 s, metres): arrivals vertical 20.84 → 12.45, 3D 118.45 → 116.43 (−2.02; paired 95% −3.09 to −0.86; better on all four dates); departures vertical 30.16 → 45.43, 3D 271.31 → 276.74 (+5.42; +2.88 to +8.23; worse on all four dates; 3D error at +30 s 560.46 → 572.18, +11.72). Both phases beat all-axis CV in 3D ADE (arrivals 150.91 and 149.32; departures 501.34 and 504.24). Original test (58 and 61): arrivals 125.93 → 123.45, departures 238.64 → 239.03. Validation vertical ADE: arrivals CV 18.22, smoothed CV 8.82, flow 21.29; departures 30.54, 37.25, 27.14. Exploratory dedicated horizontal model: fresh arrivals 106.59 (−9.84 vs the hybrid, 95% −19.08 to −1.17, better on 3 of 4 dates), departures 299.25 (worse); 22,924 vs 24,466 parameters, one seed.
- Weather: +0.019 m ADE (−0.158 to +0.150 m); 19 gust-matched windows.
- Gemini QA backup: 4/4 vs 0/4 substantive answers; 0/4 strict two-state citations in both arms; four recordings.
- Liu et al. (published grid hits, 62 flights, 0.25° grid): Top-1 at +1 min 70.97% hybrid and global Markov, 80.65% CV; Top-5 at +5 min 56.45% with deterministic lookup, 37.10% without. Not metres; I could not reopen the paper site, so these are from the project's verified claims.

## 6. Q&A bank by rubric category

### Code
1. *Open the file where the sampling loop lives.* `forecast_flow_pilot.py` lines 48–54. Load the best-validation checkpoint; repeat each window's conditioning 20 times; start from `N(0,I)` in 12 dimensions; 20 Euler steps of size 1/20 with the network's velocity; reshape to six x/y points, ×100, add CV. The truth is not used until the metrics at line 55.
2. *Where do the future positions enter?* Training uses them to construct the residual target, which supplies the flow loss. Sampling uses the observed conditioning and noise. The audit perturbed future labels and verified identical conditioning and constant-velocity predictions.
3. *Where is the selection made and what does it see?* `indices()`, lines 6–11, on the 12 observed positions only. Change-selected scores point *i* by the norm of (step into *i*) − (step out of *i*).
4. *Why are the latest two positions always kept?* They define the CV path, so the residual target is identical across policies and the comparison isolates the other four slots.
5. *What does the energy score compute?* Mean sample-to-truth distance minus half the mean pairwise sample distance, per forecast time, averaged. Marginal, 2-D, with self-pairs. It does not establish calibration or temporal dependence.

### Design choices
1. *Why a CV residual?* It gives the network a simple motion reference so it learns the departure from straight-line motion. I did **not** test a model without it, so I cannot quantify its contribution. The direct-regression control uses the same residual.
2. *Why a small MLP, not FlowATC's Transformer?* There are 371 training windows; FlowATC trains on about 1.15 million. A 22,156-parameter MLP fits the data scale, and every arm uses the same capacity. Our JFK observations are on a regular 5 s grid, so no time-delta embedding was needed. This is not a reproduction of FlowATC.
3. *Why one model per policy?* Each policy changes which slots are filled, so each needs its own fit under matched capacity, seed, steps and checkpoint rule.
4. *Why report the mean of 20 samples rather than best-of-20?* Best-of-20 uses the realized future to choose, so it is not a forecast. It is shown only as coverage.
5. *Why 20 samples and 20 Euler steps?* Fixed before the run, following FlowATC's 20-step sampler. I tested the sample count (20 vs 200) but not the step count.
6. *What did you try and abandon?* Within this talk: best-of-20 as the headline (rejected as unfair), and the visual four-frame comparison as evidence of benefit (it did not show one). Do not invent earlier variants that are not in the logs.

7. *How does your work relate to retrieval-augmented forecasting?* Different step in the pipeline. I choose which observations from the current track to keep; Liu et al. retrieve transition records from a historical archive at inference (deterministic graph lookup plus FAISS retrieval, fused with a global Markov prior). Slide A39 shows both. They are complementary, not competing, and I did not run theirs.

8. *Why not report the geometric median instead of the mean?* I did, post hoc, on the same samples: ADE rose 0.49 m (recent), so the mean stays the point forecast. The mean minimises squared distance to the samples; the median minimises Euclidean distance, which looked like the natural match for ADE. It fit its own samples better (0.25–0.26 m) and the observed track worse.

9. *Why replace only the altitude?* To isolate it. The hybrid reuses the identical east–north forecasts, so horizontal error is the same and any change in 3D error comes from altitude alone.
10. *Why did the validation set pick different methods by phase?* On the original validation flights a constant-rate fit gave 8.82 m vertical ADE for arrivals against 21.29 m for flow, while flow gave 27.14 m for departures against 37.25 m. A plausible reading is that descents are close to steady while climbs change rate, but I have not tested that explanation.

### Fundamentals
1. *What does the loss penalise?* Squared error between the network's velocity and `r − z`, the time derivative of the straight path `x_t = (1−t)z + t·r`. Averaged over noise and flow time, the minimiser is the expected velocity given `(x_t, history, t)`.
2. *What is the "noise schedule" here?* There is none beyond the straight interpolation with uniform `t`. The path is linear; `t` is sampled uniformly during training and the Euler grid is uniform at inference.
3. *Flow time versus forecast time?* Flow time `t ∈ [0,1]` runs from noise to a residual inside the generator. Forecast time is physical, +5…+30 s, and is the index of the six output positions.
4. *Why does the sample count change ADE when the weights are fixed?* The mean of N samples has expected squared error ‖μ − truth‖² + tr(Σ)/N. More samples remove Monte-Carlo variance but not the bias. Recent ADE fell from 24.58 to 23.05 m between 20 and 200 samples, still above CV.
5. *Why generative at all if CV wins?* Because uncertain, branching futures motivate distributions. This project does not show that advantage: direct regression achieves lower point error, and sample quality was not evaluated beyond a marginal energy score.
6. *ADE versus FDE?* ADE is the mean Euclidean error across the six times; FDE is the +30 s error. A method can lose ADE and win FDE (Heathrow recent: ADE 7.28 vs CV 6.99, FDE 9.15 vs 10.06 px).

### Counterfactuals
1. *Double the batch size?* Not tested. Batch 128 is already a third of 371 windows, so doubling approaches full-batch; I would expect less gradient noise and no change in the ranking, but I have no run to show it.
2. *Remove the CV residual?* Not tested. Prediction: the network must also learn the straight-line component from 371 windows, so I would expect worse error, but that is reasoning, not a result.
3. *Keep two or four positions instead of six?* Tested at three airports: 42.02 / 41.16 / 40.56 m for two / four / six recent positions, so more retained positions helped.
4. *Train longer?* A partial 5,000-update CPU run (four seeds) did not improve recent (23.40 ± 0.44 m at 200 samples).
5. *Different seed?* Ten seeds: recent best 10/10; the order below it flips in two or three seeds.
6. *Add local labels?* One labelled day per airport improved flow from 43.72 to 39.39 m ADE (4,358 windows) but CV stayed at 36.30 m.
7. *Give the model real timestamps?* That is the next test. The actual-time study changed only the routing rule and CV, not the learned model.

8. *What would an archive experiment look like here?* Query a training-only archive at a fixed retrieval budget, then compare the archive-conditioned forecaster with the same track-only forecaster, a training-only transition prior and actual-time CV on identical held-out surface windows, scored in metres. It is a proposal; I have no result for it.
9. *Did retrieval help in Liu et al.?* Their +1 min Top-1 grid accuracy was 70.97% for both the hybrid and global Markov and 80.65% for CV; removing deterministic lookup cut +5 min Top-5 from 56.45% to 37.10%. The authors did not establish an independent FAISS benefit or a gain over global Markov. Those are grid-hit percentages, so I do not compare them with my metre errors.

10. *What if the phase is not known?* The rule cannot be applied. Applying the fixed hybrid to everything gives pooled fresh 3D ADE of 200.54 m against 198.66 m for full flow and 197.70 m for the phase rule, so the phase matters.

### Data
1. *How many examples and where do they come from?* JFK: 371 / 277 / 667 windows, 65 / 68 / 82 aircraft, one contributing hour per split, training April 9. An extra April 2 file yielded no eligible windows.
2. *How do you know there is no leakage?* Splits are by day; numeric track IDs do not overlap across splits; windows are non-overlapping chunks. The 29-check audit reconstructed all 1,315 windows from raw files. Caveats: physical aircraft may recur across days, windows within a track are correlated, and the review was same-agent, not independent.
3. *Is the test set clean?* Inputs are past-only, but the cohort filters examined future altitude, speed, interpolation and jumps. The result describes a retrospectively filtered, low-speed cohort.
4. *Why does a day split matter?* Neighbouring windows from one track are nearly duplicates; a random window split would leak.
5. *Three airports?* Nine training airports, Atlanta and Boston for validation; Dallas/Fort Worth, Miami and Seattle for test, nine previously unused dates, 4,840 windows.
6. *Heathrow video?* Train Taipei and Dubai (20 windows), validate Toronto (14), test one inspected C-17 recording (14 overlapping windows). Labels are weak and camera-relative.
7. *Heathrow–Schiphol ADS-B?* adsb.lol archive prefixes, eight dates, 204 + 562 windows.

### Numbers
1. *How many seeds, what is the spread?* Primary run: one seed. Post-hoc sweep: ten. Recent 23.05 ± 0.31 m at 200 samples versus CV 22.18 m, so the gap is about 2.8 standard deviations and no fit beat CV (0/30).
2. *Is the recent–spaced gap larger than noise?* Spaced minus recent ranged 0.09 to 2.14 m across seeds; recent led 10/10, but the full order held 8/10, so the lower two are less stable.
3. *Is six versus two real?* 1.46 m (interval 1.06 to 1.83 m) over three airports; intervals resample days and tracks with seeds held fixed.
4. *Does the Heathrow ranking hold?* No. Recent and feature change each win seven windows and the 0.37 px gap changes sign if one window is omitted.
5. *Is 46.94 → 43.98 m a real gain?* The interval for −2.96 m is −4.23 to −1.79 m. But actual-time routing versus nominal CV is −0.55 m (−1.31 to +0.20): uncertain.

### Limits
1. *Strongest objection?* CV beats every learned policy, so retention cannot be shown to matter above the baseline. The retained-count and airport results qualify, not overturn, that.
2. *What would you run next?* Give the learned forecaster the actual report intervals, hold the budget at six, and compare with actual-time CV on fresh tracks. For video: independently reviewed tracks from unseen recordings.
3. *Budget fairness?* The budget counts retained positions. The change selector reads the whole prefix, so acquisition and encoding cost are not compared.
4. *Why might CV be so strong?* Low-speed surface tracks are close to straight over 30 s, and the learned residual adds variance with little data. This is an interpretation, not a tested result.
5. *Does the video result say frames are useless?* No: one clip, 14 windows, weak labels. It says no benefit was demonstrated.
6. *Is retrieval the next step?* It is a distinct later test; the nearer one gives the learned model actual report intervals at a fixed budget. Archive retrieval changes what information reaches the forecaster, not which current observations are kept.
7. *Weather?* No measurable effect (+0.019 m) with 19 gust windows; this does not show weather is irrelevant. A turbulence study needs measured EDR and independent encounters.

## 7. Things not to say

- Do not call extra flow samples "reasoning" or "rollouts" in the AI sense.
- Do not say the hybrid improves departures: it made them worse on all four fresh dates. Do not present the dedicated horizontal model as a result: it is exploratory, one seed, evaluated after the replication triggered it.
- Do not say the median is a better forecast, or that it explains the gap to CV: it made ADE worse, and the cause of the gap is open.
- Do not say flow matching beat CV, or use best-of-20 as a win.
- Do not describe the seed sweep as confirmatory; it is post-hoc.
- Do not mix pixels (Heathrow video) with metres (ADS-B).
- Do not say FlowATC was reproduced; this is a compact residual MLP using its objective.
- Do not present the Gemini QA result as forecasting evidence.
- Do not say CV is the strongest reference in the video experiment: track-only flow beat it there.
- Do not compare Liu et al.'s grid-hit percentages with metre errors, or say archive retrieval improves forecasts: that comparison is a proposal and the paper itself did not isolate a FAISS gain.

## 8. Terminal departures: correction and results (added Nov 12, from the project owner’s brief)

**The equation.** For coordinate a (east, north, altitude), rank each of the 20 raw draws by its average predicted displacement over +5 to +25 s; zero-based rank r gives z = Φ⁻¹((r + 0.5)/20). Corrected draw = smoothed draw + A_a · z · sin(πt/30), t in seconds after cutoff, A_a an axis-specific amplitude in metres fitted on local validation.

**Two invariants.** Scores sum to zero across draws, so the mean is preserved at every horizon. The sine is zero at the cutoff and +30 s, so the cutoff position and every endpoint are preserved. It adds spread at intermediate times, including +5 s where the smoother collapses the ensemble. Whether that helps is answered only by the held-out results.

**Two contributions.** FlowATC motivates the conditional flow-matching forecast. The rank-based smooth-spread correction is this project’s postprocessing experiment.

**Selection and transfer.** Amplitudes were chosen on local validation dates (lowest coverage gap subject to a flag-reduction constraint). Heathrow half-benefit 25/300/25 m; Schiphol 150/150/25 m. Frankfurt used those frozen settings, no retuning; the second block shares no flight IDs with the first.

| Cohort | Gap, raw → corrected (pp) | Flagged draws, raw → corrected |
|---|---:|---:|
| Heathrow, 307, local setting | 22.52 → 13.04 | 99.48% → 92.74% |
| Schiphol, 98, local setting | 30.67 → 19.31 | 99.64% → 95.97% |
| Frankfurt first, 122, frozen Schiphol | 23.17 → 11.94 | 98.89% → 81.56% |
| Frankfurt later, 135, frozen Schiphol | 18.12 → 8.61 | 98.33% → 73.30% |

Later Frankfurt: both gains on all six dates and every leave-one-date-out check; 71.7% of smoothing’s flag reduction retained (72.3% on the first block); widest interval covered 83.77% against 90.48%. Frozen Heathrow reduced flags on both blocks; its primary coverage effect was uncertain and its all-horizon gap worsened. Earlier JFK cohorts: smoothing 98.6% → 51.5% flags on 85 later departures; 9.33 → 27.01 pp gap on a separate 104. Blend corrections on 91 JFK departures: 7.36 → 4.68 pp and 95.38% → 82.31% (looser); 9.49 pp and 59.40%, 60.7% retained (stricter).

**Likely questions.** *Why do the mean and endpoint stay fixed?* Scores sum to zero; sin(π·30/30) = 0 (A27). *Where do future labels enter?* Only to choose A on validation dates; the correction itself uses the 20 raw draws (A28). *Is this calibration?* Marginal coverage and diagnostic flags only; joint path energy is separate (A31). *Independent evidence?* Two Frankfurt blocks, one archive, one frozen checkpoint: replication within that setting. *Is it safe?* The flags are diagnostic thresholds that also flag observed tracks; nothing here is a safety result.

**Do not say:** that the correction improves the point forecast (mean and +30 s are unchanged by construction); that it is calibrated or safe; that Frankfurt is independent data; that the Heathrow setting transferred cleanly; that the 85-departure flag result and the 104-departure coverage result come from one cohort.

## 9. Fresh untimed Gemini comparison (A41–A43, added Nov 13)

Evidence about visual frame selection and citation grounding, not about forecasting. Keep it apart from the Heathrow pixel-space forecast (A32–A34).

**Result to lead with.** Strict grounding, four-frame history, three new clips (Berlin Brandenburg, Düsseldorf, Copenhagen): recent 0/3, automatically selected 2/3, reviewed 3/3. Both states available 0/3, 2/3, 3/3; substantively correct 1/3, 3/3, 3/3; correct abstentions 3/3 in every arm. A correct description earns the strict score only when it cites a frame from each frozen evidence group.

**How the three inputs are built** (`run_gemini_fresh_untimed.py`, `make_requests`). The last two frames of each clip are the current pair, shared by every arm. Recent = the four frames immediately before them. Selected = `select_history(..., 4, 'feature_change')`: the four largest adjacent changes in normalized gradient-orientation histograms (grayscale, 128×128, 8×8 cells, 9 orientation bins), computed on the history only and chosen before the question. Reviewed = frame IDs frozen in `references.json` by an assistant who looked at the clips, supplying both states at the same budget; not deployable. Frame IDs are opaque and the runner overwrites the per-frame label with "Frame <id>.", so no timestamps reach the model; order supplies chronology. System text: answer only from the frames, cite IDs, cite both moments for a comparison, answer `unknown` with no citations when the evidence is insufficient.

**How citations are validated** (`payload_for`, `read_answer` in `gemini_haneda.py`). The response schema limits `citations` to at most two IDs drawn from the six supplied frames. `read_answer` requires a complete (STOP) response, exactly the three fields, no duplicates, only supplied IDs, and agreement between abstention and citations (`unknown` plus empty array, or `supported` plus at least one ID). All 18 responses passed. The strict score is applied afterwards against the frozen evidence groups; I re-derived it from the cited IDs (`make_gemini_figures_v3.py`) and it matches `evaluation.json`.

**Examples.** Düsseldorf and Copenhagen: selected history cited one early and one later frame (25 s and 38 s; 21 s and 38 s), both strict passes. Berlin: selected history described the runway-to-climb change correctly but cited the 22 s frame, outside the frozen early group, so it is a strict fail and the primary score stays 2/3. Post-run observation only: that frame shows the gear on the runway and a nearly level visible fuselage with the nose hidden by a window pillar; accepting it would raise selected to 3/3. Recent history at Copenhagen cited a frame outside both groups and a later frame.

**Continuity.** One-second sample screen: Berlin's last three transitions were flagged (the pan brings bright sky, a roof edge and window structures into view; the same aircraft stays traceable); no flags at Düsseldorf or Copenhagen. A native-frame screen did not complete, so this is a sampled check.

**Cost.** Reservation ceiling $0.229554 for 18 generations; the campaign added $0.1512345; final gross ledger $1.71106125, under the $5 cap.

**Likely questions.** *Why is reviewed 3/3 not a result for your selector?* It deliberately supplies both states; it shows the solver can ground these comparisons given the evidence. *Is selected beating recent significant?* No: three clips, one cutoff each, assistant review. *Why does selected differ from your earlier ResNet18 selector?* This one uses gradient-orientation histograms and is question-independent; the earlier diagnostic (A40) used a different feature set and four recordings. *Does this say anything about forecasting?* No. *Why count Berlin as a fail?* The groups were frozen before frames were selected or Gemini was called; changing them afterwards would be fitting the scoring to the result.

**Do not say:** that selected history is better than recent history in general; that the reviewed arm is a method; that Berlin was 3/3; that this measures trajectory accuracy, streaming eviction or human annotation agreement; that the clips are the same as the earlier six-recording comparison (they are new).

## 10. Slide text policy (Nov 13)

Main slides were cut to a conference-template style: action title, one visual, two or three short call-outs, a one-line source. Detail removed from the main slides is in the appendix or here: FlowATC's own +4.9% minADE@20 and flat minFDE@5 (slide 3); "the budget counts retained inputs, not acquisition cost" is now in the slide 2 footer; the change-score definition (slide 4) is in section 3.1; the Frankfurt 2 date range and the flag/threshold definitions are on A28 and A31; the "best method varies by airport" detail (slide 9) is on A12.

## 11. Supporting papers and where the visual results sit (added Nov 13)

**Keep the visual results in the appendix.** The Heathrow video experiment asks whether adding frames improves a forecast measured in pixels. The Gemini experiment asks whether selected frames support correct answers with citations. The ten minutes go to the numerical forecasting method, the constant-velocity comparison and the Frankfurt replication; a vision slide would take that time. Both visual results stay on A32–A34 and A41–A43.

**Say aloud if you show the three-airport summary (A11, now in the appendix; one supporting paper, one design choice):** "We drew on Amelia’s airport-holdout design to test whether the surface forecaster generalized to airports it hadn’t trained on." Amelia stays a supporting reference; FlowATC is the only research paper named on the main slides. The slide 9 footer carries the credit; the full reference is on A46.

**If asked what motivated a limited visual history:** StreamChat (Xiong et al., ICLR 2025) supports a bounded streaming video memory with multi-round interaction; it is the design inspiration for keeping only a few frames, not evidence for our results. Our visual experiments are separate and small (A32–A34 in pixels; A41–A43 on citation grounding), and neither tests streaming eviction. StreamChat is credited on A41 and A46.

**Do not say:** that StreamChat or Amelia is a second primary paper; that either validates our numbers; that Amelia's results are reproduced here (we use its holdout design and data, with our own model).

## 12. Probabilistic history selection (A3, added Nov 13)

A post-hoc follow-up on the original JFK split, kept apart from slide 7 (the single frozen run, 22.18 / 24.28 / 25.11 / 25.75 m). Slide 2 and the original comparison are unchanged.

**What was randomized** (`run_jfk_random_history.py`). Every learned policy keeps the latest two positions (slots 10 and 11) and four of the earlier ten (slots 0–9). The latest pair gives every method the same recent displacement, the same constant-velocity (CV) path and the same residual target. `history_sampler` draws the four variable slots: *uniform random* gives all ten earlier slots weight 1; *motion-weighted random* gives slot i the weight 1 + (its change in displacement ÷ the mean change over the ten slots). The change in displacement is the length of the second difference of the positions (how much the step into the position differs from the step out of it), the same score the deterministic change-selected rule uses; slot 0 has no score and counts as zero; if every score is zero the weights are equal. Sampling is without replacement, done as exponential races: each slot gets a key Exp(1) ÷ weight, the four smallest keys win, and they are re-sorted into time order. The 18 history inputs are x/100, y/100 and time/60 for the six kept positions.

**What `fit_and_score` does.** Same network (31→128→128→12), 1,500 updates, batch 128, seed fixed per run. For the two random policies the history is redrawn for every training minibatch. Validation averages flow loss over eight fixed history draws and picks the checkpoint by that loss. At test time each stochastic model scores eight history draws on all 667 windows, using the same flow noise for every policy and every draw, so differences between draws come from the history only. Each draw's forecast is the mean of 20 flow samples (20 Euler steps) added to CV; the table reports the average error across the eight draws, then across ten matched training seeds. Averaging the eight predictions together (24.85 m for both random policies) is a separate check that uses several subsets at once and is not the one-history comparison.

**Numbers (metres, average / final displacement error).** Constant velocity 22.18 / 44.06; recent 24.46 / 47.57; spaced 25.24 / 49.40; change-selected 25.67 / 50.25; uniform random 24.96 / 48.72; motion-weighted random 24.96 / 48.73. Across-seed SD 0.24, 0.39, 0.41, 0.21, 0.21. Recent led all ten matched seeds. No random-policy seed-and-draw aggregate beat CV. `make_random_history_v3.py` recomputes the table from `results.json` and asserts these.

**Likely questions.** *Why keep the latest two fixed?* They define the shared motion reference; the four variable slots are the part of the selection experiment that varies. *Why does recent win?* Contiguous recent positions are the most informative about current motion on this split; random subsets spread the budget over older points, which here carried less, but that is an interpretation, not a tested result. *Why does motion weighting not help?* On this split it did not; the weight is one specified rule (1 + normalized change), not a tuned one. *Is this independent evidence?* No: same inspected test split, one weighting rule, SD describes training-seed variation on the same flights. *Does it change slide 7?* No; slide 7's frozen single-run numbers stay primary.

**Terms to keep straight.** *Constant velocity*: the next positions continue at the last observed step. *Constant acceleration* (A9 and A10 discuss it): velocity may change at a fixed rate. *Constant jerk*: acceleration may change at a fixed rate. *Change in displacement* (slide 4, A3): the second difference above, a feature for choosing history. *Acceleration on slide 10*: a diagnostic threshold on a sampled path (5 m/s² horizontal or vertical), unrelated to the constant-acceleration baseline.

**Slide 10 and 11 label checks.** Slide 10's footer defines the coverage gap as the mean absolute gap from target across three coordinates, three interval levels and forecast times from 10 to 25 seconds. Slide 11's first chip reads "Project forecaster: 20 raw draws"; FlowATC supplies the learning objective, the correction is applied afterwards.

**Do not say:** that random selection beat any deterministic policy except spaced and change-selected, or CV; that motion weighting was tested beyond this one rule; that these numbers replace slide 7.

**Three-dimensional history follow-up (Slide 3 and A18).** Same original 119 and later 162 terminal flights, one matched training seed and the same two-point constant-velocity reference. Recent had the lowest mean three-dimensional error for arrivals and departures on both cohorts. On later dates, recent beat spaced clearly for departures (32.48 metres lower, paired 95% interval 9.17 to 55.39). Arrival mean errors were close, and spaced had lower arrival error at 30 seconds (191.25 versus 198.73 metres). Recent beat constant velocity in both phases. This is a post-hoc analysis on previously used test cohorts. [Protocol and results](../../forecast_pilot/jfk_terminal_history_v1/REPORT.md). The separate hybrid comparison is summarized on A15 and detailed in its [original report](../../forecast_pilot/jfk_hybrid_v1/REPORT.md).

The three-dimensional follow-up also tested uniform and motion-weighted selection. The latest two are fixed, four distinct older observations are drawn from pre-cutoff data and returned in time order, and the identical constant-velocity reference is reused. A candidate’s weight is one plus its change in displacement divided by the average change in the window. One gives every position a chance. A change equal to the window average doubles the starting weight, and a flat window falls back to uniform selection. The random seeds are repeatability controls. On later arrivals, motion weighting added 18.55 metres of mean error versus uniform (paired 95% interval 6.56 to 30.30). The departure difference spans zero.

## 13. Slide 8 selector, A4 and A5 (added Nov 13)

**Slide 8** shows the project's own motion-weighted selector (FlowATC supplies only the learning objective). s_i is the size of the change between the step into position i and the step out of it; s-bar is the average over the ten older candidates. Weight w_i = 1 + s_i/s-bar if s-bar > 0, else 1. Key k_i = E_i / w_i with E_i independent exponential, mean one. Keep the four older positions with the smallest keys; positions 10 and 11 are always kept. An average-change candidate has twice the weight of a zero-change one; if every change is zero the rule is uniform sampling. The bar figure is one seeded draw on window 145. Sampled once per forecast; the 20 trajectory draws share that history.

**A4** defines s_i = |(p_{i+1} - p_i) - (p_i - p_{i-1})| for i = 1..9, s_0 = 0 (surface east/north; terminal adds altitude; metres) and gives the pseudocode. **A5** explains why the four smallest keys are weighted sampling without replacement (timers, first ring wins with probability proportional to weight, memorylessness) and shows the 3D terminal follow-up: recent lowest on later arrivals and departures; motion weighting raised arrival error versus uniform by 18.55 m (95% interval 6.56 to 30.30 m higher), departures +7.83 m (-15.19 to +29.29), inconclusive; one training seed, one sampled history per flight.

`make_random_history_v3.py` runs the project's own `history_sampler` against these rules (2D and 3D), checks the weights, the key rule and the chosen positions exactly, simulates 400,000 draws against the theory, and asserts the saved surface and terminal numbers.

## 14. Density analysis of the 20 paths (slide 13, A6, A7; added Nov 13)

**Selection of past observations is not weighting of future trajectories.** The slide 8 selector chooses which past positions the model sees (input selection); the density analysis decides how to combine the 20 generated future paths into a point forecast (output weighting). They act at different ends of the model and are tested separately.

**What is frozen.** Observed history, checkpoint, 20 generated paths per flight, and the two-point constant-velocity reference. Only the rule that turns the same 20 paths into one forecast changes. FlowATC illustrates density at the forecast endpoint and reports best-of-sample errors using the observed future; ours uses all six forecast times and is computed before the future is known. Call it *estimated support from nearby draws*. No exact trajectory likelihood was computed.

**The rules.** For path i, d_ij is the root-mean-square 3D distance to path j over the six forecast times; h is the median pairwise distance in that flight's ensemble; u_i = sum over j of exp(-d_ij^2 / 2h^2). Density-selected draw = the actual draw with the largest u. Density-weighted mean = weights u_i / sum u, one weight per draw at all six times. Geometric median = computed separately at each time, minimizing summed straight-line distance to the 20 positions. The equal-weight mean stays the reference.

**Numbers (later flights; average 3D error / error at +30 s, metres).** Arrivals (77): CV 150.91 / 268.36; equal-weight mean 118.45 / 198.73; density-weighted mean 116.29 / 194.06; geometric median 116.90 / 195.11; density-selected 135.46 / 215.86. Departures (85): 501.34 / 1,124.40; 271.31 / 560.46; 272.77 / 564.57; 274.32 / 568.88; 287.69 / 575.30. The density-selected draw raised average error in all four phase-by-cohort comparisons (later arrivals +17.01 m, interval 12.30 to 21.96; departures +16.38 m, 5.79 to 26.60). Density-weighted mean and geometric median: slightly better on arrivals, slightly worse on departures; every paired 95% interval against the equal-weight mean includes zero. Takeaway: density helps describe the ensemble; the tested weighting rule did not establish a consistent accuracy gain.

**The slide 13 flight.** Original-cohort departure, index 62 of 119, from the frozen draws (`make_density_v3.py` replays the support and matches the saved weights and selected draw exactly). It is illustrative, chosen because density weighting changed its average error most (432.6 to 375.0 m, -57.6 m); the largest change the other way is +42.1 m (flight 110). The difference is horizontal: vertical error is the same, so the figure has no altitude panel. The 20 paths form one fan, not distinct groups, so do not say they split into groups.

**Wider fixed spacing (proposed, not run).** If it comes up: fix the newest point and one earlier point at a prespecified lag while still using the latest two reports for the constant-velocity reference. That isolates the change in history selection. Estimating velocity from the wider pair would also change the baseline and the residual target, so it belongs in a separate comparison. The existing spaced-history arm (positions 0, 2, 4, 6, 10, 11) is a different experiment.

**Likely questions.** *Why not use the density-selected draw as the forecast?* One dense path raised error in every comparison; the mean averages out path noise. *Is this likelihood?* No: it is kernel support among 20 samples, not the model density. *Did weighting help?* Slightly on arrivals, slightly worse on departures, intervals include zero. *Why median pairwise distance for the bandwidth?* It gives each flight a scale from its own ensemble, independent of the test labels.

**Do not say:** that density weighting improved accuracy; that the plotted flight is typical; that the draws split into groups; that this is FlowATC's density figure.

## 15. Exponential-distance weighted mean (slide 13, A6, A7; added Nov 13)

**What it is.** Same observed history, trained model and 20 paths per flight for every method. d_ij is the root-mean-square 3D separation between paths i and j over the six forecast times; h is the median d over distinct pairs in that flight's ensemble. Support s_i = sum over j ≠ i of exp(−d_ij / 2h); w_i = s_i / sum s_k; forecast p-hat(t) = sum w_i p_i(t), one weight per path across all six times. Paths with more support from their neighbours get more influence on the final forecast.

**Why this kernel.** The Gaussian kernel exp(−d²/2h²) and the exponential kernel exp(−d/2h) give the same similarity at d = h (both exp(−1/2)). Beyond h the exponential gives distant paths more influence. The median distance gives each ensemble its own scale, so no coefficient is fitted on the test flights (isolates the decay shape). FlowATC uses a related endpoint-density visualization; this project weights forecasts by agreement across the full path.

**Result (follow-up on previously inspected flights, descriptive intervals).** Later arrivals (77): 118.45 → 117.07 m, 1.39 m lower (paired 95% interval 0.16 to 2.63 lower). Later departures (85): 271.31 → 271.86 m (interval −1.72 to +2.77, spans zero). Original arrivals and every direct comparison with Gaussian weighting span zero. Claim: a modest arrival improvement on these flights, no gain established across flight phases; the equal-weight mean stays the reference. Full table with CV, Gaussian weighting, geometric median and single-path selection: A7.

**Slide 13 flight.** Original-cohort departure 62 (of 119), frozen draws replayed (`make_density_v3.py` matches the saved exponential weights exactly). Chosen because exponential weighting changed its average error most among original flights (432.6 → 402.6 m, −30.1 m); the largest change the other way is +24.2 m (flight 110). It is a departure, so it illustrates what the weights do, not the arrival result; pair it with the cohort numbers on the slide. Differences are horizontal; altitude error is the same.

**Two different exponentials.** Slide 8: exponential random keys choose *which past observations to keep* (input selection). Slide 12: exponential distance decay weights *the future paths already generated* (output weighting). The proposed observation-age half-life (older observations decay in weight) is untested and not part of either.

**Likely questions.** *Is the arrival gain real?* The interval excludes zero on later arrivals only, a post-hoc comparison on inspected flights; departures and the original arrival cohort do not show it. *Why not Gaussian?* Direct comparisons were inconclusive; the point is a scale-matched alternative. *Why median distance?* A per-flight scale without fitting. *Exact likelihood?* No: kernel support among 20 samples.

**Do not say:** that exponential weighting improves forecasts in general; that it beats Gaussian weighting; that the plotted departure shows the arrival gain; that the half-life idea was tested.

## 16. FlowATC experiments on slide 3 (added Nov 13; checked against the paper's section 6.4 and Table 6)

**Coarser sampling.** FlowATC retrained a dedicated model at strides 2, 4 and 8. At stride 2 the model handles fewer observed and future positions: inference time per request fell from 157.07 to 83.57 ms (Table 6; Flow Large, 20 samples, one RTX 4000 Ada), at a cost of +4.9% in best-of-20 average position error (minADE@20). **Shorter history.** Same model, no retraining: the oldest tokens are repeated from the earliest retained observation. The input length is fixed at 43 slots. Best-of-5 endpoint error (minFDE@5) stays essentially flat down to about 21 real observations (under 5% cost) and rises sharply below about 15 (2.6x at 2). Because the input still has 43 slots, the speedup belongs to the coarser-sampling experiment, not the shorter-history one; the authors note repeated padding is mildly out of distribution, so the history numbers are a conservative bound.

**Link to our experiment (say aloud):** "We keep six inputs for every policy and test which six improve accuracy." The timing figures are FlowATC's. We have not measured per-forecast latency for our selectors, so do not claim a speedup for them.

## 18. Benchmark, held-fixed cues, Qwen appendix (added Nov 13; matches the 61-page export)

**What is held fixed (say aloud).** "Same six recent positions and timestamps, the same flights and training schedule, three seeds averaged, 20 generated paths, equal-weight mean. Only the architecture changes." **How the forecast is made.** "Pick the inputs, let the model generate 20 corrected paths from them, average the 20 positions at each time, then score against the observed future." **How to read the baseline.** "Constant velocity beat the learned models on the surface; in the terminal area, with the same kind of model, every learned configuration beat it on this metric and cohort. Say the cohort every time."

**Benchmark facts and caveats (slide 9, A16, A17).** Mean 3D displacement error over six forecast times, later cohort: arrivals 150.91 / 112.13 / 109.30 m (constant velocity / compact residual / Transformer residual), departures 501.34 / 283.26 / 332.16 m. Compact lower than the residual Transformer by 48.90 m on later departures (95% interval 30.44 to 66.80) and 20.73 m on original departures (3.85 to 37.94); later arrivals the Transformer was 2.83 m lower, interval 8.78 lower to 3.42 higher. Seed SD later departures 15.43 vs 47.28 m. The Transformer is an independent implementation from the paper's description (two blocks, 34,275 parameters vs 24,466), not the published model; previously inspected flights; one airport. Best-of-twenty uses the observed future: a diagnostic. Source: `outputs/forecast_pilot/jfk_flowatc_benchmark_v1/REPORT.md` and `results.json`; `make_benchmark_qwen_v3.py` recomputes and asserts the table.

**Qwen (A44, video appendix only).** Same 36 questions from two already inspected recordings; the revised selector (band 60 to 90 percent of each chunk, chosen on training and validation) kept all annotated evidence for 30/30 supported questions (from 10/30) and 18/18 delayed or dialogue questions (from 6/18). Complete answers 12/36, 13/36, 11/36, 13/36 (frozen original, frozen revised, tuned original, tuned revised); strict citations 0/30 in every column; abstention 0/6, 0/6, 6/6, 6/6. Say: evidence became available far more often, answers barely moved, citations stayed at zero.

**Discrepancy flags.** (1) The saved files in `local_qwen_retention_v2` score only the revised-selector arms and the coverage of both selectors; the original-selector complete-answer counts (12/36 and 11/36) are quoted from `local_qwen_retention_v2/REPORT.md` and were not recomputed here. (2) Slide 5 previously said "Scaled residual, in metres"; the target is dimensionless (correction divided by 100 m). (3) No frame example was added to A44; the numbers carry the slide.
