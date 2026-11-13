"""PROCEDURAL — Read-only replay of one saved JFK test window from run 584141.
Usage (project root):  .venv/bin/python outputs/nov13/flowatc_deck_v3/replay_jfk_window.py [window] [policy]
Prints the retained indices, the CV path, the mean of the 20 samples, the realized future and the ADE/FDE."""
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
w = int(sys.argv[1]) if len(sys.argv) > 1 else 145
policy = sys.argv[2] if len(sys.argv) > 2 else "recent"   # recent | uniform (spaced) | event (change-selected)
d = np.load(ROOT / f"outputs/forecast_pilot/run_584141/{policy}_predictions.npz")
hist, truth, cv, samples = d["history"][w], d["truth"][w], d["cv"][w], d["samples"][w]
sys.path.insert(0, str(ROOT / "scripts"))
from forecast_flow_pilot import indices                      # scripts/forecast_flow_pilot.py:6, the selector
keep = indices(hist, policy)
mean = samples.mean(0)                                        # point forecast = mean of 20 samples
err = lambda f: np.linalg.norm(f - truth, axis=-1)           # Euclidean error at +5 ... +30 s
print(f"window {w}, policy {policy}: retained observation indices {keep.tolist()} of 0..11")
print("latest two define CV: displacement", (hist[-1] - hist[-2]).round(2).tolist(), "m per 5 s")
print("CV path (m)      :", cv.round(1).tolist())
print("mean of 20 (m)   :", mean.round(1).tolist())
print("realized (m)     :", truth.round(1).tolist())
for name, f in (("CV", cv), ("mean forecast", mean)):
    e = err(f); print(f"{name:14s} errors {e.round(1).tolist()}  ADE {e.mean():.2f} m  FDE {e[-1]:.2f} m")
# This diagnostic uses truth to rank complete sampled paths after forecasting.
best = np.linalg.norm(samples - truth[None], axis=-1).mean(1).min()
print(f"best-of-20 ADE {best:.2f} m (uses the realized future to choose; not a forecast)")
