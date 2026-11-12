# Rehearsal sheet: FlowATC Slot A, November 13

This sheet is for preparation only. The talk is given from the submitted PDF, without notes or a script. Default format: 10 minutes of presentation and 6 minutes of Q&A. Slides 11–15 are backup: open them only when a question needs them.

## Pacing (main slides 1–10)

| Clock | Slide | What to say without notes |
|---|---|---|
| 0:00–0:30 | 1 Title | A forecaster can keep only part of what it observed. Does the choice of which part matter? |
| 0:30–1:20 | 2 Question | Observed history is 12 states over −55…0 s. Retained history is the 6 the model sees, and the last two are shared. Name the refutation criterion. |
| 1:20–2:45 | 3 FlowATC | Paper: Bay Area terminal airspace, block-causal DiT inpainting, CFM with 20 Euler steps. It already tested coarser history (retrained) and shorter prefixes (inference only). It found K = 1 ≈ CV. We vary which states at a fixed count. |
| 2:45–4:30 | 4 One forecast | Walk steps 1–6 on window 145. Flow time is not forecast time. Do one Euler step aloud. The true future appears only in the training target and the scoring. |
| 4:30–5:20 | 5 Policies | Show the dot diagram. Change selection kept the earlier turn here. Separate fits, same capacity and training. Mention the eligibility caveat. |
| 5:20–6:30 | 6 Main result | 22.18 vs 24.28 / 25.11 / 25.75 m. Define ADE and FDE. Explain the paired interval and what it does not cover. |
| 6:30–7:10 | 7 Interpretation | Supported vs not established: one seed, one train hour, one test hour, future-aware eligibility, last-step checkpoints, sampling noise. |
| 7:10–8:20 | 8 Heathrow | Pixels, 3 s horizon, same current frames and track. Track-only is best. Recent beats CV on FDE only. The 7–7 split and leave-one-out reversal. Weak evidence: 20 training windows. |
| 8:20–9:10 | 9 heathrow_006 | One frame swapped (11.011 → 10.010 s). All visual arms went right while the reference went left, with tight samples, so they were confidently wrong. Possible causes remain open. |
| 9:10–10:00 | 10 Conclusion | No retention benefit yet. Fresh days, prefix-only eligibility, ≥ 3 seeds, convergence, a learned top-k comparator, reviewed visual labels. |

If you are running long, shorten slide 7 to one sentence per column. Do not cut slide 4: the mechanism is worth 15 points.

## Replay command (exact)

Run from the project folder. It is read-only, needs no GPU or account, and finishes in under a second.

```sh
.venv/bin/python scripts/report_shared_budget.py --data outputs/shared_memory_budget --run outputs/shared_memory_budget/run_584920 --verify-only --case heathrow_006
```

Expected: `"all_passed": true`, 8 arms recomputed, CV ADE 6.99 px, recent-minus-feature-change −0.366 px, and the `heathrow_006` inputs and forecasts. What it proves: the metrics and inputs reproduce from saved samples and hashed sources. What it does not do: re-run the Euler sampler. No checkpoints are saved, and the local venv has no PyTorch. If asked, say so and open the sampling loop in source instead.

JFK audit (also read-only): `.venv/bin/python scripts/audit_forecast_pilot.py`. Deck numbers and intervals: `.venv/bin/python outputs/nov13/flowatc_deck/make_figures.py`.

## Code stops to know cold

1. `scripts/forecast_flow_pilot.py:6–11`: the policy index rules. Spaced is `[0,2,4,6,10,11]`. Change-selected ranks the norm of the second difference of positions and always adds 10 and 11.
2. `scripts/forecast_flow_pilot.py:12–17`: conditioning (6 × (x/100, y/100, t/60) = 18 numbers), CV from the last 5-s displacement, residual `(truth − cv)/100`.
3. `scripts/forecast_flow_pilot.py:31–33` (step loop; interpolation on line 32, loss on line 33): training step. Interpolate `xt=(1−t)z+t·target`, regress onto `target − z`, clip grad norm 1.
4. `scripts/forecast_flow_pilot.py:38–44`: sampling. 20 noise draws, 20 Euler steps, `x += model(x, cond, j/20)/20`, then `×100 + cv`.
5. `scripts/forecast_flow_pilot.py:45–51`: metrics. The sample mean gives ADE/FDE, best-of-20, and the marginal energy score.
6. `scripts/shared_visual_memory.py:31–46`: `select_history`. Feature change uses adjacent ResNet18 distances over the 6 historical candidates.
7. `scripts/shared_visual_memory.py:73–84`: Heathrow targets. CV uses real frame times, and the numeric input is position/[640,360] plus velocity/32.
8. `outputs/shared_memory_budget/run_584920/code_snapshot/shared_budget_forecast.py:25–30`: the forward pass reads features, times, mask, numeric and t, never the target. Line 120 is the Euler loop. Lines 123–129 rescale by 32, add CV and score.

## Q&A practice, covering all seven rubric categories

**Your code**
- *Open the sampling loop and walk through one update.* `forecast_flow_pilot.py:42–44`. x starts as N(0, I) with 12 dims. At step j, the network gets [x, cond, j/20] (31 inputs) and returns a velocity, and we add 1/20 of it. After 20 steps, reshape to 6×2, multiply by 100 m and add CV.
- *Where does the true future enter?* In training, only as `target` inside `xt` and the regression target. At test time, only in the error lines after sampling. In the Heathrow runner, `pack` stores the target in the tensor dict, but `forward` never reads it.
- *How is the Heathrow selector causal?* `validate_input` rejects any frame later than the query time and any history frame that overlaps the current buffer.

