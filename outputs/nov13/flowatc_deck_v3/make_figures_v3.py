"""Figures and number table for the v3 Slot A deck.
Read-only on saved results. Writes PNGs and deck_numbers_v3.json next to this script.
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/make_figures_v3.py
"""
import json, collections
from pathlib import Path
import numpy as np, matplotlib, matplotlib.image
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
NAVY, TEAL, VIOLET, AMBER, CORAL, SLATE, MIST, INK = "#0A1F33", "#0E8A8A", "#6E56B8", "#E39B16", "#D4482F", "#4A5B6C", "#C9D3DC", "#14263A"
plt.rcParams.update({"font.family": "Arial", "font.size": 14, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#8795A1", "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "text.color": INK, "savefig.transparent": True})
def save(fig, name):
    fig.savefig(OUT / name, dpi=250, bbox_inches="tight"); plt.close(fig)
    h_, w_ = matplotlib.image.imread(OUT / name).shape[:2]; N.setdefault("aspect", {})[name] = h_ / w_
N = {}

# ---------- JFK primary run (GAIVI 584141) ----------
JFK = ROOT / "outputs/forecast_pilot/run_584141"
res = json.loads((JFK / "results.json").read_text())["policies"]
P = {p: np.load(JFK / f"{p}_predictions.npz") for p in ["recent", "uniform", "event"]}
truth, cv, hist = P["recent"]["truth"], P["recent"]["cv"], P["recent"]["history"]
m = lambda p, k: res[p]["metrics"]["all"][k]
N["jfk"] = {"cv": [m("recent", "cv_ADE"), m("recent", "cv_FDE")],
            **{p: [m(p, "flow_mean_ADE"), m(p, "flow_mean_FDE")] for p in P},
            "best_of_20": {p: [m(p, "minADE20"), m(p, "minFDE20")] for p in P},
            "energy": {p: m(p, "energy_score") for p in P},
            "params": res["recent"]["parameters"], "best_step": {p: res[p]["best_step"] for p in P}}
# recompute headline numbers from saved sample arrays (independent of results.json)
for p in P:
    s = P[p]["samples"]; e = np.linalg.norm(s.mean(1) - truth, axis=-1)
    assert abs(e.mean() - N["jfk"][p][0]) < 1e-3 and abs(e[:, -1].mean() - N["jfk"][p][1]) < 1e-3, p
# per-horizon mean-forecast error
N["jfk_horizon"] = {"cv": np.linalg.norm(cv - truth, axis=-1).mean(0).tolist(),
    **{p: np.linalg.norm(P[p]["samples"].mean(1) - truth, axis=-1).mean(0).tolist() for p in P}}

def idx(x, policy):
    if policy == "uniform": return np.array([0, 2, 4, 6, 10, 11])
    if policy == "recent": return np.arange(6, 12)
    v = np.diff(x, axis=0); s = np.zeros(10); s[1:] = np.linalg.norm(np.diff(v, axis=0)[:9], axis=1)
    return np.sort(np.r_[np.argsort(-s, kind="stable")[:4], 10, 11])

# ---------- window 145 ----------
W = 145
s = P["recent"]["samples"][W]; mean = s.mean(0); h = hist[W]; t_ = truth[W]; c_ = cv[W]; keep = idx(h, "recent")
err_cv = np.linalg.norm(c_ - t_, axis=-1); err_m = np.linalg.norm(mean - t_, axis=-1)
bo20 = np.linalg.norm(s - t_[None], axis=-1).mean(1).min()
N["w145"] = {"kept": {p: idx(h, p).tolist() for p in P}, "ADE_cv": err_cv.mean(), "ADE_mean": err_m.mean(), "FDE_cv": err_cv[-1], "FDE_mean": err_m[-1],
             "err_cv": err_cv.tolist(), "err_mean": err_m.tolist(), "best_of_20_ADE": bo20, "speed_mps": float(np.linalg.norm(h[-1] - h[-2]) / 5),
             "recent_ADE_all": float(np.linalg.norm(s.mean(0) - t_, axis=-1).mean())}
fig, ax = plt.subplots(figsize=(7.6, 6.2))
for k in range(20): ax.plot(np.r_[0, s[k, :, 0]], np.r_[0, s[k, :, 1]], color=TEAL, alpha=.22, lw=1.3, zorder=1)
ax.plot(h[:, 0], h[:, 1], "o", color=MIST, ms=8, zorder=2, label="Observed, dropped")
ax.plot(h[keep[:-2], 0], h[keep[:-2], 1], "o", color=TEAL, ms=9, zorder=3, label="Kept: recent four")
ax.plot(h[keep[-2:], 0], h[keep[-2:], 1], "o", color=NAVY, ms=10, zorder=4, label="Kept: latest two (define CV)")
ax.plot(np.r_[0, c_[:, 0]], np.r_[0, c_[:, 1]], "--s", color=SLATE, lw=2.4, ms=6, zorder=3, label="Constant-velocity path")
ax.plot(np.r_[0, mean[:, 0]], np.r_[0, mean[:, 1]], "-o", color=TEAL, lw=3.2, ms=6, zorder=5, label="Mean of 20 samples")
ax.plot(np.r_[0, t_[:, 0]], np.r_[0, t_[:, 1]], "-o", color=CORAL, lw=3.2, ms=6, zorder=6, label="Realized future (scoring only)")
for i, tt in enumerate(range(5, 31, 5)):
    if tt in (10, 20, 30): ax.annotate(f"+{tt} s", (t_[i, 0], t_[i, 1]), textcoords="offset points", xytext=(-4, 9), fontsize=11, color=CORAL, ha="center")
ax.set_xlabel("x (m, relative to last observed position)", fontsize=13); ax.set_ylabel("y (m, relative to last observed position)", fontsize=13)
ax.set_aspect("equal", adjustable="datalim"); ax.grid(alpha=.25); ax.tick_params(labelsize=12)
ax.legend(fontsize=11.5, frameon=False, loc="best")
save(fig, "fig_w145.png")


# ---------- question figure: one real JFK track (window 145) ----------
fig, ax = plt.subplots(figsize=(6.4, 5.0))
ax.plot(h[:, 0], h[:, 1], "-", color=MIST, lw=2, zorder=1)
for i in range(12):
    last2 = i >= 10
    ax.scatter(h[i, 0], h[i, 1], s=150 if last2 else 120, facecolor=NAVY if last2 else "white", edgecolor=NAVY if last2 else TEAL, lw=2.2, zorder=3)
for i in (0, 4, 8, 11):
    lab = "0 s" if i == 11 else f"−{abs(-55 + 5 * i)} s"
    ax.annotate(lab, (h[i, 0], h[i, 1]), textcoords="offset points", xytext=(11, 2) if i != 11 else (9, 8), fontsize=11.5, color=SLATE, ha="left", va="center" if i != 11 else "bottom")
ax.plot(np.r_[0, t_[:, 0]], np.r_[0, t_[:, 1]], ":", color=CORAL, lw=2, zorder=2)
ax.scatter(t_[:, 0], t_[:, 1], s=110, facecolor="white", edgecolor=CORAL, lw=2.2, zorder=3)
ax.annotate("+30 s", (t_[-1, 0], t_[-1, 1]), textcoords="offset points", xytext=(0, 12), fontsize=11.5, color=CORAL, ha="center")
ax.scatter([], [], s=120, facecolor="white", edgecolor=TEAL, lw=2.2, label="Observed (earlier ten)")
ax.scatter([], [], s=150, color=NAVY, label="Observed (latest two)")
ax.scatter([], [], s=110, facecolor="white", edgecolor=CORAL, lw=2.2, label="Realized future, +5 to +30 s")
ax.legend(frameon=False, fontsize=12, loc="upper right")
ax.set_xlim(-190, 150); ax.set_ylim(-30, 225); ax.set_aspect("equal", adjustable="box"); ax.grid(alpha=.25)
ax.set_xlabel("x (m from last observed position)", fontsize=13); ax.set_ylabel("y (m)", fontsize=13); ax.tick_params(labelsize=12)
save(fig, "fig_question_track.png")


# ---------- typeset equations for slide 5 ----------
matplotlib.rcParams["mathtext.fontset"] = "stixsans"
EQ = {
    "eq1": r"$\mathrm{CV}_k = k\,(p_{\mathrm{last}} - p_{\mathrm{prev}})$",
    "eq2": r"$r = (\mathrm{future} - \mathrm{CV})\,/\,100$",
    "eq3": r"$x_t = (1-t)\,z + t\,r$" + "\n" + r"$\mathcal{L} = \|\,v_\theta - (r - z)\,\|^2$",
    "eq4": r"$x \leftarrow x + v_\theta(x, h, t)\,/\,20$",
    "eq5": r"$\hat{y} = \mathrm{CV} + 100\cdot\overline{x}$",
}
for k, tex in EQ.items():
    fig = plt.figure(figsize=(3, 1)); fig.text(0, 0.5, tex, fontsize=26, color=INK, va="center", ha="left", linespacing=1.5)
    save(fig, f"{k}.png")
    N.setdefault("eq_w", {})[f"{k}.png"] = matplotlib.image.imread(OUT / f"{k}.png").shape[1] / 250

# ---------- seed sweep ----------
rows = [json.loads(l) for l in (ROOT / "outputs/nov13/posthoc_seed_sweep/seed_sweep_1500steps.jsonl").read_text().splitlines()]
by = collections.defaultdict(dict)
for r in rows: by[r["seed"]][r["policy"]] = r
seeds = sorted(by)
def order(d, k): return "".join(sorted("RSC", key=lambda c: d[{"R": "recent", "S": "uniform", "C": "event"}[c]][k]))
summary = {}
for k in ("ADE20", "ADE200"):
    summary[k] = dict(recent_best=sum(d["recent"][k] < min(d["uniform"][k], d["event"][k]) for d in by.values()),
                      full_order=sum(order(d, k) == "RSC" for d in by.values()),
                      below_cv=sum(p[k] < p["cvADE"] for d in by.values() for p in d.values()))
    for p in ("recent", "uniform", "event"):
        v = np.array([by[s_][p][k] for s_ in seeds]); summary[k][p] = [v.mean(), v.std(ddof=1)]
summary["FDE200"] = {p: float(np.mean([by[s_][p]["FDE200"] for s_ in seeds])) for p in ("recent", "uniform", "event")}
N["seeds"] = summary
cols = {"recent": TEAL, "uniform": VIOLET, "event": AMBER}
fig = plt.figure(figsize=(9.4, 4.7)); gs = fig.add_gridspec(1, 2, width_ratios=[1.5, 1], wspace=0.12)
ax = fig.add_subplot(gs[0]); ay = fig.add_subplot(gs[1])
for i, sd in enumerate(seeds):
    for p in cols:
        ax.scatter(by[sd][p]["ADE200"], i, s=95, color=cols[p], zorder=3)
ax.axvline(22.184, color=SLATE, ls="--", lw=2); ax.text(22.25, -0.9, "Constant velocity 22.18 m", color=SLATE, fontsize=12.5, va="center")
ax.set_yticks(range(10)); ax.set_yticklabels([f"seed {s_}" for s_ in seeds], fontsize=12.5); ax.invert_yaxis()
ax.set_xlim(21.6, 27.0); ax.set_ylim(9.6, -1.4); ax.set_xlabel("JFK test ADE, 200 samples per fit (m)", fontsize=13.5); ax.tick_params(axis="x", labelsize=12.5); ax.grid(axis="x", alpha=.25)
for c, l in [(TEAL, "Recent"), (VIOLET, "Spaced"), (AMBER, "Change-selected")]: ax.scatter([], [], s=95, color=c, label=l)
ax.legend(frameon=False, fontsize=12, ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.30), columnspacing=1.2, handletextpad=.3)
ay.set_xlim(0, 2); ay.set_ylim(9.6, -1.4); ay.axis("off")
for j, (k, lab) in enumerate([("ADE20", "20 samples"), ("ADE200", "200 samples")]):
    ay.text(j + .5, -0.9, lab, ha="center", va="center", fontsize=13, weight="bold")
    for i, sd in enumerate(seeds):
        o = order(by[sd], k); ok = o == "RSC"
        ay.add_patch(plt.Rectangle((j + .06, i - .38), .88, .76, color=TEAL if ok else AMBER, alpha=.92, lw=0))
        ay.text(j + .5, i, " < ".join(o), ha="center", va="center", fontsize=12.5, color="white", weight="bold")
ay.text(1.0, 10.6, "Order by ADE, best first\nR recent · S spaced · C change", ha="center", va="center", fontsize=12, color=SLATE)
save(fig, "fig_seeds.png")

# ---------- Heathrow ----------
H = ROOT / "outputs/shared_memory_budget/run_584920"
hr = {}
for n in ["track_only", "recent_b4", "feature_change_b4", "spaced_b4", "current_only", "recent_b2", "feature_change_b2", "spaced_b2"]:
    z = np.load(H / f"{n}_predictions.npz", allow_pickle=True); e = np.linalg.norm(z["samples"].mean(1) - z["truth"], axis=-1)
    hr[n] = dict(ade=float(e.mean()), fde=float(e[:, -1].mean()), per_window_ade=e.mean(1).tolist(), cases=[str(c) for c in z["case_ids"]]); cvz = z
ecv = np.linalg.norm(cvz["cv"] - cvz["truth"], axis=-1)
hr["cv"] = dict(ade=float(ecv.mean()), fde=float(ecv[:, -1].mean()), per_window_ade=ecv.mean(1).tolist())
N["heathrow"] = {k: [v["ade"], v["fde"]] for k, v in hr.items()}
a, b = np.array(hr["recent_b4"]["per_window_ade"]), np.array(hr["feature_change_b4"]["per_window_ade"])
loo = [float(np.delete(a - b, i).mean()) for i in range(14)]
N["heathrow_extra"] = dict(recent_minus_change_mean=float((a - b).mean()), loo_min=min(loo), loo_max=max(loo), recent_wins=int((a < b).sum()), change_wins=int((b < a).sum()), n=14)
ci = hr["recent_b4"]["cases"].index("heathrow_006"); N["heathrow_006"] = {k: hr[k]["per_window_ade"][ci] for k in hr}
z = {n: np.load(H / f"{n}_predictions.npz", allow_pickle=True) for n in ["track_only", "recent_b4", "feature_change_b4"]}
tr = z["recent_b4"]["truth"][ci]; cvp = z["recent_b4"]["cv"][ci]
N["heathrow_006"]["final_err"] = {"recent": float(np.linalg.norm(z["recent_b4"]["samples"][ci].mean(0) - tr, axis=-1)[-1]),
    "change": float(np.linalg.norm(z["feature_change_b4"]["samples"][ci].mean(0) - tr, axis=-1)[-1]),
    "track": float(np.linalg.norm(z["track_only"]["samples"][ci].mean(0) - tr, axis=-1)[-1]), "cv": float(np.linalg.norm(cvp - tr, axis=-1)[-1])}
N["heathrow_006"]["x_final"] = {"truth": float(tr[-1, 0]), "recent": float(z["recent_b4"]["samples"][ci].mean(0)[-1, 0]), "change": float(z["feature_change_b4"]["samples"][ci].mean(0)[-1, 0])}
obs = np.array([[286.78, 161.02], [286.99, 161.73]])  # two shared observed points (CODE_WALKTHROUGH.md step 1)
fig, (ax, ay) = plt.subplots(1, 2, figsize=(9.8, 3.9), gridspec_kw=dict(width_ratios=[1.15, 1], wspace=.3))
def path(arr): return np.r_[obs[-1:], arr]
ax.plot(path(tr)[:, 0], path(tr)[:, 1], "-o", color=CORAL, lw=3.2, ms=6, label="Annotated reference", zorder=6)
ax.plot(path(cvp)[:, 0], path(cvp)[:, 1], "--o", color=SLATE, lw=2.3, ms=5, label="Constant velocity", zorder=3)
ax.plot(path(z["track_only"]["samples"][ci].mean(0))[:, 0], path(z["track_only"]["samples"][ci].mean(0))[:, 1], "-o", color=NAVY, lw=2.4, ms=5, label="Track-only flow", zorder=4)
ax.plot(path(z["recent_b4"]["samples"][ci].mean(0))[:, 0], path(z["recent_b4"]["samples"][ci].mean(0))[:, 1], "-o", color=TEAL, lw=3, ms=6, label="Recent four frames", zorder=5)
ax.plot(path(z["feature_change_b4"]["samples"][ci].mean(0))[:, 0], path(z["feature_change_b4"]["samples"][ci].mean(0))[:, 1], "-o", color=AMBER, lw=3, ms=6, label="Feature-change four frames", zorder=5)
ax.plot(obs[:, 0], obs[:, 1], "s", color=INK, ms=9, label="Shared observed points", zorder=7)
ax.invert_yaxis(); ax.set_xlabel("Image x (px, 640×360 frame)", fontsize=12.5); ax.set_ylabel("Image y (px, downward)", fontsize=12.5); ax.grid(alpha=.25); ax.tick_params(labelsize=11.5)
ax.legend(frameon=False, fontsize=10.5, loc="lower left", bbox_to_anchor=(0.0, -0.02), labelspacing=.3)
xs = [1, 2, 3]
for nm, c, ls, lab in [("track_only", NAVY, "-", "Track-only flow"), ("cv", SLATE, "--", "Constant velocity"), ("recent_b4", TEAL, "-", "Recent four frames"), ("feature_change_b4", AMBER, "-", "Feature-change four frames")]:
    if nm == "cv": e = np.linalg.norm(cvp - tr, axis=-1)
    else: e = np.linalg.norm(z[nm]["samples"][ci].mean(0) - tr, axis=-1)
    ay.plot(xs, e, ls, marker="o", color=c, lw=3, ms=7); ay.text(3.06, e[-1], f"{e[-1]:.1f}", color=c, va="center", fontsize=12, weight="bold")
ay.set_xticks(xs); ay.set_xticklabels(["+1 s", "+2 s", "+3 s"]); ay.set_xlim(0.8, 3.4); ay.set_ylim(0, 24); ay.grid(alpha=.25)
ay.set_xlabel("Approximate time after cutoff", fontsize=12.5); ay.set_ylabel("Error of the mean forecast (px)", fontsize=12.5); ay.tick_params(labelsize=11.5)
save(fig, "fig_heathrow006.png")


# ---------- geometric median versus mean (post-hoc check on saved JFK samples) ----------
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from score_jfk_geometric_median import geometric_median
GM = json.loads((ROOT / "outputs/forecast_pilot/jfk_geometric_median_v1/results.json").read_text())["policies"]
N["median"] = {k: dict(mean=[v["scores"]["sample_mean"]["ade_m"], v["scores"]["sample_mean"]["fde_m"]],
                       median=[v["scores"]["geometric_median"]["ade_m"], v["scores"]["geometric_median"]["fde_m"]],
                       cv=[v["scores"]["cv"]["ade_m"], v["scores"]["cv"]["fde_m"]],
                       diff=v["median_minus_mean"]["ade_m"], ci=v["median_minus_mean"]["ade_95pct_m"], fde_diff=v["median_minus_mean"]["fde_m"],
                       lower=v["median_minus_mean"]["windows_with_lower_ade"], within=v["within_sample_distance_reduction_m"],
                       by_horizon=v["median_minus_mean"]["by_horizon_m"]) for k, v in GM.items()}
# independent recomputation of the recent-history median score from the saved samples
_clouds = P["recent"]["samples"].transpose(0, 2, 1, 3).reshape(-1, 20, 2).astype("float64")
_med = geometric_median(_clouds).reshape(len(truth), 6, 2)
_e = np.linalg.norm(_med - truth, axis=-1)
assert abs(_e.mean() - N["median"]["recent"]["median"][0]) < 1e-6 and abs(_e[:, -1].mean() - N["median"]["recent"]["median"][1]) < 1e-6
N["median_w145"] = dict(mean=P["recent"]["samples"][145, :, 5].mean(0).tolist(), median=_med[145, 5].tolist(), cv=cv[145, 5].tolist(), truth=truth[145, 5].tolist(),
                        err_mean=float(np.linalg.norm(P["recent"]["samples"][145, :, 5].mean(0) - truth[145, 5])), err_median=float(np.linalg.norm(_med[145, 5] - truth[145, 5])))
cl = P["recent"]["samples"][145, :, 5]; w = N["median_w145"]
fig, ax = plt.subplots(figsize=(6.0, 4.5))
ax.scatter(cl[:, 0], cl[:, 1], s=55, color=TEAL, alpha=.35, label="20 generated positions", zorder=2)
ax.scatter(*w["cv"], marker="s", s=120, color=SLATE, label="Constant velocity", zorder=4)
ax.scatter(*w["mean"], marker="D", s=140, color=TEAL, edgecolor=NAVY, lw=1.5, label="Sample mean", zorder=5)
ax.scatter(*w["median"], marker="*", s=300, color=VIOLET, edgecolor=NAVY, lw=1.2, label="Geometric median", zorder=5)
ax.scatter(*w["truth"], marker="o", s=150, color=CORAL, edgecolor=NAVY, lw=1.5, label="Observed position", zorder=6)
ax.set_xlabel("x at +30 s (m from last observed position)", fontsize=12.5); ax.set_ylabel("y (m)", fontsize=12.5)
ax.grid(alpha=.25); ax.tick_params(labelsize=11.5); ax.legend(frameon=False, fontsize=11, loc="upper right")
ax.set_xlim(60, 215); ax.set_ylim(-125, 95)
save(fig, "fig_median_window.png")
# typeset objectives
matplotlib.rcParams["mathtext.fontset"] = "stixsans"
for k, tex in {"eqmean": r"$\mathrm{mean}:\ \min_q\ \sum_j \|q-y_j\|^{2}$", "eqmedian": r"$\mathrm{median}:\ \min_q\ \sum_j \|q-y_j\|$"}.items():
    fig = plt.figure(figsize=(3, 1)); fig.text(0, 0.5, tex, fontsize=26, color=INK, va="center", ha="left")
    save(fig, f"{k}.png"); N.setdefault("eq_w", {})[f"{k}.png"] = matplotlib.image.imread(OUT / f"{k}.png").shape[1] / 250
# compact Heathrow trajectory panel for the merged slide
_z = {n: np.load(H / f"{n}_predictions.npz", allow_pickle=True) for n in ["track_only", "recent_b4", "feature_change_b4"]}
fig, ax = plt.subplots(figsize=(6.2, 3.5))
def _path(arr): return np.r_[obs[-1:], arr]
ax.plot(_path(tr)[:, 0], _path(tr)[:, 1], "-o", color=CORAL, lw=3.4, ms=6, label="Annotated reference", zorder=6)
ax.plot(_path(_z["track_only"]["samples"][ci].mean(0))[:, 0], _path(_z["track_only"]["samples"][ci].mean(0))[:, 1], "-o", color=NAVY, lw=2.4, ms=5, label="Track-only flow", zorder=4)
ax.plot(_path(_z["recent_b4"]["samples"][ci].mean(0))[:, 0], _path(_z["recent_b4"]["samples"][ci].mean(0))[:, 1], "-o", color=TEAL, lw=3, ms=6, label="Recent four frames", zorder=5)
ax.plot(_path(_z["feature_change_b4"]["samples"][ci].mean(0))[:, 0], _path(_z["feature_change_b4"]["samples"][ci].mean(0))[:, 1], "-o", color=AMBER, lw=3, ms=6, label="Feature-change four frames", zorder=5)
ax.plot(obs[:, 0], obs[:, 1], "s", color=INK, ms=9, label="Shared observed points", zorder=7)
ax.invert_yaxis(); ax.set_xlabel("Image x (px)", fontsize=12.5); ax.set_ylabel("Image y (px, downward)", fontsize=12.5); ax.grid(alpha=.25); ax.tick_params(labelsize=11.5)
ax.legend(frameon=False, fontsize=10.5, loc="lower left", labelspacing=.3)
save(fig, "fig_heathrow006_traj.png")


# ---------- JFK terminal 3D hybrid (fresh-date replication and exploratory follow-up) ----------
HY = json.loads((ROOT / "outputs/forecast_pilot/jfk_hybrid_v1/results.json").read_text())
HC = HY["cohorts"]
def _e(c, ph, m, ax, k="ade"): return HC[c]["aggregate"][ph]["errors_m"][m][ax][k]
PH = {"arr": "arrival_proxy", "dep": "departure_proxy"}
hyb = {"n": {c: {k: HC[c]["aggregate"][v]["n_windows"] for k, v in PH.items()} for c in HC}, "metrics": {}, "paired": {}, "by_date": {}, "by_horizon": {}, "validation": HY["validation_vertical_ade_m"], "route": HY["frozen_route"], "dedicated_parameters": HY["dedicated_horizontal"]["parameters"]}
for c in HC:
    for k, v in PH.items():
        hyb["metrics"][f"{c}_{k}"] = {m: {ax: [_e(c, v, m, ax, "ade"), _e(c, v, m, ax, "fde")] for ax in ("horizontal", "vertical", "three_d")} for m in ("cv", "cv_z_fit", "full_flow", "hybrid", "dedicated_horizontal_hybrid")}
for k, v in PH.items():
    pr = HC["fresh"]["aggregate"][v]["paired_ade_delta_m"]
    hyb["paired"][k] = {"hyb_vs_flow": {ax: [pr["hybrid_minus_full_flow"][ax]["mean"], pr["hybrid_minus_full_flow"][ax]["ci95"]] for ax in ("vertical", "three_d")},
                        "ded_vs_hyb": {ax: [pr["dedicated_horizontal_hybrid_minus_hybrid"][ax]["mean"], pr["dedicated_horizontal_hybrid_minus_hybrid"][ax]["ci95"]] for ax in ("horizontal", "three_d")}}
    hyb["by_date"][k] = {d: dict(n=x[v]["n_windows"], hyb_minus_flow=x[v]["errors_m"]["hybrid"]["three_d"]["ade"] - x[v]["errors_m"]["full_flow"]["three_d"]["ade"],
                                  ded_minus_hyb=x[v]["errors_m"]["dedicated_horizontal_hybrid"]["three_d"]["ade"] - x[v]["errors_m"]["hybrid"]["three_d"]["ade"]) for d, x in HC["fresh"]["by_date"].items()}
    hyb["by_horizon"][k] = {h: HC["fresh"]["by_horizon"][h][v]["errors_m"]["hybrid"]["three_d"]["ade"] - HC["fresh"]["by_horizon"][h][v]["errors_m"]["full_flow"]["three_d"]["ade"] for h in ("5", "15", "30")}
allf = HC["fresh"]["aggregate"]["all"]["errors_m"]
hyb["pooled_fresh_3d"] = {"full_flow": allf["full_flow"]["three_d"]["ade"], "hybrid": allf["hybrid"]["three_d"]["ade"], "route": allf["hybrid_validation_route"]["three_d"]["ade"]}
N["hybrid"] = hyb
# assertions against the report's headline values
_f = hyb["metrics"]
assert abs(_f["fresh_arr"]["full_flow"]["vertical"][0] - 20.84) < .005 and abs(_f["fresh_arr"]["hybrid"]["vertical"][0] - 12.45) < .005
assert abs(_f["fresh_arr"]["full_flow"]["three_d"][0] - 118.45) < .005 and abs(_f["fresh_arr"]["hybrid"]["three_d"][0] - 116.43) < .005
assert abs(_f["fresh_dep"]["full_flow"]["vertical"][0] - 30.16) < .005 and abs(_f["fresh_dep"]["hybrid"]["vertical"][0] - 45.43) < .005
assert abs(_f["fresh_dep"]["full_flow"]["three_d"][0] - 271.31) < .005 and abs(_f["fresh_dep"]["hybrid"]["three_d"][0] - 276.74) < .005
assert abs(hyb["by_horizon"]["dep"]["30"] - 11.72) < .005 and abs(_f["fresh_arr"]["dedicated_horizontal_hybrid"]["three_d"][0] - 106.59) < .005
assert hyb["n"]["fresh"] == {"arr": 77, "dep": 85} and hyb["n"]["original"] == {"arr": 58, "dep": 61}
assert all(v["hyb_minus_flow"] < 0 for v in hyb["by_date"]["arr"].values()) and all(v["hyb_minus_flow"] > 0 for v in hyb["by_date"]["dep"].values())
assert abs(hyb["pooled_fresh_3d"]["full_flow"] - 198.66) < .005 and abs(hyb["pooled_fresh_3d"]["hybrid"] - 200.54) < .005 and abs(hyb["pooled_fresh_3d"]["route"] - 197.70) < .005

# ---------- tables copied from audited result files ----------
hist_res = json.loads((ROOT / "outputs/forecast_pilot/amelia_history_ablation_v1/evaluation/results.json").read_text())
N["airports3"] = {"n": {a: v["n"] for a, v in hist_res["airports"].items()},
    "arms": {a: {k: [v2["ade_m"], v2["fde_m"]] for k, v2 in v["arms"].items()} for a, v in hist_res["airports"].items()},
    "equal": {k: [v["ade_m"], v["fde_m"]] for k, v in hist_res["equal_airport_mean"].items()}}
dr = json.loads((ROOT / "outputs/forecast_pilot/amelia_direct_residual_v1/evaluation/results.json").read_text())
N["direct"] = {"equal": {k: [v["ade_m"], v["fde_m"]] for k, v in dr["equal_airport_mean"].items()},
               "airports": {a: {k: [v2["ade_m"], v2["fde_m"]] for k, v2 in v["arms"].items()} for a, v in dr["airports"].items()}}
fr = json.loads((ROOT / "outputs/forecast_pilot/international_actual_time_fresh_v1/fresh_results.json").read_text())
N["actual_time_airports"] = {a: {"windows": v["windows"], "routed_actual": v["routed_actual"], "routed_fixed": v["routed_fixed"],
                                "ade": {k: v["scores"][k]["ade_m"] for k in v["scores"] if "ade_m" in v["scores"][k]}} for a, v in fr["airports"].items()}
N["actual_time_paired"] = {k: [v["mean"], v["95pct_interval"]] for k, v in fr["equal_airport"]["paired"].items()}
me = json.loads((ROOT / "outputs/forecast_pilot/international_metar_v1/results.json").read_text())
N["metar"] = {"equal": {k: [v["ade_m"], v["fde_m"]] for k, v in me["equal_airport"].items()},
              "paired": {k: [v["ade_m"], v["ade_95pct_m"]] for k, v in me["paired"].items()}}
at = {}
for key, lab in [("cv","nominal_cv"),("flow","always_flow"),("fixed","fixed_routing"),("actual","actual_routing"),("actual_with_elapsed_cv_fallback","actual_routing_cv_fallback"),("elapsed_cv","actual_time_cv")]:
    a_ = [fr["airports"][a]["scores"][key] for a in ("EGLL","EHAM")]
    at[lab] = {"EGLL": a_[0]["ade_m"], "EHAM": a_[1]["ade_m"], "ade": float(np.mean([x["ade_m"] for x in a_])), "fde": float(np.mean([x["fde_m"] for x in a_]))}
N["actual_time_table"] = at
rep = dict(nominal_cv=44.53, always_flow=50.28, fixed_routing=46.94, actual_routing=43.98, actual_routing_cv_fallback=32.70, actual_time_cv=32.22)
for k, v in rep.items(): assert abs(at[k]["ade"] - v) < 0.006, (k, at[k]["ade"], v)
fde_rep = dict(nominal_cv=81.89, always_flow=94.20, fixed_routing=86.48, actual_routing=80.86, actual_routing_cv_fallback=65.63, actual_time_cv=65.19)
for k, v in fde_rep.items(): assert abs(at[k]["fde"] - v) < 0.006, (k, at[k]["fde"], v)
N["actual_time_calls"] = {"always_flow": 766, "fixed": sum(fr["airports"][a]["routed_fixed"] for a in fr["airports"]), "actual": sum(fr["airports"][a]["routed_actual"] for a in fr["airports"])}
assert N["actual_time_calls"]["fixed"] == 453 and N["actual_time_calls"]["actual"] == 117
(OUT / "deck_numbers_v3.json").write_text(json.dumps(N, indent=1, default=float))
print(json.dumps({k: N[k] for k in ["jfk", "w145", "heathrow", "heathrow_extra", "heathrow_006", "seeds"]}, indent=1, default=float)[:3800])
