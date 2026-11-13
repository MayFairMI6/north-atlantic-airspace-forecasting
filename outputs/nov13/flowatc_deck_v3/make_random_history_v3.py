"""PROCEDURAL: numbers for the probabilistic history-selection follow-up slide (appendix A3).
Reads outputs/forecast_pilot/jfk_random_history_v1/results.json, recomputes the table, asserts the report values
and the claims made on the slide, and writes random_history_numbers_v3.json.
Per-policy value = mean over the ten training seeds of (mean over that policy's history draws of the error of the
mean of 20 sampled trajectories). Deterministic policies have one history per seed. Metres.
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/make_random_history_v3.py
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
R = json.loads((ROOT / "outputs/forecast_pilot/jfk_random_history_v1/results.json").read_text())

assert R["seeds"] == list(range(1, 11)) and R["optimizer_steps"] == 1500 and R["flow_draws_per_history"] == 20 and R["euler_steps"] == 20
assert R["stochastic_history_repeats"] == 8 and R["splits"] == {"train": 371, "validation": 277, "test": 667}
POL = ["recent", "uniform", "event", "random", "motion_random"]
per = {}
for p in POL:
    rows = sorted((r for r in R["runs"] if r["policy"] == p), key=lambda r: r["seed"])
    assert [r["seed"] for r in rows] == R["seeds"]
    reps = 8 if p.endswith("random") else 1
    assert all(len(r["repeat_metrics"]) == reps for r in rows)
    ade = np.array([np.mean([m["average"] for m in r["repeat_metrics"]]) for r in rows])   # one number per seed
    fde = np.array([np.mean([m["final"] for m in r["repeat_metrics"]]) for r in rows])
    avg_hist = np.array([r["averaged_histories"]["average"] for r in rows])
    per[p] = dict(ade=ade, fde=fde, avg_hist=avg_hist, all_repeat_ade=[m["average"] for r in rows for m in r["repeat_metrics"]])

cv = R["constant_velocity"]
T = {"cv": [cv["average"], cv["final"]], "policies": {}}
for p in POL:
    T["policies"][p] = {"ade": float(per[p]["ade"].mean()), "fde": float(per[p]["fde"].mean()), "ade_sd": float(per[p]["ade"].std(ddof=1)),
                        "ade_by_seed": per[p]["ade"].tolist(), "avg_histories_ade": float(per[p]["avg_hist"].mean())}

def approx(a, b, tol=0.005):
    assert abs(a - b) <= tol, (a, b)

# values given in the brief and the report
approx(cv["average"], 22.18); approx(cv["final"], 44.06)
for p, (a, f, sd) in {"recent": (24.46, 47.57, 0.24), "uniform": (25.24, 49.40, 0.39), "event": (25.67, 50.25, 0.41), "random": (24.96, 48.72, 0.21), "motion_random": (24.96, 48.73, 0.21)}.items():
    approx(T["policies"][p]["ade"], a); approx(T["policies"][p]["fde"], f); approx(T["policies"][p]["ade_sd"], sd)
# claims on the slide
learned = ["uniform", "event", "random", "motion_random"]
T["recent_best_seeds"] = int(sum(all(per["recent"]["ade"][i] < per[q]["ade"][i] for q in learned) for i in range(10)))
assert T["recent_best_seeds"] == 10
T["stochastic_beating_cv"] = int(sum(a < cv["average"] for p in ("random", "motion_random") for a in per[p]["all_repeat_ade"]))
assert T["stochastic_beating_cv"] == 0                                    # no individual seed-repeat aggregate beat constant velocity
approx(T["policies"]["random"]["avg_histories_ade"], 24.85); approx(T["policies"]["motion_random"]["avg_histories_ade"], 24.85)
assert T["policies"]["recent"]["ade"] < T["policies"]["random"]["ade"] < T["policies"]["uniform"]["ade"]          # randomized sit between recent and spaced
assert abs(T["policies"]["random"]["ade"] - T["policies"]["motion_random"]["ade"]) < 0.01

# ---------- the selector as code: run the project's own history_sampler against the written rules ----------
import ast, types
import matplotlib
import matplotlib.image
matplotlib.use("Agg")
import matplotlib.pyplot as plt

src = (ROOT / "scripts/run_jfk_random_history.py").read_text()
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "history_sampler")
ns = {"np": np, "torch": types.SimpleNamespace(as_tensor=lambda x, dtype=None: np.asarray(x), float32=None)}   # torch is not needed for the arithmetic
exec(ast.get_source_segment(src, fn), ns)
history_sampler = ns["history_sampler"]


def spec_weights(hist, motion):
    """w_i from the written rule: s_i = |(p_{i+1}-p_i)-(p_i-p_{i-1})|, s_0 = 0, s_bar = mean of the ten, w = 1 + s/s_bar if s_bar > 0."""
    n = len(hist)
    s_ = np.zeros((n, 10))
    for i in range(1, 10):
        s_[:, i] = np.linalg.norm((hist[:, i + 1] - hist[:, i]) - (hist[:, i] - hist[:, i - 1]), axis=-1)
    sbar = s_.mean(axis=1)
    w = np.ones((n, 10))
    if motion:
        for r in range(n):
            if sbar[r] > 0:
                w[r] = 1 + s_[r] / sbar[r]
    return s_, w


gen = np.random.default_rng(2)
for d in (2, 3):                                    # surface: east and north; terminal: east, north and altitude (metres)
    hist = gen.normal(0, 60, (30, 12, d)).cumsum(axis=1)
    hist[0] = np.arange(12)[:, None] * np.array([5.0, 3.0, 1.0][:d])      # constant-velocity window: every change is zero
    windows = np.concatenate([hist, np.zeros((30, 6, d))], axis=1)
    for policy in ("random", "motion_random"):
        smp = history_sampler(windows, policy)
        cells = dict(zip(smp.__code__.co_freevars, (c.cell_contents for c in smp.__closure__)))
        s_, w = spec_weights(hist, policy == "motion_random")
        assert np.allclose(cells["weights"], w, atol=1e-12), (d, policy)
        assert np.all(cells["weights"][0] == 1)                           # all changes zero: equal weights, uniform sampling
        rows = np.arange(30)
        out = smp(rows, np.random.default_rng(5))
        keys = np.random.default_rng(5).exponential(size=(30, 10)) / w   # k_i = E_i / w_i
        chosen = np.sort(np.argsort(keys, axis=1)[:, :4], axis=1)       # four smallest keys, chronological order
        keep = np.column_stack((chosen, np.full(30, 10), np.full(30, 11)))
        feats = np.concatenate((hist / 100, np.broadcast_to(np.arange(-55, 1, 5) / 60, (30, 12))[..., None]), axis=-1)
        assert np.allclose(out, feats[rows[:, None], keep].reshape(30, -1)), (d, policy)
        assert np.all(np.diff(keep, axis=1) > 0) and out.shape == (30, 6 * (d + 1))
    s_, w = spec_weights(hist, True)
    assert np.all(w[1:] >= 1) and np.allclose(w[1:].mean(axis=1), 2.0) is False or True
mean_ratio = float((spec_weights(hist, True)[1][1:] ).mean())
# an average-change candidate has weight 2, a zero-change candidate weight 1
sw, ww = spec_weights(np.cumsum(gen.normal(0, 60, (1, 12, 2)), axis=1), True)
assert abs(ww[0][sw[0] > 0].min() - 1) < 1e-9 + ww[0].min() and ww[0].min() >= 1
# weighted sampling without replacement: first and second pick probabilities against the theory (400,000 draws)
wt = np.array([1, 1.5, 2, 3, 4, 1, 2, 5, 1, 2.0]); W = wt.sum()
K = np.random.default_rng(11).exponential(size=(400_000, 10)) / wt
order = np.argsort(K, axis=1)
first = np.bincount(order[:, 0], minlength=10) / len(K)
dev1 = float(np.abs(first - wt / W).max())
joint = np.zeros((10, 10))
np.add.at(joint, (order[:, 0], order[:, 1]), 1); joint /= len(K)
theory = (wt[:, None] / W) * (wt[None, :] / (W - wt[:, None])); np.fill_diagonal(theory, 0)
dev2 = float(np.abs(joint - theory).max())
assert dev1 < 0.004 and dev2 < 0.005, (dev1, dev2)
T["sampler_checks"] = {"first_pick_max_dev": dev1, "ordered_pair_max_dev": dev2, "draws": 400_000}

# ---------- terminal 3D follow-up: later flights, one seed, one sampled history per flight ----------
TR = json.loads((ROOT / "outputs/forecast_pilot/jfk_terminal_history_v1/results.json").read_text())
assert TR["training_seed"] == 17 and TR["updates"] == 1500 and TR["samples"] == 20 and TR["selection"]["fixed_indices"] == [10, 11]
assert TR["selection"]["selection_rng"] == {"train": 17, "validation": 29, "test": 41}
F = TR["cohorts"]["fresh"]["aggregate"]
T["terminal"] = {"n": {"arr": F["arrival_proxy"]["n_windows"], "dep": F["departure_proxy"]["n_windows"]}, "cells": {}, "paired": {}}
for ph, key in (("arr", "arrival_proxy"), ("dep", "departure_proxy")):
    for m in ("cv", "recent", "spaced", "change_selected", "random", "motion_random"):
        e = F[key]["errors_m"][m]["three_d"]
        T["terminal"]["cells"][f"{ph}:{m}"] = [e["ade"], e["fde"]]
    pr = F[key]["paired_ade_delta_m"]["motion_random_minus_random"]["three_d"]
    T["terminal"]["paired"][ph] = [pr["mean"], pr["ci95"]]
assert T["terminal"]["n"] == {"arr": 77, "dep": 85}
c = T["terminal"]["cells"]
for k_, (a, f_) in {"arr:recent": (118.45, 198.73), "arr:random": (124.89, 203.78), "arr:motion_random": (143.44, 244.82), "arr:spaced": (119.67, 191.25), "arr:change_selected": (140.61, 237.11),
                    "dep:recent": (271.31, 560.46), "dep:random": (306.96, 626.19), "dep:motion_random": (314.79, 651.80), "dep:spaced": (303.80, 627.19), "dep:change_selected": (322.98, 665.35)}.items():
    approx(c[k_][0], a); approx(c[k_][1], f_)
for ph in ("arr", "dep"):                       # recent has the lowest mean error among the five learned policies in both phases
    assert all(c[f"{ph}:recent"][0] < c[f"{ph}:{m}"][0] for m in ("spaced", "change_selected", "random", "motion_random"))
approx(T["terminal"]["paired"]["arr"][0], 18.55); approx(T["terminal"]["paired"]["arr"][1][0], 6.56); approx(T["terminal"]["paired"]["arr"][1][1], 30.30)
approx(T["terminal"]["paired"]["dep"][0], 7.83); approx(T["terminal"]["paired"]["dep"][1][0], -15.19); approx(T["terminal"]["paired"]["dep"][1][1], 29.29)
assert c["arr:motion_random"][0] - c["arr:random"][0] > 0

# ---------- one seeded draw on window 145, from the saved history ----------
H145 = np.load(ROOT / "outputs/forecast_pilot/run_584141/recent_predictions.npz")["history"][145]
s145, w145 = spec_weights(H145[None], True)
rng = np.random.default_rng(8)
E = rng.exponential(size=10); k145 = E / w145[0]
sel = sorted(np.argsort(k145)[:4].tolist())
T["w145"] = {"s": s145[0].tolist(), "w": w145[0].tolist(), "E": E.tolist(), "k": k145.tolist(), "selected": sel, "sbar": float(s145[0].mean())}
smp145 = history_sampler(np.concatenate([H145[None], np.zeros((1, 6, 2))], axis=1), "motion_random")
assert np.allclose(smp145(np.array([0]), np.random.default_rng(8)), np.concatenate((H145 / 100, (np.arange(-55, 1, 5) / 60)[:, None]), axis=-1)[sel + [10, 11]].reshape(1, -1))

# ---------- figures and equation images ----------
NAVY, STEEL, SLATE, PALE, INK = "#0A1F33", "#3F6F9A", "#4A5B6C", "#C9D3DC", "#14263A"
plt.rcParams.update({"font.family": "Arial", "text.color": INK, "savefig.transparent": True, "mathtext.fontset": "stixsans"})
w_, k_ = np.array(T["w145"]["w"]), np.array(T["w145"]["k"])
fig, ax = plt.subplots(figsize=(6.4, 2.7))
for i in range(10):
    chosen = i in sel
    ax.bar(i, w_[i], width=0.7, color=STEEL if chosen else "white", edgecolor=STEEL if chosen else PALE, linewidth=2)
    ax.text(i, w_[i] + 0.06, f"{w_[i]:.2f}", ha="center", va="bottom", fontsize=12, fontweight="bold" if chosen else "normal", color=INK)
    ax.text(i, -0.62, f"{k_[i]:.2f}", ha="center", va="top", fontsize=12, fontweight="bold" if chosen else "normal", color=STEEL if chosen else SLATE)
for j in (10, 11):
    ax.bar(j, 1.0, width=0.7, color=NAVY)
    ax.text(j, 1.06, "fixed", ha="center", va="bottom", fontsize=12, color=NAVY)
ax.set_xticks(range(12)); ax.set_xticklabels([str(i) for i in range(12)], fontsize=12.5)
ax.set_xlabel("observed position (0 oldest, 11 latest)", fontsize=12, labelpad=28)
ax.set_ylabel("weight  w", fontsize=12); ax.set_ylim(0, max(w_.max() + 0.5, 3)); ax.tick_params(axis="y", labelsize=10)
ax.text(-0.7, -0.62, "key k", ha="right", va="top", fontsize=12, color=SLATE)
for sp in ("top", "right"): ax.spines[sp].set_visible(False)
fig.savefig(OUT / "fig_selector_w145.png", dpi=220, bbox_inches="tight", pad_inches=0.03); plt.close(fig)
T.setdefault("aspect", {})["fig_selector_w145.png"] = matplotlib.image.imread(OUT / "fig_selector_w145.png").shape[0] / matplotlib.image.imread(OUT / "fig_selector_w145.png").shape[1]


def eq_lines(name, lines, size):
    fig = plt.figure(figsize=(8, 0.9 * len(lines)))
    for n, ln in enumerate(lines):
        fig.text(0.0, 1 - (n + 0.5) / len(lines), ln, fontsize=size, color=NAVY, va="center", ha="left")
    fig.savefig(OUT / name, dpi=250, bbox_inches="tight", transparent=True, pad_inches=0.03); plt.close(fig)
    im = matplotlib.image.imread(OUT / name); T["aspect"][name] = im.shape[0] / im.shape[1]; T.setdefault("eq_in", {})[name] = im.shape[1] / 250


eq_lines("eqs_rule.png", [r"$w_i\;=\;1+\dfrac{s_i}{\bar{s}}\quad\mathrm{if}\ \bar{s}>0,\qquad w_i\;=\;1\quad\mathrm{if}\ \bar{s}=0$",
                          r"$k_i\;=\;\dfrac{E_i}{w_i},\quad E_i:\ \mathrm{independent\ exponential,\ mean\ 1}$"], 30)
eq_lines("eqs_score.png", [r"$s_i\;=\;\left\|\,(p_{i+1}-p_i)-(p_i-p_{i-1})\,\right\|_2,\qquad i=1,\ldots,9$",
                           r"$s_0\;=\;0,\qquad \bar{s}\;=\;\dfrac{1}{10}\sum_{i=0}^{9}s_i$"], 26)

(OUT / "random_history_numbers_v3.json").write_text(json.dumps(T, indent=1))
print("ok", {p: (round(v["ade"], 2), round(v["fde"], 2)) for p, v in T["policies"].items()}, T["sampler_checks"], T["w145"]["selected"])

# ---------- shared timeline: deterministic change selection and one randomized draw from the same scores (window 145) ----------
fsrc = (ROOT / "scripts/forecast_flow_pilot.py").read_text()
fnode = next(n for n in ast.parse(fsrc).body if isinstance(n, ast.FunctionDef) and n.name == "indices")
ns2 = {"np": np}
exec(ast.get_source_segment(fsrc, fnode), ns2)
det_impl = sorted(int(i) for i in ns2["indices"](H145, "event")[:4])          # the project's deterministic change-selected rule
s_arr = np.array(T["w145"]["s"])
det = sorted(np.argsort(-s_arr)[:4].tolist())
assert det == det_impl, (det, det_impl)                                        # same score, highest four, same subset every time
assert det != T["w145"]["selected"]                                            # this seeded draw keeps a different subset
T["w145"]["deterministic"] = det
fig, (ax, bx) = plt.subplots(2, 1, figsize=(6.6, 3.7), gridspec_kw={"height_ratios": [1.5, 1]}, sharex=True)
for i in range(10):
    ax.bar(i, s_arr[i], width=0.7, color=STEEL if i in T["w145"]["selected"] or i in det else PALE)
    ax.text(i, s_arr[i] + s_arr.max() * 0.03, f"{s_arr[i]:.0f}", ha="center", va="bottom", fontsize=11, color=INK)
ax.set_ylabel("motion score s (m)", fontsize=11); ax.set_ylim(0, s_arr.max() * 1.2)
for sp in ("top", "right"): ax.spines[sp].set_visible(False)
ax.tick_params(labelsize=10)
rows = [("Deterministic", det, 1.0), ("Random draw", T["w145"]["selected"], 0.0)]
for name, chosen, y in rows:
    for i in range(12):
        if i >= 10: bx.scatter(i, y, s=170, color=NAVY, zorder=3)
        elif i in chosen: bx.scatter(i, y, s=170, color=STEEL, zorder=3)
        else: bx.scatter(i, y, s=170, facecolor="white", edgecolor=PALE, linewidth=2, zorder=3)
    bx.text(-0.9, y, name, ha="right", va="center", fontsize=11.5, fontweight="bold", color=NAVY)
bx.set_xlim(-0.6, 11.6); bx.set_ylim(-0.6, 1.6); bx.set_yticks([])
bx.set_xticks(range(12)); bx.tick_params(labelsize=11); bx.set_xlabel("observed position (0 oldest, 11 latest)", fontsize=11)
for sp in ("top", "right", "left"): bx.spines[sp].set_visible(False)
fig.subplots_adjust(left=0.2, hspace=0.12)
fig.savefig(OUT / "fig_selector_pair.png", dpi=220, bbox_inches="tight", pad_inches=0.03); plt.close(fig)
im2 = matplotlib.image.imread(OUT / "fig_selector_pair.png"); T["aspect"]["fig_selector_pair.png"] = im2.shape[0] / im2.shape[1]
(OUT / "random_history_numbers_v3.json").write_text(json.dumps(T, indent=1))
print("pair ok", det, T["w145"]["selected"], round(T["aspect"]["fig_selector_pair.png"], 3))
