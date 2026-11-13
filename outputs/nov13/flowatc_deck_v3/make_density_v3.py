"""PROCEDURAL: numbers and one verified flight for the density point-forecast slides (main slide 7 and appendix A6, A7).
Reads outputs/forecast_pilot/jfk_single_trajectory_v1/results.json, asserts the table in the report, replays the density
support from the frozen draws with the project's own density_support function, and draws one illustrative original-cohort flight.
Metres. Average error = mean 3D position error over +5 to +30 s; endpoint error = 3D error at +30 s.
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/make_density_v3.py
"""
import ast
import json
from pathlib import Path

import matplotlib
import matplotlib.image
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
D = ROOT / "outputs/forecast_pilot/jfk_single_trajectory_v1"
R = json.loads((D / "results.json").read_text())
METH = ["constant_velocity", "sample_mean", "density_weighted_mean", "exponential_weighted_mean", "geometric_median", "density_selected"]
PH = {"arr": "arrival_proxy", "dep": "departure_proxy"}


def approx(a, b, tol=0.005):
    assert abs(a - b) <= tol, (a, b)


T = {"cells": {}, "paired": {}, "n": {}}
for coh in ("original", "fresh"):
    agg = R["cohorts"][coh]["aggregate"]
    for ph, key in PH.items():
        T["n"][f"{coh}:{ph}"] = agg[key]["n_windows"]
        for m in METH:
            e = agg[key]["errors_m"][m]["three_d"]
            T["cells"][f"{coh}:{ph}:{m}"] = [e["ade"], e["fde"]]
        T["paired"][f"{coh}:{ph}"] = {k: [v["three_d"]["mean"], v["three_d"]["ci95"]] for k, v in agg[key]["paired_ade_delta_m"].items()}
assert [T["n"][k] for k in ("original:arr", "original:dep", "fresh:arr", "fresh:dep")] == [58, 61, 77, 85]

# the table in the brief (later flights) and the report (original flights)
later = {"constant_velocity": ((150.91, 268.36), (501.34, 1124.40)), "sample_mean": ((118.45, 198.73), (271.31, 560.46)),
         "density_weighted_mean": ((116.29, 194.06), (272.77, 564.57)), "exponential_weighted_mean": ((117.07, 195.68), (271.86, 562.16)), "geometric_median": ((116.90, 195.11), (274.32, 568.88)),
         "density_selected": ((135.46, 215.86), (287.69, 575.30))}
orig = {"constant_velocity": ((161.16, 274.41), (635.82, 1408.45)), "sample_mean": ((125.93, 196.91), (238.64, 472.23)),
        "density_selected": ((138.78, 204.31), (261.93, 505.69)), "density_weighted_mean": ((124.62, 192.58), (240.48, 473.91)), "exponential_weighted_mean": ((124.54, 193.02), (239.47, 472.73)),
        "geometric_median": ((124.83, 192.53), (243.37, 479.55))}
for coh, tab in (("fresh", later), ("original", orig)):
    for m, (a, d_) in tab.items():
        for ph, (ade, fde) in (("arr", a), ("dep", d_)):
            approx(T["cells"][f"{coh}:{ph}:{m}"][0], ade); approx(T["cells"][f"{coh}:{ph}:{m}"][1], fde)

# claims
for coh in ("original", "fresh"):
    for ph in PH:
        c = lambda m, i=0: T["cells"][f"{coh}:{ph}:{m}"][i]
        assert c("density_selected") > c("sample_mean")                                    # one dense path raised mean error in all four groups
        assert c("density_selected", 1) > c("sample_mean", 1)                              # and endpoint error
        assert c("sample_mean") < c("constant_velocity") and c("density_selected") < c("constant_velocity")
        for m in ("density_weighted_mean", "geometric_median"):
            lo, hi = T["paired"][f"{coh}:{ph}"][f"{m}_minus_sample_mean"][1]
            assert lo < 0 < hi, (coh, ph, m)                                               # every paired interval includes zero
            better = c(m) < c("sample_mean")
            assert better == (ph == "arr"), (coh, ph, m)                                   # slightly better on arrivals, slightly worse on departures
            assert (c(m, 1) < c("sample_mean", 1)) == (ph == "arr")
