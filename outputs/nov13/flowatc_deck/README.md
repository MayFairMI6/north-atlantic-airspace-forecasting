# November 13 FlowATC deck: build, verification and open issues

Prepared November 11, 2026 on branch `slides/flowatc-nov13`. Nothing is committed or submitted.

## Files

- `FlowATC_Slot_A_Venkatesan.pptx`: the editable deck. Slides 1–10 are the main talk and 11–15 are backup.
- `FlowATC_Slot_A_Venkatesan.pdf`: the Canvas PDF, exported with LibreOffice. It has 15 pages at 16:9 with all fonts embedded.
- `REHEARSAL.md`: pacing, the exact replay command, code stops and Q&A for all seven rubric categories.
- `make_figures.py`: builds the figures and `deck_numbers.json` from saved predictions. It is read-only with respect to the runs.
- `build_deck.py`: builds the PPTX. It needs `python-pptx`, which is not in the project venv.

To rebuild:

```sh
.venv/bin/python outputs/nov13/flowatc_deck/make_figures.py
<python with python-pptx> outputs/nov13/flowatc_deck/build_deck.py
cd outputs/nov13/flowatc_deck && soffice --headless --convert-to pdf FlowATC_Slot_A_Venkatesan.pptx
```

## How the numbers were verified

- Every JFK and Heathrow metric on the slides is recomputed from saved `*_predictions.npz` files and matches `run_584141/results.json` and `run_584920/results.json` exactly. The PPTX is generated from `deck_numbers.json`, not typed in by hand.
- `scripts/audit_forecast_pilot.py` and `scripts/report_shared_budget.py --verify-only --case heathrow_006` both ran and passed on November 11.
- The heathrow_006 frame selection (indices 7, 9, 10, 11 vs 8, 9, 10, 11) was recomputed from `run_584634/frozen_features.npz` with `select_history`.
- FlowATC facts come from the arXiv HTML v1 (sections 2, 5, 6.4, 8 and Table 3). Authors come from the arXiv metadata.
- Post hoc, and labelled as such: track-bootstrap intervals (4,000 resamples of the 82 test tracks, seed 0), RMSE, the infinite-sample RMSE estimate, and the 10-sample ADE. The frozen results are unchanged.

## Corrections relative to earlier drafts and records

1. **JFK training data is one hour.** Only `KJFK_206` (April 9) produced training windows. `KJFK_63` (April 2) produced zero windows: 188 chunks failed the original-report filter and 89 failed the altitude/speed filter. The phrase "four one-hour files on distinct days" and the "two training days" in `data_audit.json` and `PROJECT_DECISIONS.md` overstate the training coverage.
2. **JFK models may be undertrained.** All three policies selected their final checkpoint (step 1,500), and validation flow loss was still decreasing.
3. **All visual arms drifted right in heathrow_006.** Spaced B4 did too (case ADE 12.45 px), not just the two shown in the earlier figure.
4. **Heathrow training was cross-airport and tiny:** 20 windows from Taipei and Dubai, with checkpoint selection on 14 Toronto windows.
5. **Model size.** `results.json` says "3-layer", meaning three linear layers. The network has two hidden layers of 128.

## Issues that affect what can be defended or submitted

- **The replay checks scoring, not sampling.** It recomputes metrics from saved samples. Checkpoints were not saved and the local venv has no PyTorch, so the Euler sampler cannot be re-run locally.
- **Uncertainty covers tracks only.** The single-seed design leaves seed and day variance unknown. The intervals capture variation across tracks within one hour.
- **Haneda footage stays out of the deck.** Its licence is still awaiting review, so the untimed-QA backup shows no frames.
- **Heathrow credit.** The heathrow_006 figure shows derived coordinates only. The footage credit (Simon Boddy, CC BY-SA 2.0) appears on slides 8 and 15.
- **Remote repository.** `origin/main` was reachable on November 11 and is at 0ae692d. This branch and the deck files are local only.