**Design choices**
- *Why a residual to CV?* CV is a strong physical prior over 30 s. The flow only has to model deviations, which keeps the target small and centred, and if it learned zero it would match CV exactly. The cost is that a biased correction makes things worse, which is what happened.
- *Why separate fits instead of one model with masks?* So each policy gets the same capacity and training budget. The cost: seed noise and policy are confounded with one seed.
- *Why sample-mean ADE rather than best-of-K like FlowATC?* We compare against a deterministic baseline. Best-of-K uses the truth to choose and has no real-world decision rule. It is reported as coverage only.
- *Why uniform t (FlowATC uses logit-normal)?* It was the simplest standard choice for a small pilot. Logit-normal concentrates training at mid-path times. Its effect here is untested.

**Fundamentals**
- *Why is r − z the target?* x_t = (1−t)z + t·r, so dx_t/dt = r − z. Squared loss makes vθ estimate E[r − z | x_t, c], the marginal velocity field. Integrating it carries N(0, I) to the conditional residual distribution.
- *What does the Euler step count trade?* Fewer steps give more discretisation error because the averaged field is curved even though each conditional path is straight. More steps cost compute. FlowATC also uses 20. We did not vary it.
- *Why can the mean beat every individual sample?* Samples scatter around the truth, and their average can sit closer than any one of them. Best-of-20 and mean ADE answer different questions.
- *Why can RMSE tie while ADE loses?* Squared loss targets the conditional mean, which minimises squared error. ADE is a mean of norms, and many small CV wins outweigh a few large CFM wins (backup slide 12).

**Counterfactuals**
- *Double the samples?* The Monte Carlo noise in the mean shrinks. With 10 samples, recent ADE is 25.52 m, and with 20 it is 24.28. Extrapolating, about 23.0 m with infinitely many samples, still above CV's 22.18. This is a prediction, not tested.
- *Train longer?* All three JFK arms picked step 1,500, the last checkpoint, so validation loss was still falling. I predict lower CFM error. Whether the ranking changes is unknown.
- *Budget 2 instead of 4 at Heathrow?* Tested: recent B2 7.73, spaced 9.46, feature change 12.99 px. More history helped feature change most, but nothing beat track-only.
- *Remove images entirely?* That is the track-only arm: 5.61 px, the best result.

**Your data**
- *How many examples, and where does validation come from?* JFK has 371 train windows (one hour, April 9 2023), 277 validation (April 16) and 667 test (April 23, 82 tracks). The April 2 file produced zero windows because its chunks failed the original-report or altitude/speed filters. Heathrow has 20 train (Taipei, Dubai), 14 validation (Toronto) and 14 test (one Heathrow recording).
- *Leakage?* Splits are by day and by recording, and track IDs are disjoint across splits. The predictor's inputs are past-only, and the audit perturbs future labels without changing the conditioning. But the eligibility filter looked at the future part of each window, so the test cohort is cleaner than a deployment stream. The same physical aircraft may recur across days.
- *What is a pixel here?* One unit in a 640 × 360 resized frame. Camera pans move all labels, so pixel motion mixes camera and aircraft.

**Your numbers**
- *How many seeds, and what is the spread?* One training seed (17) per arm. The spread I can report is across tracks within the test hour: recent − CV = +2.10 m, 95% CI [1.28, 2.92], from a bootstrap over 82 tracks. Seed and day variance are unknown.
- *Is recent vs feature change at Heathrow larger than noise?* No. It is a 0.37 px gap, a 7–7 split, the sign flips when one window is dropped, the windows overlap, and it sits below the assumed 8 px label scale.
- *Is the JFK policy ordering real?* Within the hour it is stable: recent − spaced −0.83 m [−1.19, −0.48]. Without more seeds I can't separate it from training noise.

**Limits**
- *Strongest objection?* One seed and one hour each for training and testing, a future-aware cohort, undertrained models, and an MLP far smaller than FlowATC. The result may say more about this setup than about history selection.
- *What would you run next?* Fresh JFK days with prefix-only eligibility, three or more seeds trained to convergence, and a learned top-k selector (Wan et al.) against recent at the same budget. For the visual track: reviewed labels, logged camera motion and unseen recordings.
- *What did Wan et al. find?* Their learned saliency-in-time top-k changed minADE6 from 0.693 to 0.690 on Argoverse. That is a small isolated gain, which fits our weak effect.

## Facts to have ready

- FlowATC: Petit, Torun, Brusset, Kam, Bayen, arXiv:2609.16528 (Sep 2026). 1.15 M training windows, 43 + 43 points, about 128 s horizon, Flow Tiny 1.5 M parameters. minADE@20 is 390.5 m (Flow Tiny). Stride 2 costs +4.9%. The paper does not quantify seed variance.
- JFK window example (slide 4): test window 145, track 7420159, speed 5.6 m/s. CV ADE 33.4 m, CFM mean ADE 32.5 m, best-of-20 ADE 19.9 m.
- Untimed QA backup: feature change 4/4 substantive vs recent 0/4, strict two-state citation 0/4 in both, controls 2/2 in both. Keep Haneda frames off screen because the licence review is pending.