sel = T["paired"]["fresh:arr"]["density_selected_minus_sample_mean"]; approx(sel[0], 17.01); approx(sel[1][0], 12.30); approx(sel[1][1], 21.96)
sel = T["paired"]["fresh:dep"]["density_selected_minus_sample_mean"]; approx(sel[0], 16.38); approx(sel[1][0], 5.79); approx(sel[1][1], 26.60)

# exponential-distance weighted mean (report): later arrivals -1.39 m (0.16 to 2.63 lower), later departures +0.55 m (-1.72 to +2.77), original arrivals and all direct Gaussian comparisons span zero
ex = lambda coh, ph: T["paired"][f"{coh}:{ph}"]["exponential_weighted_mean_minus_sample_mean"]
approx(ex("fresh", "arr")[0], -1.39); approx(ex("fresh", "arr")[1][0], -2.63); approx(ex("fresh", "arr")[1][1], -0.16)
approx(ex("fresh", "dep")[0], 0.55); approx(ex("fresh", "dep")[1][0], -1.72); approx(ex("fresh", "dep")[1][1], 2.77)
assert ex("original", "arr")[1][0] < 0 < ex("original", "arr")[1][1]
for coh in ("original", "fresh"):
    for ph in PH:
        lo, hi = T["paired"][f"{coh}:{ph}"]["exponential_weighted_mean_minus_density_weighted_mean"][1]
        assert lo < 0 < hi, (coh, ph)
# ---------- replay the density support from the frozen draws (original cohort) ----------
src = (ROOT / "scripts/score_jfk_single_trajectory.py").read_text()
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "density_support")
ns = {"np": np}
exec(ast.get_source_segment(src, fn), ns)
density_support = ns["density_support"]
frozen = np.load(ROOT / "outputs/forecast_pilot/jfk_3d_v1/test_predictions.npz")
saved = np.load(D / "original_predictions.npz")
S = frozen["samples"]; truth = saved["truth"]; phase = saved["phase"]
assert S.shape == (119, 20, 6, 3)
support = density_support(S)
weights = support / support.sum(axis=1, keepdims=True)
dwm = np.einsum("ns,nstc->ntc", weights, S)
support_e = density_support(S, exponential_distance=True)
ewm = np.einsum("ns,nstc->ntc", support_e / support_e.sum(axis=1, keepdims=True), S)
assert np.allclose(ewm, saved["exponential_weighted_mean"], atol=1e-6)
mean = S.mean(axis=1)
assert np.allclose(dwm, saved["density_weighted_mean"], atol=1e-6) and np.array_equal(support.argmax(axis=1), saved["selected_index"])
assert np.array_equal(mean, saved["sample_mean"]) and np.array_equal(truth, frozen["truth"])
err = lambda p: np.linalg.norm(p - truth, axis=-1)
for ph, key in PH.items():
    m_ = phase == key
    approx(err(dwm)[m_].mean(), T["cells"][f"original:{ph}:density_weighted_mean"][0]); approx(err(mean)[m_].mean(), T["cells"][f"original:{ph}:sample_mean"][0])
T["replay"] = {"flights": int(len(S)), "weights_match_saved": True, "selected_match_saved": True}

# ---------- the illustrative flight: largest change in average error from density weighting (original cohort) ----------
change = err(ewm).mean(axis=1) - err(mean).mean(axis=1)
i = int(np.argmax(np.abs(change)))
T["flight"] = {"index": i, "phase": str(phase[i]), "equal_ade": float(err(mean)[i].mean()), "density_ade": float(err(ewm)[i].mean()), "change": float(change[i]),
               "equal_fde": float(err(mean)[i][-1]), "density_fde": float(err(ewm)[i][-1]), "cv_ade": float(np.linalg.norm(frozen["cv"][i] - truth[i], axis=-1).mean()),
               "max_weight": float((support_e / support_e.sum(axis=1, keepdims=True))[i].max()), "min_weight": float((support_e / support_e.sum(axis=1, keepdims=True))[i].min()),
               "opposite_example": {"index": int(np.argmax(change)), "change": float(change.max())}}
T["flight"]["horizontal_ade_equal"] = float(np.linalg.norm((mean - truth)[i][:, :2], axis=-1).mean())
T["flight"]["horizontal_ade_density"] = float(np.linalg.norm((ewm - truth)[i][:, :2], axis=-1).mean())
T["flight"]["vertical_ade_equal"] = float(np.abs((mean - truth)[i][:, 2]).mean())
T["flight"]["vertical_ade_density"] = float(np.abs((ewm - truth)[i][:, 2]).mean())
T["flight"]["pooled_phase_mean_change"] = {ph: float((err(ewm)[phase == key].mean(axis=1) - err(mean)[phase == key].mean(axis=1)).mean()) for ph, key in PH.items()}

