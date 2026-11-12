"""Figures and verified numbers for the November 13 FlowATC deck.

Read-only with respect to experiment outputs: loads saved predictions from
GAIVI runs 584141 (JFK) and 584920 (Heathrow) and writes PNGs plus
deck_numbers.json into this folder. No training, sampling or network access.

Run from the project root:
    .venv/bin/python outputs/nov13/flowatc_deck/make_figures.py
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
JFK = ROOT / "outputs/forecast_pilot/run_584141"
HEATHROW = ROOT / "outputs/shared_memory_budget/run_584920"
EXAMPLE = 145  # JFK test window used for the worked example (CFM and CV errors similar)
NAVY, TEAL, ORANGE, GREY, BLUE = "#142D40", "#00777B", "#C4511F", "#6B7A86", "#2952A3"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 15, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#55636E",
                     "axes.labelcolor": NAVY, "xtick.color": NAVY, "ytick.color": NAVY})


def jfk_indices(x, policy):
    """Copy of scripts/forecast_flow_pilot.py:indices (hash-frozen runner)."""
    if policy == "uniform":
        return np.array([0, 2, 4, 6, 10, 11])
    if policy == "recent":
        return np.arange(6, 12)
    v = np.diff(x, axis=0)
    score = np.zeros(10)
    score[1:] = np.linalg.norm(np.diff(v, axis=0)[:9], axis=1)
    return np.sort(np.r_[np.argsort(-score, kind="stable")[:4], 10, 11])


def load_jfk():
    out = {}
    for p in ["recent", "uniform", "event"]:
        d = np.load(JFK / f"{p}_predictions.npz")
        out[p] = {k: d[k] for k in d.files}
    return out


def track_ids():
    man = json.loads((ROOT / "outputs/forecast_pilot/windows_manifest.json").read_text())
    return np.array([r["id"] for r in man if r["split"] == "test"])


def cluster_ci(diff, ids, reps=4000, seed=0):
    rng = np.random.default_rng(seed)
    uniq = np.unique(ids)
    groups = [np.where(ids == u)[0] for u in uniq]
    means = []
    for _ in range(reps):
        pick = rng.integers(0, len(uniq), len(uniq))
        means.append(diff[np.concatenate([groups[i] for i in pick])].mean())
    return [float(v) for v in np.percentile(means, [2.5, 97.5])]


def main():
    jfk = load_jfk()
    ids = track_ids()
    truth, cv = jfk["recent"]["truth"], jfk["recent"]["cv"]
    cv_ade = np.linalg.norm(cv - truth, axis=-1).mean(1)
    numbers = {"jfk": {"n_windows": int(len(truth)), "n_tracks": int(len(np.unique(ids))),
                       "cv_ADE": float(cv_ade.mean()),
                       "cv_FDE": float(np.linalg.norm(cv - truth, axis=-1)[:, -1].mean())}}
    ade = {}
    for p, label in [("recent", "Recent"), ("uniform", "Spaced"), ("event", "Change-selected")]:
        s = jfk[p]["samples"]
        e = np.linalg.norm(s.mean(1) - truth, axis=-1)
        ade[p] = e.mean(1)
        diff = ade[p] - cv_ade
        sq20 = ((s.mean(1) - truth) ** 2).sum(-1)
        sq_inf = sq20 - s.var(1, ddof=1).sum(-1) / s.shape[1]
        numbers["jfk"][p] = dict(
            label=label, ADE=float(e.mean()), FDE=float(e[:, -1].mean()),
            minADE20=float(np.linalg.norm(s - truth[:, None], axis=-1).mean(2).min(1).mean()),
            minus_cv_ADE=float(diff.mean()), minus_cv_CI95_track_bootstrap=cluster_ci(diff, ids),
            windows_better_than_cv=int((diff < 0).sum()),
            post_hoc_RMSE_K20=float(np.sqrt(sq20.mean())), post_hoc_RMSE_Kinf_est=float(np.sqrt(sq_inf.mean())),
            post_hoc_ADE_first10_samples=float(np.linalg.norm(s[:, :10].mean(1) - truth, axis=-1).mean()))
    numbers["jfk"]["post_hoc_RMSE_cv"] = float(np.sqrt(((cv - truth) ** 2).sum(-1).mean()))
    for a, b in [("recent", "uniform"), ("recent", "event"), ("uniform", "event")]:
        d = ade[a] - ade[b]
        numbers["jfk"][f"{a}_minus_{b}"] = dict(mean=float(d.mean()), CI95_track_bootstrap=cluster_ci(d, ids))
    hist = jfk["recent"]["history"]
    numbers["jfk"]["median_last_step_speed_mps"] = float(np.median(np.linalg.norm(hist[:, -1] - hist[:, -2], axis=-1) / 5))

    # ---------- Figure 1: one concrete JFK forecast (recent policy) ----------
    i = EXAMPLE
    h, t_, c_ = hist[i], truth[i], cv[i]
    s = jfk["recent"]["samples"][i]
    m = s.mean(0)
    r = (t_ - c_) / 100
    ex = dict(window=i, track_id=str(ids[i]), last_step_m=(h[-1] - h[-2]).tolist(),
              speed_mps=float(np.linalg.norm(h[-1] - h[-2]) / 5),
              cv_30s=c_[-1].tolist(), truth_30s=t_[-1].tolist(), mean_30s=m[-1].tolist(),
              residual_scaled_30s=r[-1].tolist(),
              ADE_mean=float(np.linalg.norm(m - t_, axis=-1).mean()),
              FDE_mean=float(np.linalg.norm(m - t_, axis=-1)[-1]),
              ADE_cv=float(np.linalg.norm(c_ - t_, axis=-1).mean()),
              FDE_cv=float(np.linalg.norm(c_ - t_, axis=-1)[-1]),
              best_of_20_ADE=float(np.linalg.norm(s - t_, axis=-1).mean(1).min()),
              retained={p: jfk_indices(h, p).tolist() for p in ["recent", "uniform", "event"]})
    numbers["jfk"]["example"] = ex
    fig, ax = plt.subplots(figsize=(8.0, 6.2))
    for k in range(20):
        ax.plot(np.r_[0, s[k, :, 0]], np.r_[0, s[k, :, 1]], color=TEAL, alpha=.22, lw=1.3)
    ax.plot(h[:, 0], h[:, 1], "o", color="#B9C3CB", ms=7, label="Observed, not retained")
    keep = jfk_indices(h, "recent")
    ax.plot(h[keep, 0], h[keep, 1], "o", color=NAVY, ms=8, label="Retained (recent six)")
    ax.plot(np.r_[0, c_[:, 0]], np.r_[0, c_[:, 1]], "--", color=GREY, lw=2.4, marker="s", ms=5, label="Constant velocity")
    ax.plot(np.r_[0, m[:, 0]], np.r_[0, m[:, 1]], color=TEAL, lw=3, marker="o", ms=5, label="Mean of 20 CFM samples")
    ax.plot(np.r_[0, t_[:, 0]], np.r_[0, t_[:, 1]], color=ORANGE, lw=3, marker="o", ms=5, label="True future (scoring only)")
    ax.set_xlabel("x (m, relative to last observed position)")
    ax.set_ylabel("y (m)")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(alpha=.25)
    ax.legend(fontsize=15, frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(OUT / "fig_jfk_example.png", dpi=200)
    plt.close(fig)

    # ---------- Figure 2: retention policies on the same window ----------
    fig, ax = plt.subplots(figsize=(11, 3.0))
    rows = [("Recent", "recent"), ("Spaced", "uniform"), ("Change-selected", "event")]
    times = np.arange(-55, 1, 5)
    for y, (name, p) in enumerate(rows[::-1]):
        keep = set(jfk_indices(h, p).tolist())
        for j, tt in enumerate(times):
            shared = j >= 10
            color = NAVY if shared else (TEAL if j in keep else "white")
            ax.scatter(tt, y, s=330, color=color, edgecolor=NAVY, lw=1.4, zorder=3)
        ax.text(-60.5, y, name, ha="right", va="center", fontsize=15, color=NAVY)
    ax.set_xlim(-80, 3)
    ax.set_ylim(-.7, 2.6)
    ax.set_yticks([])
    ax.set_xticks(times)
    ax.set_xlabel("Observed state time (s, relative to cutoff)")
    ax.spines["left"].set_visible(False)
    ax.scatter([], [], s=150, color=NAVY, label="Shared latest two (used by CV)")
    ax.scatter([], [], s=150, color=TEAL, edgecolor=NAVY, label="Policy-specific four")
    ax.scatter([], [], s=150, color="white", edgecolor=NAVY, label="Dropped")
    ax.legend(ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(.55, 1.22), fontsize=12.5)
    fig.tight_layout()
    fig.savefig(OUT / "fig_policies.png", dpi=200)
    plt.close(fig)

    # ---------- Figure 3: JFK paired difference from CV ----------
    plt.rcParams.update({"font.size": 19})
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    order = [("recent", "Recent"), ("uniform", "Spaced"), ("event", "Change-selected")]
    for y, (p, name) in enumerate(order[::-1]):
        v = numbers["jfk"][p]
        lo, hi = v["minus_cv_CI95_track_bootstrap"]
        ax.plot([lo, hi], [y, y], color=NAVY, lw=3)
        ax.plot(v["minus_cv_ADE"], y, "o", color=ORANGE, ms=12)
        ax.text(hi + .12, y, f"+{v['minus_cv_ADE']:.2f} m  [{lo:.2f}, {hi:.2f}]", va="center", fontsize=16, color=NAVY)
    ax.axvline(0, color=GREY, ls="--")
    ax.text(0.08, 2.45, "positive = CV better", color=GREY, fontsize=15)
    ax.set_yticks(range(3))
    ax.set_yticklabels([n for _, n in order[::-1]])
    ax.set_xlim(-.5, 7.6)
    ax.set_ylim(-.5, 2.7)
    ax.set_xlabel("CFM ADE − CV ADE (m), same 667 windows")
    ax.grid(axis="x", alpha=.25)
    fig.tight_layout()
    fig.savefig(OUT / "fig_jfk_paired.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # ---------- Heathrow numbers ----------
    res = json.loads((HEATHROW / "results.json").read_text())
    numbers["heathrow"] = {a: {k: res["arms"][a]["metrics"][k] for k in ["mean_ADE_px", "mean_FDE_px"]} | {
        "best_step": res["arms"][a]["best_step"], "parameters": res["arms"][a]["parameters"],
        "counts": res["arms"][a]["counts"]} for a in res["arms"]}
    numbers["heathrow"]["cv"] = res["cv"]
    case = {}
    for a in ["track_only", "recent_b4", "feature_change_b4", "spaced_b4"]:
        d = np.load(HEATHROW / f"{a}_predictions.npz")
        k = list(d["case_ids"]).index("heathrow_006")
        e = np.linalg.norm(d["samples"][k].mean(0) - d["truth"][k], axis=-1)
        case[a] = dict(ADE=float(e.mean()), step_errors=e.tolist(),
                       mean_final=d["samples"][k].mean(0)[-1].tolist(),
                       sample_x_std_final=float(d["samples"][k][:, -1, 0].std()))
        case["truth"] = d["truth"][k].tolist()
        case["cv"] = d["cv"][k].tolist()
        case["cv_ADE"] = float(np.linalg.norm(d["cv"][k] - d["truth"][k], axis=-1).mean())
    numbers["heathrow"]["heathrow_006"] = case

    # ---------- Figure 4: heathrow_006, larger-type redraw from saved samples ----------
    plt.rcParams.update({"font.size": 18})
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5.6), gridspec_kw={"width_ratios": [1.45, 1]})
    d = np.load(HEATHROW / "recent_b4_predictions.npz")
    k = list(d["case_ids"]).index("heathrow_006")
    tgt = json.loads([l for l in (ROOT / "outputs/shared_memory_budget/forecast_targets.jsonl").read_text().splitlines()
                      if '"heathrow_006"' in l][0])
    obs = np.array(tgt["observed_positions"]); tru = np.array(tgt["truth"]); cvp = np.array(tgt["cv"])
    a1.plot(obs[:, 0], obs[:, 1], "s", color=NAVY, ms=11, label="Two observed points (all arms)")
    a1.plot(np.r_[obs[-1, 0], tru[:, 0]], np.r_[obs[-1, 1], tru[:, 1]], "-o", color="black", lw=3, label="Reference (scoring only)")
    a1.plot(np.r_[obs[-1, 0], cvp[:, 0]], np.r_[obs[-1, 1], cvp[:, 1]], "--s", color=GREY, lw=2.4, label="Constant velocity")
    styles = [("track_only", TEAL, "Track-only CFM"), ("recent_b4", BLUE, "Recent B4"),
              ("feature_change_b4", ORANGE, "Feature-change B4"), ("spaced_b4", "#8A6BB0", "Spaced B4")]
    for arm, col, lab in styles:
        dd = np.load(HEATHROW / f"{arm}_predictions.npz")
        kk = list(dd["case_ids"]).index("heathrow_006")
        mm = dd["samples"][kk].mean(0)
        a1.plot(np.r_[obs[-1, 0], mm[:, 0]], np.r_[obs[-1, 1], mm[:, 1]], "-o", color=col, lw=2.6, label=lab)
        a2.plot([1, 2, 3], np.linalg.norm(mm - tru, axis=-1), "-o", color=col, lw=2.6, label=lab)
    a2.plot([1, 2, 3], np.linalg.norm(cvp - tru, axis=-1), "--s", color=GREY, lw=2.4, label="Constant velocity")
    a1.invert_yaxis()
    a1.set_xlabel("Image x (px)"); a1.set_ylabel("Image y (px, down)")
    a1.set_title("Mean forecasts, cutoff at 16.016 s", fontsize=18, color=NAVY, loc="left")
    a2.set_xlabel("Seconds after cutoff (approx.)"); a2.set_ylabel("Euclidean error (px)")
    a2.set_xticks([1, 2, 3]); a2.set_title("Error at each future step", fontsize=18, color=NAVY, loc="left")
    for a in (a1, a2):
        a.grid(alpha=.25)
    fig.tight_layout()
    hs, ls = a1.get_legend_handles_labels()
    fig.legend(hs, ls, fontsize=15, frameon=False, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.0))
    fig.savefig(OUT / "fig_heathrow_006.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    (OUT / "deck_numbers.json").write_text(json.dumps(numbers, indent=2) + "\n")
    print(json.dumps(numbers["jfk"]["example"], indent=1))


if __name__ == "__main__":
    main()
