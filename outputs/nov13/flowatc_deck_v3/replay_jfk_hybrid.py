"""Read-only replay of the JFK terminal 3D headline scores from the saved prediction arrays (no training, no raw data).
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/replay_jfk_hybrid.py
Prints, for each cohort and phase, vertical and 3D ADE (mean over +5 ... +30 s) and the +30 s endpoint 3D error for
full flow and the fixed hybrid (same east-north forecast, altitude from the six-observation constant-rate fit)."""
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
DIR = ROOT / "outputs/forecast_pilot/jfk_hybrid_v1"
for cohort in ("original", "fresh"):
    with np.load(DIR / f"{cohort}_predictions.npz", allow_pickle=True) as d:
        truth, phase = d["truth"], d["phase"].astype(str)
        full, hybrid = d["full_flow"], d["hybrid"]            # [flight, horizon, east/north/altitude] point forecasts
        assert np.array_equal(full[..., :2], hybrid[..., :2])   # horizontal forecasts are identical by construction
        for ph in sorted(set(phase)):
            m = phase == ph
            row = []
            for name, f in (("full flow", full), ("hybrid", hybrid)):
                err3 = np.linalg.norm(f[m] - truth[m], axis=-1)       # 3D error per horizon
                errz = np.abs(f[m][..., 2] - truth[m][..., 2])         # vertical error per horizon
                row.append(f"{name}: vertical ADE {errz.mean():.2f}, 3D ADE {err3.mean():.2f}, 3D error at +30 s {err3[:, -1].mean():.2f}")
            print(f"{cohort:8s} {ph:15s} n={m.sum():3d} | " + " | ".join(row))
