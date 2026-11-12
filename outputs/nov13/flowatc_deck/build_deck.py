"""Build the editable November 13 FlowATC deck (PPTX).

Numbers come from deck_numbers.json (written by make_figures.py from saved
predictions) or are quoted from saved results/audits cited on each slide.
Requires python-pptx. Run from the project root:
    <python-with-pptx> outputs/nov13/flowatc_deck/build_deck.py
Then export the PDF with LibreOffice (see README.md in this folder).
"""
import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
N = json.loads((HERE / "deck_numbers.json").read_text())
J, H = N["jfk"], N["heathrow"]
NAVY, TEAL, MUTED, ORANGE = RGBColor(0x14, 0x2D, 0x40), RGBColor(0x00, 0x6C, 0x70), RGBColor(0x4E, 0x60, 0x6C), RGBColor(0xB2, 0x48, 0x1B)
LIGHT, WHITE, BG = RGBColor(0xE8, 0xEE, 0xF2), RGBColor(0xFF, 0xFF, 0xFF), RGBColor(0xFA, 0xFB, 0xFC)
FONT = "Arial"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
count = {"n": 0}


def f2(x):
    return f"{x:.2f}"


def textbox(slide, x, y, w, h, paras, size=18, color=NAVY, bold=False, anchor=MSO_ANCHOR.TOP, align=PP_ALIGN.LEFT):
    """paras: list of str or list of runs [(text, {bold,color,size,italic})]."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(size * 0.45)
        runs = para if isinstance(para, list) else [(para, {})]
        for text, style in runs:
            r = p.add_run()
            r.text = text
            r.font.name = style.get("font", FONT)
            r.font.size = Pt(style.get("size", size))
            r.font.bold = style.get("bold", bold)
            r.font.italic = style.get("italic", False)
            r.font.color.rgb = style.get("color", color)
    return tb


def new_slide(title, kicker=None, backup=False):
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = BG
    count["n"] += 1
    bar = s.shapes.add_shape(1, 0, 0, Inches(0.16), prs.slide_height)
    bar.fill.solid()
    bar.fill.fore_color.rgb = ORANGE if backup else TEAL
    bar.line.fill.background()
    if kicker:
        textbox(s, 0.55, 0.28, 12.2, 0.4, [kicker], size=15, color=TEAL, bold=True)
    textbox(s, 0.55, 0.58 if kicker else 0.4, 12.3, 1.0, [title], size=30, bold=True)
    textbox(s, 12.35, 7.02, 0.8, 0.35, [str(count["n"])], size=13, color=MUTED, align=PP_ALIGN.RIGHT)
    return s


def footer(slide, text):
    textbox(slide, 0.55, 6.92, 11.6, 0.5, [text], size=12, color=MUTED)


def table(slide, x, y, w, rows, col_w, size=17, row_h=0.46, bold_cells=(), header_fill=NAVY, left=False):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(row_h * len(rows)))
    t = shape.table
    for j, cw in enumerate(col_w):
        t.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        t.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = header_fill if i == 0 else (WHITE if i % 2 else LIGHT)
            c.margin_left = c.margin_right = Inches(0.08)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if (j == 0 or left) else PP_ALIGN.RIGHT
            r = p.add_run()
            r.text = str(val)
            r.font.name = FONT
            r.font.size = Pt(size)
            r.font.bold = i == 0 or (i, j) in bold_cells
            r.font.color.rgb = WHITE if i == 0 else NAVY
    return t


def picture(slide, name, x, y, w=None, h=None):
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(HERE / name), Inches(x), Inches(y), **kw)


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text + "\n\nPreparation only. The live talk is given without notes."


B = {"bold": True}
T = {"bold": True, "color": TEAL}
O = {"bold": True, "color": ORANGE}
ex = J["example"]

# 1 ─ Title
s = new_slide("Which past observations should a short-horizon aircraft forecaster keep?")
textbox(s, 0.55, 2.05, 12, 1.4, [
    "Equal-budget history selection for probabilistic trajectory forecasting, tested against constant velocity",
], size=22, color=MUTED)
textbox(s, 0.55, 3.55, 12, 2.2, [
    [("Aravinda Venkatesan", B), ("  ·  CIS 4930 Generative AI  ·  Slot A, November 13, 2026", {})],
    [("Primary paper: ", B), ("Petit, Torun, Brusset, Kam and Bayen. FlowATC: Aircraft Trajectory Prediction via Flow Matching. arXiv:2609.16528, 2026.", {})],
    [("Status: ", B), ("working pipeline, main result and baseline. Preliminary, single-seed results.", {})],
], size=18)
notes(s, "0:00-0:30. One-sentence framing: a forecaster can only keep part of what it saw; does choosing which part matter?")

# 2 ─ Question
s = new_slide("Fixed budget: keep 6 of the 12 observed states", kicker="Research question")
textbox(s, 0.55, 1.55, 6.3, 4.9, [
    [("Observed (eligible) history. ", T), ("12 positions every 5 s, from −55 s to the cutoff at 0 s.", {})],
    [("Retained history. ", T), ("The 6 states the forecaster actually receives. The last two (−5 s, 0 s) are shared by every arm.", {})],
    [("Forecast. ", T), ("6 future positions at +5, +10, … +30 s, as a distribution of 20 sampled trajectories.", {})],
    [("Question. ", O), ("At equal budget, does choosing which four earlier states to keep (recent, evenly spaced, or largest change in displacement) lower forecast error relative to constant velocity and to each other?", {})],
], size=19)
textbox(s, 7.2, 1.6, 5.6, 4.6, [
    [("Why it matters", B)],
    "Memory, bandwidth or a vision-language context window often caps how much history can be passed on. A turn that began 40 s ago may be invisible to a recent-only buffer.",
    [("What would refute the idea", B)],
    "No selective policy beats the strongest equal-budget baseline, including recent history and constant velocity, on unseen data.",
], size=18, color=NAVY)
notes(s, "0:30-1:20. Define eligible versus retained clearly; a retained observation is (x, y, relative time).")

# 3 ─ FlowATC
s = new_slide("FlowATC varied how much history; we vary which", kicker="Primary paper and what is new here")
rows = [["", "FlowATC (Petit et al., 2026)", "This project"],
        ["Data", "Bay Area terminal airspace, ADS-B,\n1.15 M windows, ~128 s horizon", "JFK surface proxy (Amelia-10),\n371 train windows, +30 s horizon"],
        ["Model", "Block-causal Transformer (DiT)\ninpaints future tokens; 1.5–20.7 M params", "2-layer MLP predicts a correction\nto constant velocity; 22 k params"],
        ["Objective", "CFM, linear path, logit-normal t,\n20 Euler steps", "CFM, linear path, uniform t,\n20 Euler steps"],
        ["History tested", "Retrained at strides 2/4/8; prefix\ntruncated at inference (no retraining)", "Same count (6 of 12), different\nchoice of which states"],
        ["Headline metric", "best-of-K minADE/minFDE, KDE-NLL", "ADE/FDE of the 20-sample mean"]]
table(s, 0.55, 1.5, 12.2, rows, [2.1, 5.05, 5.05], size=15, row_h=0.72, left=True)
textbox(s, 0.55, 5.95, 12.2, 0.9, [
    [("Paper findings we build on: ", B), ("stride 2 costs only +4.9% minADE@20; error stays flat until the prefix drops below ~21 of 43 points; a single sample (K = 1) is no better than constant velocity (1313.5 vs 1343.6 m). No FlowATC code or architecture is reused.", {})]], size=16)
footer(s, "FlowATC §5, §6.4, Table 3, §8 · arxiv.org/abs/2609.16528")
notes(s, "1:20-2:45. The paper's shorter-prefix test keeps the most recent points; that is our 'recent' arm at a different count. Our addition is varying which states at a fixed count, plus the CV control and failure analysis.")

# 4 ─ Mechanism on one window
s = new_slide("One JFK forecast: learn a correction to constant velocity", kicker="Method, traced on test window 145 (recent policy)")
picture(s, "fig_jfk_example.png", 0.4, 1.45, h=5.35)
textbox(s, 7.75, 1.45, 5.3, 5.5, [
    [("1  Constant velocity  ", T), ("ĉₖ = p₀ + k(p₀ − p₋₅),  k = 1…6", {"font": "Cambria Math"})],
    [("2  Target  ", T), ("r = (y − ĉ) / 100 m  (12 numbers)", {"font": "Cambria Math"})],
    [("3  Interpolate  ", T), ("xₜ = (1−t)z + t·r,  z ~ N(0, I),  t ~ U[0,1]", {"font": "Cambria Math"})],
    [("4  Loss  ", T), ("‖vθ(xₜ, c, t) − (r − z)‖²", {"font": "Cambria Math"}), ("  (d xₜ/dt = r − z)", {"size": 15})],
    [("5  Sample  ", T), ("x ← x + vθ(x, c, j/20)/20,  j = 0…19, from 20 noise draws", {"font": "Cambria Math"})],
    [("6  Forecast  ", T), ("ŷ = ĉ + 100·x; point forecast = mean of the 20", {"font": "Cambria Math"})],
    [("c ", B), ("= 6 retained states × (x, y, time) = 18 numbers. The true future y enters only the training target and scoring.", {})],
    [("Here: ", B), (f"speed {ex['speed_mps']:.1f} m/s; the aircraft turned onto an eastward heading; both forecasts kept going southeast. ADE: CV {ex['ADE_cv']:.1f} m, CFM mean {ex['ADE_mean']:.1f} m.", {})],
], size=16)
footer(s, "scripts/forecast_flow_pilot.py lines 15–44 · saved samples outputs/forecast_pilot/run_584141/recent_predictions.npz")
notes(s, "2:45-4:30. Walk the equations on this window. Flow time t is not forecast time. One Euler step: evaluate the network at the current x and condition, move 1/20 of the predicted velocity. Then rescale by 100 m and add CV.")

# 5 ─ Policies and data
s = new_slide("Three policies, same budget, same model, separate fits", kicker="Experimental design · Amelia-10 JFK, GAIVI job 584141")
picture(s, "fig_policies.png", 0.45, 1.4, w=12.4)
textbox(s, 0.55, 4.9, 6.3, 2.0, [
    [("Spaced ", T), ("fixed indices: −55, −45, −35, −25 s + the shared two.", {})],
    [("Change-selected ", T), ("four largest changes in observed 5-s displacement (past only). Window 145 shown: it keeps the earlier turn.", {})],
    [("Each arm: ", T), ("its own 22,156-parameter MLP, seed 17, 1,500 steps, AdamW 10⁻³, best validation flow loss.", {})],
], size=16)
textbox(s, 7.1, 4.9, 5.8, 2.0, [
    [("Data. ", B), ("1 Hz JFK records ≤ 50 ft, ≤ 40 kt (surface proxy). Train 371 windows (one hour, Apr 9 2023); val 277 (Apr 16); test 667 (Apr 23, 82 tracks). An Apr 2 file yielded no usable windows.", {})],
    [("Eligibility caveat. ", O), ("Quality filters looked at the whole 90-s window, including the future. Model inputs are past-only.", {})],
], size=16)
footer(s, "Navarro et al., Amelia, arXiv:2407.21185 · outputs/forecast_pilot/CODE_REVIEW.md · windows_manifest.json")
notes(s, "4:30-5:20. Matched capacity and training; differences are the history choice plus independent training noise from separate fits.")

# 6 ─ JFK result
r, u, e = J["recent"], J["uniform"], J["event"]
s = new_slide("Constant velocity beat every policy at JFK", kicker="667 test windows from one held-out hour · preliminary, one seed")
table(s, 0.55, 1.55, 5.9, [["Forecast", "ADE (m)", "FDE (m)"],
                           ["Constant velocity", f2(J["cv_ADE"]), f2(J["cv_FDE"])],
                           ["Recent-history CFM", f2(r["ADE"]), f2(r["FDE"])],
                           ["Spaced-history CFM", f2(u["ADE"]), f2(u["FDE"])],
                           ["Change-selected CFM", f2(e["ADE"]), f2(e["FDE"])]],
      [3.1, 1.4, 1.4], size=18, row_h=0.55, bold_cells={(1, 1), (1, 2)})
textbox(s, 0.55, 4.5, 5.9, 2.4, [
    [("ADE ", T), ("mean over the 6 horizons of the Euclidean distance between the mean of the 20 samples and the true position, averaged over windows. ", {}), ("FDE ", T), ("same at +30 s only.", {})],
    [("Best-of-20 ", T), (f"(ADE {r['minADE20']:.2f} / {u['minADE20']:.2f} / {e['minADE20']:.2f} m) uses the true future to pick the closest sample, so it is not a usable forecast and not comparable to CV.", {})],
], size=15)
picture(s, "fig_jfk_paired.png", 6.7, 1.5, w=6.3)
textbox(s, 6.85, 5.0, 6.1, 1.8, [
    "Paired difference on the same windows, 95% interval from resampling the 82 test aircraft tracks. It covers within-hour variability only, not seed or day variability.",
    f"Recent also beat spaced by {abs(J['recent_minus_uniform']['mean']):.2f} m [{abs(J['recent_minus_uniform']['CI95_track_bootstrap'][1]):.2f}, {abs(J['recent_minus_uniform']['CI95_track_bootstrap'][0]):.2f}].",
], size=15)
footer(s, "outputs/forecast_pilot/run_584141/results.json · intervals: outputs/nov13/flowatc_deck/deck_numbers.json (post hoc)")
notes(s, "5:20-6:30. Read the table, define ADE/FDE, then the interval plot. CV wins both point metrics; ordering recent < spaced < change.")

# 7 ─ Interpretation
s = new_slide("What this result does and does not show", kicker="Interpretation")
textbox(s, 0.55, 1.55, 6.0, 5.2, [
    [("Supported", T)],
    "A working CFM pipeline with a fair, shared-tail CV baseline.",
    "On this hour, keeping more distant or high-change states did not help a model of this size. Recent was the best CFM arm.",
    f"CFM beat CV on {r['windows_better_than_cv']} of 667 windows (recent), so it is not uniformly worse.",
    "Consistent with FlowATC: a single generative sample did not beat CV there either.",
], size=17)
textbox(s, 6.9, 1.55, 6.0, 5.2, [
    [("Not established", O)],
    "Seed variance: one seed per policy, separate fits.",
    "Day variation: one training hour, one test hour.",
    "Deployment cohort: eligibility used future tracking quality.",
    "Convergence: all three arms chose their last checkpoint (step 1,500); validation loss was still falling.",
    f"Sampling noise: with 10 instead of 20 samples recent ADE is {r['post_hoc_ADE_first10_samples']:.2f} m, so part of the CFM gap is Monte Carlo noise in the mean.",
], size=17)
footer(s, "Post-hoc checks on saved predictions; frozen results unchanged · FlowATC Table 3, §8")
notes(s, "6:30-7:10. This is the honest boundary of the main result.")

# 8 ─ Heathrow
hv = H
s = new_slide("Heathrow case: images did not beat the track alone", kicker="Secondary development experiment · GAIVI job 584920 · camera pixels")
table(s, 0.55, 1.55, 6.6, [["Condition (same 2 current frames)", "ADE (px)", "FDE (px)"],
                           ["Track-only CFM (images masked)", f2(hv["track_only"]["mean_ADE_px"]), f2(hv["track_only"]["mean_FDE_px"])],
                           ["Constant velocity", f2(hv["cv"]["mean_ADE_px"]), f2(hv["cv"]["mean_FDE_px"])],
                           ["+ 4 recent history frames", f2(hv["recent_b4"]["mean_ADE_px"]), f2(hv["recent_b4"]["mean_FDE_px"])],
                           ["+ 4 feature-change frames", f2(hv["feature_change_b4"]["mean_ADE_px"]), f2(hv["feature_change_b4"]["mean_FDE_px"])],
                           ["+ 4 spaced frames", f2(hv["spaced_b4"]["mean_ADE_px"]), f2(hv["spaced_b4"]["mean_FDE_px"])]],
      [4.0, 1.3, 1.3], size=16, row_h=0.52, bold_cells={(1, 1), (1, 2)})
textbox(s, 0.55, 4.85, 6.6, 2.0, [
    "Recent beat CV on FDE but not ADE. Recent and feature change each won 7 of 14 windows on ADE; dropping one window can reverse their 0.37 px gap.",
], size=15)
textbox(s, 7.45, 1.55, 5.5, 5.3, [
    [("Target. ", T), ("A cockpit point in a 640 × 360 frame, 3 future points about 1, 2 and 3 s after the cutoff.", {})],
    [("Held fixed. ", T), ("Cutoff, two current frames, the last two annotated positions (position and velocity input), capacity (61,350 params), seed, 1,000 steps.", {})],
    [("Varied. ", T), ("Which four earlier frames (frozen ResNet18 features) fill the history slots.", {})],
    [("Weak evidence. ", O), ("Trained on 20 windows from Taipei and Dubai, selected on 14 from Toronto, and tested on 14 overlapping windows from one C-17 recording. The labels are LK-assisted and the assumed 8 px uncertainty is unmeasured. Pixels mix camera and aircraft motion.", {})],
], size=15)
footer(s, "outputs/shared_memory_budget/FOUR_FRAME_AUDIT.md · run_584920/results.json · footage: Simon Boddy, CC BY-SA 2.0")
notes(s, "7:10-8:20. Pixels are image coordinates, not metres; a camera pan moves every label. All arm differences are below the assumed 8 px label scale.")

# 9 ─ Failure case
c6 = H["heathrow_006"]
s = new_slide("heathrow_006: every visual arm drifted right", kicker="Failure case")
picture(s, "fig_heathrow_006.png", 0.45, 1.4, w=8.35)
textbox(s, 8.95, 1.45, 4.1, 5.4, [
    [("Same inputs ", T), ("cutoff 16.016 s; current frames 15.015 and 16.016 s; same two points and velocity.", {})],
    [("One difference ", T), ("recent kept 11.011 s; feature change kept 10.010 s instead.", {})],
    [("Outcome ", T), (f"reference moved left to x = {c6['truth'][-1][0]:.1f} px. Recent ended at {c6['recent_b4']['mean_final'][0]:.1f}, feature change at {c6['feature_change_b4']['mean_final'][0]:.1f}, spaced also right.", {})],
    [("Case ADE ", T), (f"track-only {c6['track_only']['ADE']:.2f}, CV {c6['cv_ADE']:.2f}, recent {c6['recent_b4']['ADE']:.2f}, feature change {c6['feature_change_b4']['ADE']:.2f} px.", {})],
    [("Confidently wrong ", O), (f"x-spread at +3 s: about {c6['recent_b4']['sample_x_std_final']:.0f} px (visual) vs {c6['track_only']['sample_x_std_final']:.0f} px (track-only).", {})],
    "Camera motion, label noise and 20 training windows all remain possible causes.",
], size=14)
footer(s, "Redrawn from run_584920 saved samples (cf. outputs/shared_memory_budget/heathrow_006_failure.png) · labelled coordinates only, no video frames")
notes(s, "8:20-9:10. The frame swap is small; the drift is shared by all visual arms, so the image pathway, not the policy, is the likely failure point.")

# 10 ─ Conclusions
s = new_slide("No retention benefit yet; next, a cleaner test", kicker="Conclusion and next controlled experiment")
textbox(s, 0.55, 1.55, 6.0, 5.2, [
    [("What the pilots show", T)],
    "At JFK, constant velocity beat all three equal-budget CFM policies, and recent history was the best CFM arm.",
    "At Heathrow, the track alone beat every visual-history arm. The policy ranking is within label noise.",
    "Choosing which observations to keep has not yet helped. The negative result is specific, reproducible and audited.",
], size=17)
textbox(s, 6.9, 1.55, 6.0, 5.2, [
    [("Next controlled test", O)],
    "Fresh JFK days. Define eligibility from the observed prefix only, and flag future-quality issues separately.",
    "Three or more seeds per policy, trained to convergence, with the same validation rule.",
    "Add a learned top-k selector (Wan et al., 2026) against recent history at the same budget.",
    "Visual track: independently reviewed labels, a camera-motion record and unseen recordings.",
], size=17)
footer(s, "Wan et al., Neurocomputing 698:134250, 2026 · falsification criterion as in the approved proposal")
notes(s, "9:10-10:00. End on the falsifiable next test.")

# Backup slides
s = new_slide("Backup · training, sampling and metric definitions", kicker="Backup", backup=True)
table(s, 0.55, 1.5, 12.2, [["", "JFK run 584141", "Heathrow run 584920"],
                           ["Network", "31 → 128 → 128 → 12, SiLU", "512→32 projection ×6 slots; 215 → 128 → 128 → 6"],
                           ["Conditioning", "6 × (x/100, y/100, t/60)", "6 slots × (32-d feature, time, mask) + position, velocity"],
                           ["Residual scale", "100 m", "32 px"],
                           ["Training", "AdamW 10⁻³, batch 128, 1,500 steps", "AdamW 10⁻³, batch 32, 1,000 steps"],
                           ["Checkpoint", "fixed-noise validation flow loss / 100 steps", "same rule; best step 400–900 across arms"],
                           ["Sampling", "20 draws × 20 Euler steps, seed 41", "20 draws × 20 Euler steps, seed 41"],
                           ["Energy score", "marginal 2D V-statistic per step", "same convention"]],
      [2.2, 4.8, 5.2], size=15, row_h=0.55, left=True)
textbox(s, 0.55, 6.05, 12.2, 0.8, ["Best-of-20 picks the sample closest to the truth, so it measures coverage and cannot serve as a forecast. The energy score is marginal per step; it is not a joint-trajectory or calibration claim."], size=15)

s = new_slide("Backup · post-hoc: the metric and the sample count matter", kicker="Backup", backup=True)
table(s, 0.55, 1.55, 8.4, [["JFK, all 667 windows", "ADE (m)", "RMSE (m)", "RMSE, ∞ samples (est.)"],
                           ["Constant velocity", f2(J["cv_ADE"]), f"{J['post_hoc_RMSE_cv']:.1f}", "n/a"],
                           ["Recent CFM", f2(r["ADE"]), f"{r['post_hoc_RMSE_K20']:.1f}", f"{r['post_hoc_RMSE_Kinf_est']:.1f}"],
                           ["Spaced CFM", f2(u["ADE"]), f"{u['post_hoc_RMSE_K20']:.1f}", f"{u['post_hoc_RMSE_Kinf_est']:.1f}"],
                           ["Change-selected CFM", f2(e["ADE"]), f"{e['post_hoc_RMSE_K20']:.1f}", f"{e['post_hoc_RMSE_Kinf_est']:.1f}"]],
      [3.4, 1.5, 1.5, 2.0], size=16, row_h=0.55)
textbox(s, 0.55, 4.6, 12.2, 2.2, [
    "Squared loss pushes the model toward the conditional mean, which minimises squared error, not mean Euclidean error. On RMSE, recent CFM roughly ties CV.",
    "The infinite-sample estimate subtracts the sample variance divided by 20 from each squared error. These are post-hoc analyses, not the pre-registered outcome, which remains ADE/FDE.",
], size=16)

s = new_slide("Backup · Heathrow per-window and B2 detail", kicker="Backup", backup=True)
table(s, 0.55, 1.55, 6.4, [["Arm (one seed)", "ADE (px)", "FDE (px)", "best step"],
                           ["Current frames only", f2(H["current_only"]["mean_ADE_px"]), f2(H["current_only"]["mean_FDE_px"]), H["current_only"]["best_step"]],
                           ["Recent B2", f2(H["recent_b2"]["mean_ADE_px"]), f2(H["recent_b2"]["mean_FDE_px"]), H["recent_b2"]["best_step"]],
                           ["Spaced B2", f2(H["spaced_b2"]["mean_ADE_px"]), f2(H["spaced_b2"]["mean_FDE_px"]), H["spaced_b2"]["best_step"]],
                           ["Feature-change B2", f2(H["feature_change_b2"]["mean_ADE_px"]), f2(H["feature_change_b2"]["mean_FDE_px"]), H["feature_change_b2"]["best_step"]],
                           ["Track-only", f2(H["track_only"]["mean_ADE_px"]), f2(H["track_only"]["mean_FDE_px"]), H["track_only"]["best_step"]]],
      [2.8, 1.2, 1.2, 1.2], size=15, row_h=0.52)
textbox(s, 7.2, 1.55, 5.7, 5.2, [
    "Recent minus feature change at B4: −0.366 px. Leave-one-window-out range is −0.722 to +0.175 px.",
    "The two policies kept different histories in 13 of 14 test windows.",
    "Windows start one frame apart, so the 14 test windows overlap heavily and come from one recording.",
    "Feature change ranks adjacent whole-frame ResNet18 distances, so a camera pan can look like aircraft motion.",
], size=16)
footer(s, "outputs/shared_memory_budget/FOUR_FRAME_AUDIT.md · run_584920/results.json")

s = new_slide("Backup · related diagnostics, outside the forecasting result", kicker="Backup", backup=True)
textbox(s, 0.55, 1.55, 12.2, 5.3, [
    [("Untimed video QA (Gemini 3.8 Flash, 4 recordings + 2 controls). ", T), ("With 4 history frames + 2 current frames, feature-change selection gave 4/4 answers correct in substance vs 0/4 for recent. Strict citation of both frozen evidence states was 0/4 in both arms. Both arms abstained correctly on 2/2 controls. Assistant-reviewed, previously inspected sources. It scores answers and citations, not forecasts.", {})],
    [("Why it connects. ", T), ("StreamChat (Xiong et al., ICLR 2025) motivates bounded streaming visual memory. AVIS (Jeddi et al., 2026) separates retained evidence from reasoning effort. Both support the visual-history question, not the JFK result.", {})],
    [("EU taxi-out extension. ", T), ("Local target preparation and paired scoring pass synthetic tests only. A real-flight score requires verified, video-aligned departures; none is available yet.", {})],
], size=17)
footer(s, "outputs/shared_memory_budget/gemini_six_recordings/untimed_v1/REPORT.md · docs/EU_AIRPORT_SCOPE.md")

s = new_slide("Backup · references, data and credits", kicker="Backup", backup=True)
textbox(s, 0.55, 1.5, 12.2, 5.4, [
    "Petit, Torun, Brusset, Kam, Bayen. FlowATC: Aircraft Trajectory Prediction via Flow Matching. arXiv:2609.16528, 2026.",
    "Navarro et al. Amelia: A Large Dataset and Benchmark for Airport Surface Movement Forecasting. arXiv:2407.21185. Data: AmeliaCMU/Amelia-10 (rev. 58b56f4).",
    "Wan et al. Future guided encoding and interaction-aware conditional flow matching for multimodal trajectory prediction. Neurocomputing 698:134250, 2026.",
    "Xiong et al. Streaming Video Understanding and Multi-round Interaction with Memory-enhanced Knowledge (StreamChat). ICLR 2025. arXiv:2501.13468.",
    "Jeddi et al. AVIS: Adaptive Test-Time Scaling for Vision-Language Models. arXiv:2606.11576, 2026.",
    "Heathrow footage: “RAF C-17 being marshalled at Heathrow”, Simon Boddy, CC BY-SA 2.0, Wikimedia Commons. Figures show derived coordinates only.",
    "Code: project repository (private), scripts/forecast_flow_pilot.py and scripts/shared_visual_memory.py. AI assistance was used for code, analysis and slide preparation. All results were recomputed from saved outputs.",
], size=15)

out = HERE / "FlowATC_Slot_A_Venkatesan.pptx"
prs.save(out)
print(out, count["n"], "slides")