NAVY, TEAL, CORAL, SLATE, INK = "#0A1F33", "#0E8A8A", "#D4482F", "#4A5B6C", "#14263A"
plt.rcParams.update({"font.family": "Arial", "text.color": INK, "savefig.transparent": True, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#8795A1"})
z = np.zeros((1, 3))
path = lambda a: np.vstack([z, a])
t = np.arange(0, 31, 5)
fig, a1 = plt.subplots(figsize=(6.3, 3.5))
for s_ in S[i]:
    a1.plot(path(s_)[:, 0], path(s_)[:, 1], color="#8795A1", lw=0.9, alpha=0.45)
for arr, col, lab, ls in ((mean[i], NAVY, "equal-weight mean", "-"), (ewm[i], TEAL, "exponential-weighted mean", "--"), (truth[i], CORAL, "observed future", "-")):
    a1.plot(path(arr)[:, 0], path(arr)[:, 1], color=col, lw=2.6, ls=ls, label=lab, marker="o", ms=4)
a1.plot([], [], color="#8795A1", lw=1.2, label="20 generated paths")
a1.plot(0, 0, marker="s", color=INK, ms=6, ls="none", label="cutoff")
a1.set_xlabel("east of cutoff (m)", fontsize=12); a1.set_ylabel("north of cutoff (m)", fontsize=12)
a1.legend(fontsize=10.5, frameon=False, loc="best")
a1.set_aspect("equal", adjustable="datalim")
a1.tick_params(labelsize=11)
fig.tight_layout()
fig.savefig(OUT / "fig_density_flight.png", dpi=220, bbox_inches="tight", pad_inches=0.03); plt.close(fig)
im = matplotlib.image.imread(OUT / "fig_density_flight.png")
T["aspect"] = {"fig_density_flight.png": im.shape[0] / im.shape[1]}
(OUT / "density_numbers_v3.json").write_text(json.dumps(T, indent=1, default=float))
print("ok", T["flight"], T["aspect"])

# ---------- equation images for the method slide ----------
plt.rcParams.update({"mathtext.fontset": "stixsans"})


def eq_lines(name, lines, size):
    fig = plt.figure(figsize=(8, 0.85 * len(lines)))
    for n, ln in enumerate(lines):
        fig.text(0.0, 1 - (n + 0.5) / len(lines), ln, fontsize=size, color=NAVY, va="center", ha="left")
    fig.savefig(OUT / name, dpi=250, bbox_inches="tight", transparent=True, pad_inches=0.03); plt.close(fig)
    im_ = matplotlib.image.imread(OUT / name); T["aspect"][name] = im_.shape[0] / im_.shape[1]


eq_lines("eqd_main.png", [r"$s_i\;=\;\sum_{j\neq i}\exp\!\left(-\dfrac{d_{ij}}{2h}\right),\qquad w_i\;=\;\dfrac{s_i}{\sum_k s_k}$",
                          r"$\hat{p}(t)\;=\;\sum_i w_i\,p_i(t)$"], 27)
eq_lines("eqd_support.png", [r"$d_{ij}\;=\;\sqrt{\dfrac{1}{6}\sum_{t}\left\|p_i(t)-p_j(t)\right\|^{2}}\,,\qquad h\;=\;\mathrm{median}\ d_{ij}$",
                             r"$\mathrm{exponential:}\ \ s_i=\sum_{j\neq i}\exp\!\left(-\dfrac{d_{ij}}{2h}\right)$",
                             r"$\mathrm{Gaussian:}\ \ g_i=\sum_{j\neq i}\exp\!\left(-\dfrac{d_{ij}^{2}}{2h^{2}}\right)$"], 22)
eq_lines("eqd_mean.png", [r"$\mathrm{selected\ draw}\;=\;p_{i^{*}},\quad i^{*}=\arg\max_i\,s_i$",
                          r"$\hat{p}(t)\;=\;\sum_i w_i\,p_i(t),\qquad w_i\;=\;\dfrac{s_i}{\sum_k s_k}$"], 22)
(OUT / "density_numbers_v3.json").write_text(json.dumps(T, indent=1, default=float))
print("equations ok", {k: round(v, 3) for k, v in T["aspect"].items()})
