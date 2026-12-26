"""SUBSTANTIVE: flow-matching forecast draws for the sparse and extra states.

Both states reuse the repository's compact flow recipe
(``forecasting/run_oceanic_report_forecasts.py``: same network, optimizer,
steps, seeds and sampler), fitted on the Gander-Shanwick development windows.
Only the inputs differ, and only by what the controller holds:

* extra: three reports, correction around the three-report velocity fit;
* sparse: the two older reports, correction around their constant velocity,
  forecasting from the middle report over the correspondingly longer lead.

No window is dropped and no report is interpolated.  Labels (the next
recorded report) are read for development fitting and for the printed
diagnostics only; held-out labels never enter a fit.

This module needs torch and is run once.  It writes endpoint draws to disk so
that baselines and agent runs need NumPy only:

    python -m report_allocation.flow --study STUDY \
        --out report_allocation/results/flow_draws

Saved per site: ``sparse`` and ``extra`` (n, S, 2), S = seeds x draws per
seed, east/north metres about each window's cutoff report, at the window's
next recorded report time.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from .windows import CALIBRATION, SITES

DEVELOPMENT = "outputs/forecast_pilot/nat_boundaries_v1/development_positions.npz"


def prepare(data, state, recipe):
    """Model inputs for one state.

    Returns ``x`` (n, f) features, ``center`` (n, 2) velocity forecast and
    ``truth`` (n, 2) displacement, both metres from the state's latest report,
    plus ``origin`` (n, 2), that report's metres from the cutoff report.
    """
    t = data["history_time_s"]                    # (n, 3) seconds, cutoff at 0
    p = data["positions_m"][:, :, :2]             # (n, 3, 2) metres about cutoff
    horizon = data["horizon_s"]                   # (n,) seconds after cutoff
    if state == "extra":
        origin = p[:, 2]
        lead = horizon
        centered = t - t.mean(axis=1, keepdims=True)
        velocity = np.einsum("nt,ntd->nd", centered, p) / np.sum(centered ** 2, axis=1, keepdims=True)
        history_t, history_p = t[:, :2], p[:, :2]
    else:
        origin = p[:, 1]                          # newest report withheld
        lead = horizon - t[:, 1]
        history_t = (t[:, 0] - t[:, 1])[:, None]  # (n, 1), negative
        history_p = (p[:, 0] - origin)[:, None, :]
        velocity = history_p[:, 0] / history_t
    x = np.column_stack((history_t / recipe.TIME_FEATURE_SCALE_S,
                         history_p.reshape(len(t), -1) / recipe.POSITION_FEATURE_SCALE_M,
                         lead / recipe.TIME_FEATURE_SCALE_S, data["side"]))
    return {"x": x, "three": velocity * lead[:, None],  # "three" is the sampler's name for the center
            "truth": data["target_m"][:, :2] - origin, "origin": origin}


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--simulated", type=Path, help="directory of Bluebird cohorts to forecast instead of the sites")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "forecasting"), str(args.study / "scripts")]
    import torch
    import run_oceanic_report_forecasts as recipe

    torch.set_num_threads(recipe.TORCH_THREADS)
    torch.use_deterministic_algorithms(True)
    # Simulated cohorts are forecast by the same fits; they never enter one.
    sites = SITES if args.simulated is None else {
        site: (args.simulated / f"{site}_positions.npz").resolve() for site in SITES}
    paths = {"development": DEVELOPMENT, "calibration": CALIBRATION, **sites}
    cohorts = {name: dict(np.load(args.study / path)) for name, path in paths.items()}
    draws = {site: {} for site in ["calibration", *SITES]}
    diagnostics = {}
    for state in ("sparse", "extra"):
        train = prepare(cohorts["development"], state, recipe)
        target = train["truth"] - train["three"]
        scale = max(recipe.RESIDUAL_SCALE_FLOOR_M,
                    float(np.quantile(np.linalg.norm(target, axis=-1), recipe.RESIDUAL_SCALE_QUANTILE)))
        models = [recipe.flow_model(train["x"], target / scale, seed) for seed in recipe.SEEDS]
        radius = None
        for site in draws:  # calibration first: it sets the 80% disk radius
            data = prepare(cohorts[site], state, recipe)
            sample = np.concatenate([recipe.sample(m, data, scale) for m in models], axis=1)
            draws[site][state] = (sample + data["origin"][:, None, :]).astype(np.float32)
            mean_error = np.linalg.norm(sample.mean(axis=1) - data["truth"], axis=-1)
            velocity_error = np.linalg.norm(data["three"] - data["truth"], axis=-1)
            if radius is None:
                radius = float(np.quantile(mean_error, recipe.NOMINAL_DISK_COVERAGE))
            diagnostics.setdefault(site, {})[state] = {
                "windows": len(mean_error),
                "flow_mean_error_km": float(mean_error.mean() / 1000),
                "flow_median_error_km": float(np.median(mean_error) / 1000),
                "velocity_mean_error_km": float(velocity_error.mean() / 1000),
                "velocity_median_error_km": float(np.median(velocity_error) / 1000),
                "draw_spread_median_km": float(np.median(np.linalg.norm(
                    sample - sample.mean(axis=1, keepdims=True), axis=-1)) / 1000),
                "coverage_of_calibration_80pct_disk": float(np.mean(mean_error <= radius))}
    args.out.mkdir(parents=True, exist_ok=True)
    for site, states in draws.items():
        np.savez_compressed(args.out / f"{site}.npz", **states)
    (args.out / "manifest.json").write_text(json.dumps({
        "recipe": "forecasting/run_oceanic_report_forecasts.py",
        "seeds": list(recipe.SEEDS), "draws_per_seed": recipe.SAMPLES, "torch": torch.__version__,
        "input_sha256": {name: digest(args.study / path) for name, path in paths.items()},
        "diagnostics": diagnostics}, indent=1) + "\n")
    print(json.dumps(diagnostics, indent=1))


if __name__ == "__main__":
    main()
