# Slot A deck v3 (November 12, 2026)

Built from scratch for a mixed aviation and AI audience. v2 is untouched.

- `FlowATC_Selective_History_Slot_A.pptx`: editable deck, 52 slides. Slides 1–13 main talk (slide 1 is title-only), 14 appendix divider, 15–52 appendix A1–A43. A37 is the Grid-Coded RAG related-work slide. Charts are native PowerPoint charts; dot strips and cards are native shapes; three matplotlib figures (window 145, seed check, heathrow_006) are PNGs.
- `FlowATC_Selective_History_Slot_A.pdf`: Canvas PDF, 51 pages, 16:9, fonts embedded, no name on the title slide.
- `REHEARSAL_NOTES.md`: pacing, replay commands, code map, number sheet and a Q&A bank for the seven rubric categories. `replay_jfk_window.py`: read-only replay of one saved JFK window. (An earlier instruction deferred the notes; the re-issued brief asked for them, so they are included.)

## Rebuild

The nine PNG figures (`fig_*.png`, `eq*.png`) are committed with `git add -f` because the repository ignores `*.png`; `make_figures_v3.py` regenerates them.


```sh
.venv/bin/python outputs/nov13/flowatc_deck_v3/make_terminal_numbers_v3.py  # terminal-departure numbers, equation images, schematic
.venv/bin/python outputs/nov13/flowatc_deck_v3/make_figures_v3.py          # figures + deck_numbers_v3.json (re-reads saved results, asserts headline numbers)
outputs/nov13/flowatc_deck_v3/build.sh                                      # pptx + validation + LibreOffice PDF render
```
`build.sh` needs `pptxgenjs` on NODE_PATH, the pptx skill folder (PPTX_SKILL) and a Python 3.10+ venv with lxml/defusedxml; its paths point at this session's scratch toolchain, so edit them on another machine.

## Number sources

