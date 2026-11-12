"""Past-only deterministic acceleration baselines on the frozen numeric pilot.

The old test has been inspected. New results are developmental diagnostics, not a
fresh confirmatory evaluation. Ridge strength is chosen using validation only.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from forecast_flow_pilot import indices

OBSERVED_TIMES = np.arange(-55, 1, 5, dtype=float)
FUTURE_TIMES = np.arange(5, 31, 5, dtype=float)
RIDGE = [0., .01, .1, 1., 10., 100., 1000.]


def predict(observed, times, future_times, ridge=None, *, time_scale=30):
    """Fit x(t)=x(0)+v*t+.5*a*t^2 using only selected observations."""
    observed = np.asarray(observed, dtype=float)
    times = np.asarray(times, dtype=float)
    future_times = np.asarray(future_times, dtype=float)
    if len(observed) != len(times) or len(observed) < 3 or np.any(times > 0):
        raise ValueError("Need at least three past observations")
    if times[-1] != 0 or not np.all(np.diff(times) > 0):
        raise ValueError("Latest time must be zero and times must increase")
    relative = observed - observed[-1]
    u, q = times / time_scale, future_times / time_scale
    if ridge is None:
        velocity = np.linalg.lstsq(u[:, None], relative, rcond=None)[0]
        return observed[-1] + q[:, None] * velocity[0]
    design = np.column_stack((u, .5 * u * u))
    beta = np.linalg.solve(design.T @ design + np.diag([0., ridge]), design.T @ relative)
    return observed[-1] + np.column_stack((q, .5 * q * q)) @ beta


def predictions(windows, policy, ridge):
    return np.stack([predict(row[ix := indices(row[:12], policy)], OBSERVED_TIMES[ix], FUTURE_TIMES, ridge)
                     for row in windows])


def metrics(predicted, truth):
    error = np.linalg.norm(predicted - truth, axis=-1)
    return dict(ADE_m=float(error.mean()), FDE_m=float(error[:, -1].mean()), n=len(truth))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("Use a new output directory")
    args.out.mkdir(parents=True, exist_ok=True)
    # Freeze choices before calculating any new outcome.
    protocol = dict(status="Developmental extension on already inspected frozen pilot",
                    data_sha256=hashlib.sha256(args.data.read_bytes()).hexdigest(),
                    policies=["uniform", "recent", "event"], observed_seconds=OBSERVED_TIMES.tolist(),
                    future_seconds=FUTURE_TIMES.tolist(), retained_states=6,
                    models=["smoothed_linear", "regularized_constant_acceleration"],
                    ridge_grid=RIDGE, choice="Minimum validation ADE per policy; never test selection",
                    source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    note="Original CFM predicts variable velocities already; CV is a reference baseline only")
    (args.out / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n")
    data = np.load(args.data, allow_pickle=False)
    result = dict(status=protocol["status"], policies={}, new_paid_calls=0, gpu_needed=False)
    for policy in protocol["policies"]:
        losses = [metrics(predictions(data["validation"], policy, ridge), data["validation"][:, 12:])["ADE_m"]
                  for ridge in RIDGE]
        chosen = RIDGE[int(np.argmin(losses))]
        linear = predictions(data["test"], policy, None)
        quadratic = predictions(data["test"], policy, chosen)
        truth = data["test"][:, 12:]
        result["policies"][policy] = dict(selected_ridge=chosen,
                                         validation_ADE_m=dict(zip(map(str, RIDGE), losses)),
                                         smoothed_linear=metrics(linear, truth),
                                         regularized_acceleration=metrics(quadratic, truth))
        np.savez(args.out / (policy + "_predictions.npz"), linear=linear, acceleration=quadratic, truth=truth)
    observed = data["test"][:, :12]
    cv = observed[:, -1, None] + (observed[:, -1] - observed[:, -2])[:, None] * np.arange(1, 7)[None, :, None]
    result["cv"] = metrics(cv, data["test"][:, 12:])
    (args.out / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