| Slides | Numbers | Source (read by make_figures_v3.py unless noted) |
|---|---|---|
| 4, 6, 7, A1 | JFK cohort, ADE/FDE, best-of-20, energy, window 145 | `forecast_pilot/run_584141/*` (recomputed from saved samples; asserts in script) |
| 8, A2 | Seed order counts, means ± sd | `nov13/posthoc_seed_sweep/seed_sweep_1500steps.jsonl` |
| 9, 10, A9, A10 | Three-airport arms, direct regression | `amelia_history_ablation_v1/evaluation/results.json`, `amelia_direct_residual_v1/evaluation/results.json` |
| 10 (left), A8 | Straight-line, acceleration, jerk | `variable_velocity_v1/REPORT.md`, `variable_acceleration_prefix_v1/REPORT.md`, `amelia10_relative_v1`, `dallas_miami_v1` reports (typed from reports) |
| 11, 12, A13 | Heathrow ADE/FDE, leave-one-out, case values | `shared_memory_budget/run_584920/*_predictions.npz` (recomputed) |
| 13, A14 | Actual-time study | `international_actual_time_fresh_v1/fresh_results.json` (asserts match the report table) |
| 14, A15 | Weather ablation | `international_metar_v1/results.json` |
| A12, A16, A18 | Transfer/adaptation/motion rule, MADIS counts, Gemini QA | Reports (typed from reports) |
| A17 | Liu et al. grid-hit %: 70.97 / 70.97 / 80.65 (Top-1, +1 min), 56.45 / 37.10 (Top-5, +5 min) | `FLOWATC_VERIFIED_CLAIMS.md` and `LITERATURE_CHECKPOINT.md` (Nov 12 versions). The MDPI page returned HTTP 403 to my fetch, so the paper's Tables 3–5 were not rechecked directly. |
| 3 | +4.9% minADE@20, flat minFDE@5 to 21/43 | FlowATC §6.4 (checked against the paper's HTML, Nov 12) |

## Revision after benchmark and ChatGPT review (Nov 12)

- Main slides trimmed to about 60–110 body words (method slide keeps its mechanism), footers cut to about two lines at 12 pt (11 pt in the appendix), equations typeset on slide 5, a contributions line added to slide 14. No main slide moved to the appendix: slide 12 is the preferred Heathrow case pairing and slide 10 supports the rubric's fair-baseline criterion.
- Applied the review's wording fixes: slide 7 labelled a preliminary pilot; cluster job names removed from footers; slide 9 and A9 now say "1.46 m lower ADE (paired 95% interval 1.06–1.83 m lower)" and "CV also leads on FDE"; A17 now says CV led Top-1 at +1 minute and RAG-Hybrid tied global Markov, and cites the published tables directly; the timing total is corrected to 9:55.
- The five A17 chart values were checked against the published tables by the reviewer (relayed by the user); I could not open the paper site myself.

- Number-load cut (Nov 12): fewer figures on slides 6, 8, 9, 11, 12, 13 and 14 so each carries one idea. Moved to the appendix or notes: the window-145 per-horizon errors (replay script prints them), the 20-sample dots on slide 8 (A2), FDE for the Heathrow video (A13), the Heathrow case table (A13 and the notes), and the weather and timing interval digits (A14, A15).

- Geometric-median revision (Nov 12): added main slide 9 (post-hoc median check after the seed check) and backup A8; merged the two Heathrow video slides into slide 11 (case detail now A16); moved the baseline-checks slide to A9. The deck is 35 slides (13 main, divider, A1–A23). Median figures come from `jfk_geometric_median_v1/results.json`; the figure script recomputes the recent-history median score from the saved samples and asserts it matches.

- JFK terminal 3D revision (Nov 12): added main slide 11 (fresh-date replication of the constant-rate altitude hybrid, arrivals versus departures) and backup A9–A12 (all methods; per date and horizon; validation rule and the exploratory dedicated horizontal model); appendix renumbered to A1–A26. Figures come from `jfk_hybrid_v1/results.json`; the figure script asserts the report's headline values and `replay_jfk_hybrid.py` recomputes them independently from the saved arrays.

- Terminal-departure revision (Nov 12): main talk now 13 slides. Added slide 10 (smoothing tradeoff, separate experiment), slide 11 (annotated correction equation, with a synthetic-draw illustration) and slide 12 (Heathrow, Schiphol, Frankfurt 1 and 2, raw versus corrected); closing rewritten. Moved to the appendix: geometric median (A8 only), JFK terminal 3D summary (A15), Heathrow video (A30) and actual-time summary (A33). New backup A19–A29: altitude ablation, smoothing audit, 104-departure check, 91-departure blend, European blends, full correction, amplitude selection, smooth-spread tables, Frankfurt, metric definitions. Appendix renumbered A1–A40. Numbers: `make_terminal_numbers_v3.py` reads the saved results, asserts the report values and runs the project’s own correction functions against the written equation; it writes `deck_numbers_terminal_v3.json`, `fig_correction_schematic.png` (synthetic illustration) and `eqc_*.png`.

- Fresh Gemini comparison and text pass (Nov 13): added A39 (strict grounding 0/3, 2/3, 3/3 with the table), A40 (Düsseldorf and Copenhagen cited frames) and A41 (Berlin: correct description, strict fail; post-run observation labelled; continuity screen). Caveats and references updated; clip credits and an AI-assistance line added to A43. `make_gemini_figures_v3.py` re-derives each strict score from the frozen evidence groups and cited IDs and asserts it equals `evaluation.json`; it writes `gemini_numbers_v3.json` and `fig_gemini_*.png`. Rubric review: main slides cut to a conference-template style (about 100 to 170 words per page including chart labels, down from 130 to 250), with the removed detail kept in the appendix and rehearsal notes; the Slot A bar (working pipeline, main result, one baseline, preliminary label) is met on slides 5 to 8; mechanism, metric definitions and uncertainty are on slides 5, 6, 8, 11 and 12; timing 9:40.

- Appendix text pass (Nov 13): bullets cut to two or three per page and footers to about one line across A1–A42, caveats table shortened; key facts (cohort sizes, fit and test dates, caveats) kept in footers or table headers. Page word counts fell from about 220 to about 165 on average; the remaining weight is tables of numbers. Cut sentences are in the reports and `REHEARSAL_NOTES.md`.

- Random-history follow-up (Nov 13): new appendix slide A3 (uniform and motion-weighted random selection against the three learned policies and CV; ten matched seeds, eight history draws). Appendix renumbered A1–A43 (everything from the old A3 moved up by one). `make_random_history_v3.py` recomputes the table from `jfk_random_history_v1/results.json` and asserts the report values. Slides 10 and 11 label corrections (coverage-gap definition; "Project forecaster" chip) confirmed.

- Density point-forecast revision (Nov 13): new main slide 12 (one illustrative departure, equal-weight vs density-weighted mean, one finding), backup A6 (method) and A7 (full table), `make_density_v3.py` (asserts the report table and intervals, replays the density support from frozen draws, draws the flight). The three-airport surface slide moved from the main talk to A11 to keep the 10-minute budget; appendix renumbered A1–A43.

- Exponential-distance weighting (Nov 13): main slide 12 now shows the exponential-distance weighted mean (equation, illustrative flight, later-arrival 118.45 to 117.07 m and departure results); A6 and A7 gain the exponential row and the Gaussian comparator. `make_density_v3.py` asserts the table, intervals and exact replay of the weights.

- Slide 2 and 8 wording (Nov 13): slide 2 says six is a fixed comparison budget (latest two = shared constant-velocity reference; four older slots test reaching back) and that actual report times or a wider pair are separate follow-ups; slide 8 says weights change the odds of keeping each older position and that both randomized policies trailed recent. Rehearsal notes are no longer maintained.

- Slide 8 (Nov 13): both history-selection policies shown from one motion score on a shared twelve-position timeline (window 145: deterministic [1, 2, 3, 9] vs one seeded random draw [2, 7, 8, 9]; deterministic subset checked against the project's `indices`), with the weight formula and exponential-key rule together and the result tied to slide 12's separate exponential weighting.

## Items to resolve with the project owner

1. **Scope of "constant velocity remained the strongest point reference."** True at JFK, on the three-airport cohort and on Heathrow–Schiphol ADS-B. Not true in the Heathrow video: track-only flow scored 5.61/7.09 px against 6.99/10.06 px for CV. The closing slide’s title now says surface (not ADS-B) and the video card moved to A30; earlier wording said "strongest ADS-B reference" and its third card states the video exception. Confirm that wording.
2. Heathrow frame times on slide 12 other than 11.011, 10.010, 15.015 and 16.016 s come from the same index-to-time mapping (index i at (i+3)×1.001 s) that reproduces those four audited times. Recent keeps 11.011–14.014 s and feature change swaps 11.011 s for 10.010 s, as in the audit.
3. **Historical audit resolved.** The audit loads the run-specific [frozen runner](../../forecast_pilot/run_584141/code_snapshot/forecast_flow_pilot.py) after verifying the original protocol hash. The working script remains the version used by later studies. All 29 historical checks passed, and both versions produced identical preprocessing arrays for all 1,315 JFK windows across the three policies. The rehearsal notes use current line numbers. [Audit walkthrough](../../forecast_pilot/CODE_REVIEW.md)
4. Window 145 is a case where the flow mean beats CV (32.5 vs 33.4 m ADE). Slide 6 says so explicitly.

**Three-dimensional history follow-up (Slide 3 and A16).** Same original 119 and later 162 terminal flights, one matched training seed and the same two-point constant-velocity reference. Recent had the lowest mean three-dimensional error for arrivals and departures on both cohorts. On later dates, recent beat spaced clearly for departures (32.48 metres lower, paired 95% interval 9.17 to 55.39). Arrival mean errors were close, and spaced had lower arrival error at 30 seconds (191.25 versus 198.73 metres). Recent beat constant velocity in both phases. This is a post-hoc analysis on previously used test cohorts. [Protocol and results](../../forecast_pilot/jfk_terminal_history_v1/REPORT.md). The separate hybrid comparison is summarized on A15 and detailed in its [original report](../../forecast_pilot/jfk_hybrid_v1/REPORT.md).

The three-dimensional follow-up also tested uniform and motion-weighted selection. The latest two are fixed, four distinct older observations are drawn from pre-cutoff data and returned in time order, and the identical constant-velocity reference is reused. A candidate’s weight is one plus its change in displacement divided by the average change in the window. One gives every position a chance. A change equal to the window average doubles the starting weight, and a flat window falls back to uniform selection. The random seeds are repeatability controls. On later arrivals, motion weighting added 18.55 metres of mean error versus uniform (paired 95% interval 6.56 to 30.30). The departure difference spans zero.
