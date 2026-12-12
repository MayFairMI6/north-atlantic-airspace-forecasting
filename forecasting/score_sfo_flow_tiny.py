"""SUBSTANTIVE. Score independent Flow Tiny with nested draws at native report times."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
from pathlib import Path
import time

import numpy as np
import torch

from benchmark_sfo_flow_tiny import (
    HORIZONTAL_COMPONENTS, HORIZONTAL_VELOCITY_START, HORIZONTAL_VELOCITY_STOP, OUT, REPORTS_PER_BLOCK,
    SOURCE, STATE_COMPONENTS, TOTAL_WINDOW_REPORTS, FlowTiny, state,
)

# The scorer ranks nested prefixes of the same deterministic draw stream.
# Use nested prefixes of one 20-draw ensemble to match the three Table 3 budgets. This keeps
# the first draw identical in all three comparisons.
K_VALUES = (1, 5, 20)
DRAW_COUNT = 20  # Ensemble members per held-out window.
EULER_STEPS = 20  # Updates over unit-interval flow time.
WINDOW_LENGTH = REPORTS_PER_BLOCK
# This smaller panel gave an early check of scoring and throughput. Its rows are reused in the
# full score so they are counted only once.
EARLY_SIZE = 2048  # Maximum windows in the date-stratified early panel.
DRAW_SEED_BYTES = 16  # Take the first 128 bits of the per-window SHA-256 digest.
FLOW_METRIC_COLUMNS = 6  # Two displacement metrics for each of the three prefixes.
DEFAULT_BATCH_WINDOWS = 8
DEFAULT_CHUNK_WINDOWS = 256

# Timing inputs are synthetic. Estimated full runtime uses the archived test count.
TIMING_SEED = 1707
TIMING_REPORT_INTERVAL_S = 3
TIMING_ARCHIVE_TEST_WINDOWS = 56478
DEFAULT_TIMING_BATCHES = [4, 8, 16]
SECONDS_PER_MINUTE = 60
EULER_CHECK_ATOL = 1e-6
PANEL_SALT = "bay-area-flow-tiny-early-v1"
DRAW_SALT = "bay-area-flow-tiny-draws-v1"
METRICS = tuple(key for k in K_VALUES for key in (f"minADE@{k}", f"minFDE@{k}")) + ("CV_ADE", "CV_FDE")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic_json(path, payload):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


@contextmanager
def exclusive_run(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(f"A scorer is already writing to {directory}") from exc
        yield


def stable_digest(salt, key):
    return hashlib.sha256(f"{salt}/{key}".encode("utf-8")).digest()


def early_panel(day, window_ids):
    # Proportional day quotas with deterministic largest-remainder rounding.
    days, counts = np.unique(day, return_counts=True)
    size = min(EARLY_SIZE, len(day))
    quotient, remainder = np.divmod(size * counts, len(day))
    for j in np.argsort(-remainder, kind="stable")[:size - int(quotient.sum())]:
        quotient[j] += 1

    selected = []
    for label, quota in zip(days, quotient, strict=True):
        candidates = np.flatnonzero(day == label)
        ranked = sorted(candidates, key=lambda index: (stable_digest(PANEL_SALT, window_ids[index]), index))
        selected.extend(ranked[:quota])
    return np.sort(np.asarray(selected, dtype=np.int64))


def gaussian_draws(window_ids):
    # Each window owns its random stream, independent of device, panel, chunk or batch order.
    noise = np.empty((len(window_ids), DRAW_COUNT, WINDOW_LENGTH, STATE_COMPONENTS), dtype=np.float32)
    for row, identifier in enumerate(window_ids):
        seed = int.from_bytes(stable_digest(DRAW_SALT, identifier)[:DRAW_SEED_BYTES], "little")
        generator = np.random.default_rng(seed)
        noise[row] = generator.standard_normal(noise[row].shape, dtype=np.float32)
    return noise


@torch.inference_mode()
def rollout(model, observed, elapsed, noise, device):
    # Repeating the conditioning in window-major order makes the twenty noise paths nested draws.
    observed = torch.from_numpy(observed).to(device).repeat_interleave(DRAW_COUNT, dim=0)
    elapsed = torch.from_numpy(elapsed).to(device).repeat_interleave(DRAW_COUNT, dim=0)
    trajectory = torch.from_numpy(noise).flatten(0, 1).to(device)
    for step in range(EULER_STEPS):
        terminal_time = torch.full((len(trajectory),), step / EULER_STEPS, dtype=torch.float32, device=device)
        trajectory = torch.add(trajectory, model(observed, trajectory, elapsed, terminal_time), alpha=1 / EULER_STEPS)
    return trajectory.unflatten(0, (-1, DRAW_COUNT))[..., :HORIZONTAL_COMPONENTS].cpu().numpy()


def displacement_scores(samples_xy, constant_xy, truth_xy):
    modeled = np.linalg.norm(samples_xy.astype(np.float64) - truth_xy[:, None], axis=-1)
    constant = np.linalg.norm(constant_xy.astype(np.float64) - truth_xy, axis=-1)
    ade, fde = modeled.mean(axis=-1), modeled[..., -1]
    values = []
    # Each prefix takes independent argmins for average and final displacement.
    for k in K_VALUES:
        values.extend((ade[:, :k].min(axis=1), fde[:, :k].min(axis=1)))
    values.extend((constant.mean(axis=1), constant[:, -1]))
    return np.column_stack(values)


def load_data(source):
    with np.load(source, allow_pickle=False) as archive:
        rows = np.flatnonzero(archive["split"] == "test")
        if not len(rows):
            raise ValueError("No test windows in supplied archive")
        observed = state(archive, "history")[rows]
        future_time = archive["future_t_s"][rows]
        history_time = archive["history_t_s"][rows]
        elapsed = np.concatenate((history_time, future_time), axis=1) - history_time[:, :1]
        truth = archive["future_xyz_m"][rows, :, :HORIZONTAL_COMPONENTS].astype(np.float64)
        issue_pos = observed[:, -1:, :HORIZONTAL_COMPONENTS].astype(np.float64)
        issue_vel = observed[:, -1:, HORIZONTAL_VELOCITY_START:HORIZONTAL_VELOCITY_STOP].astype(np.float64)
        constant = issue_pos + issue_vel * future_time[:, :, None]
        return {
            "archive_rows": rows,
            "observed": observed,
            "elapsed": elapsed,
            "truth": truth,
            "constant": constant,
            "id": archive["window_id"][rows],
            "day": archive["source_utc_date"][rows],
            "icao": archive["icao24"][rows],
            "flight": archive["flight_id"][rows],
            "native_horizon_s": future_time[:, -1],
        }


def load_model(checkpoint, device, required_step):
    payload = torch.load(checkpoint, map_location="cpu", weights_only=True)
    if int(payload["step"]) != required_step:
        raise ValueError(f"Checkpoint step {payload['step']} differs from requested final step {required_step}")
    model = FlowTiny()
    model.load_state_dict(payload["weights"])
    mean, scale = payload["mean"].numpy(), payload["scale"].numpy()
    if mean.shape != (STATE_COMPONENTS,) or scale.shape != (STATE_COMPONENTS,) or not (np.isfinite(mean).all() and (scale > 0).all()):
        raise ValueError("Invalid checkpoint normalization")
    return model.to(device).eval(), mean, scale


def score_batch(model, data, ids, mean, scale, device):
    normalized = (data["observed"][ids] - mean) / scale
    predicted = rollout(model, normalized, data["elapsed"][ids], gaussian_draws(data["id"][ids]), device)
    xy = predicted * scale[:HORIZONTAL_COMPONENTS] + mean[:HORIZONTAL_COMPONENTS]
    return displacement_scores(xy, data["constant"][ids], data["truth"][ids])


def score_chunk(path, ids, model, data, mean, scale, device, batch):
    if path.exists():
        with np.load(path, allow_pickle=False) as shard:
            values, saved_ids = shard["scores_m"], shard["test_row_ids"]
        if not np.array_equal(ids, saved_ids) or values.shape != (len(ids), len(METRICS)) or not np.isfinite(values).all():
            raise ValueError(f"Existing score chunk failed integrity checks: {path}")
        return values
    values = np.vstack([score_batch(model, data, ids[start:start + batch], mean, scale, device)
                        for start in range(0, len(ids), batch)])
    if not np.isfinite(values).all():
        raise ValueError(f"Nonfinite outputs while scoring: {path}")
    assert np.all(np.diff(values[:, :FLOW_METRIC_COLUMNS:2], axis=1) <= 0)
    assert np.all(np.diff(values[:, 1:FLOW_METRIC_COLUMNS:2], axis=1) <= 0)
    temporary = path.with_suffix(".partial.npz")
    np.savez_compressed(temporary, test_row_ids=ids, scores_m=values)
    temporary.replace(path)
    return values


def metric_table(scores, aircraft):
    n = len(scores)
    average = scores.mean(axis=0)
    ordinary_sem = scores.std(axis=0, ddof=1) / math.sqrt(n)
    groups, group_index = np.unique(aircraft, return_inverse=True)
    deviations = np.zeros((len(groups), scores.shape[1]))
    np.add.at(deviations, group_index, scores - average)
    # Sum centered window contributions by aircraft so repeated aircraft windows stay dependent.
    clustered_sem = np.sqrt((deviations**2).sum(axis=0) * len(groups) / (len(groups) - 1)) / n
    return {
        name: {"mean_m": float(mean), "window_sem_m": float(sem), "aircraft_cluster_sem_m": float(cluster_sem)}
        for name, mean, sem, cluster_sem in zip(METRICS, average, ordinary_sem, clustered_sem, strict=True)
    }


def report(data, ids, scores, complete_test):
    day = data["day"][ids]
    return {
        "scope": "all held-out windows" if complete_test else "prespecified date-stratified early panel",
        "windows": len(ids),
        "full_test_windows": len(data["day"]),
        "aircraft": len(set(data["icao"][ids])),
        "observed_flight_fragments": len(set(data["flight"][ids])),
        "native_final_horizon_median_s": float(np.median(data["native_horizon_s"][ids])),
        "horizontal_metrics": metric_table(scores, data["icao"][ids]),
        "by_utc_date": {
            label: {
                "windows": int((day == label).sum()),
                "horizontal_metrics": metric_table(scores[day == label], data["icao"][ids][day == label]),
            } for label in sorted(set(day))
        },
    }


def scoring_manifest(args, data, panel):
    return {
        "input_dataset": str(args.source.resolve()),
        "input_sha256": digest(args.source),
        "checkpoint": str(args.checkpoint.resolve()),
        "checkpoint_sha256": digest(args.checkpoint),
        "checkpoint_step": args.checkpoint_step,
        "scorer_sha256": digest(Path(__file__)),
        "model_implementation_sha256": digest(Path(__file__).with_name("benchmark_sfo_flow_tiny.py")),
        "device": args.device, "precision": "float32", "torch_version": torch.__version__,
        "numpy_version": np.__version__,
        "windows_per_batch": args.batch, "windows_per_chunk": args.chunk,
        "draws": DRAW_COUNT, "euler_steps": EULER_STEPS, "draw_salt": DRAW_SALT,
        "compared_nested_prefixes": K_VALUES,
        "metric_column_order": METRICS,
        "test_windows": len(data["day"]),
        "early_panels": {"size": len(panel), "selection_salt": PANEL_SALT,
                         "window_ids": data["id"][panel].tolist()},
        "time_conditioning": "forecast query times set to realized native archive report times",
    }


def score(args):
    with exclusive_run(args.output):
        data = load_data(args.source)
        panel = early_panel(data["day"], data["id"])
        manifest_path = args.output / "scoring_manifest.json"
        manifest = scoring_manifest(args, data, panel)
        if manifest_path.exists():
            if json.loads(manifest_path.read_text()) != json.loads(json.dumps(manifest)):
                raise ValueError("Existing score directory is bound to a different input, model or scoring configuration")
        else:
            atomic_json(manifest_path, manifest)
        model, mean, scale = load_model(args.checkpoint, args.device, args.checkpoint_step)
        if digest(args.checkpoint) != manifest["checkpoint_sha256"]:
            raise ValueError("Checkpoint changed during load")
        remainder = np.setdiff1d(np.arange(len(data["day"])), panel, assume_unique=True)
        scores = []
        indices = []
        completed = 0
        phases = [("early", panel)] if args.panel == "early" else [("early", panel), ("remaining", remainder)]
        for name, ids in phases:
            chunks_path = args.output / f"{name}_chunks"
            chunks_path.mkdir(exist_ok=True)
            for offset in range(0, len(ids), args.chunk):
                selection = ids[offset:offset + args.chunk]
                chunk = chunks_path / f"chunk_{offset // args.chunk:05d}.npz"
                start = time.perf_counter()
                values = score_chunk(chunk, selection, model, data, mean, scale, args.device, args.batch)
                scores.append(values)
                indices.append(selection)
                completed += len(selection)
                atomic_json(args.output / "scoring_progress.json", {
                    "windows_completed": completed, "test_windows": len(data["day"]),
                    "current_phase": name, "latest_chunk_seconds": time.perf_counter() - start,
                })
                print(f"{name} {completed}/{len(data['day'])} windows, chunk {time.perf_counter()-start:.2f}s", flush=True)
            if name == "early":
                atomic_json(args.output / "early_panel_results.json", report(data, panel, np.vstack(scores), False))
                print("Early panel complete", flush=True)
        if args.panel == "all":
            all_ids = np.concatenate(indices)
            if len(all_ids) != len(data["day"]) or len(np.unique(all_ids)) != len(all_ids):
                raise ValueError("Missing or repeated held-out windows")
            atomic_json(args.output / "all_heldout_results.json", report(data, all_ids, np.vstack(scores), True))


def synchronize(device):
    if device == "mps":
        torch.mps.synchronize()


def time_dummy(device, batches):
    torch.manual_seed(TIMING_SEED)
    model = FlowTiny().to(device).eval()
    timing = []
    for batch in batches:
        observed = np.zeros((batch, WINDOW_LENGTH, STATE_COMPONENTS), dtype=np.float32)
        elapsed = np.tile(np.arange(2 * WINDOW_LENGTH, dtype=np.float32) * TIMING_REPORT_INTERVAL_S, (batch, 1))
        ids = [f"timing/{j}" for j in range(batch)]
        rollout(model, observed, elapsed, gaussian_draws(ids), device)  # Warm each shape.
        synchronize(device)
        start = time.perf_counter()
        rollout(model, observed, elapsed, gaussian_draws(ids), device)
        synchronize(device)
        seconds = time.perf_counter() - start
        row = {
            "batch_windows": batch, "seconds": seconds, "seconds_per_window": seconds / batch,
            "estimated_early_minutes": EARLY_SIZE * seconds / batch / SECONDS_PER_MINUTE,
            "estimated_all_test_minutes_for_56478_windows": TIMING_ARCHIVE_TEST_WINDOWS * seconds / batch / SECONDS_PER_MINUTE,
        }
        timing.append(row)
        print(json.dumps(row), flush=True)
    return timing


def controlled_checks():
    class ConstantVelocityField:
        def __call__(self, history, current, elapsed, t):
            # Square integration time: Euler left sum of 0, 1/20, ..., 19/20 is 19/40.
            return torch.ones_like(current) * t[:, None, None]

    noise = gaussian_draws(["a", "b"])
    np.testing.assert_array_equal(noise[0], gaussian_draws(["b", "a"])[1])
    result = rollout(ConstantVelocityField(), np.zeros((2, WINDOW_LENGTH, STATE_COMPONENTS), dtype="f"),
                     np.zeros((2, TOTAL_WINDOW_REPORTS), dtype="f"), noise, "cpu")
    np.testing.assert_allclose(result, noise[..., :HORIZONTAL_COMPONENTS] + 19 / 40, atol=EULER_CHECK_ATOL)

    target = np.zeros((1, WINDOW_LENGTH, HORIZONTAL_COMPONENTS))
    constant = np.full((1, WINDOW_LENGTH, HORIZONTAL_COMPONENTS), [3., 4.])
    draws = np.full((1, DRAW_COUNT, WINDOW_LENGTH, HORIZONTAL_COMPONENTS), [8., 6.])
    draws[0, 3, :-1] = [0, 0]
    draws[0, 3, -1] = [3, 4]
    draws[0, 4, -1] = [0, 2]
    draws[0, 19, -1] = [0, 0]
    np.testing.assert_allclose(displacement_scores(draws, constant, target),
                               [[10, 10, 5/WINDOW_LENGTH, 2, 5/WINDOW_LENGTH, 0, 5, 5]])
    sample_dates = np.repeat(["2026-05-12", "2026-05-13"], [2000, 1200])
    sample_ids = [f"window/{i}" for i in range(len(sample_dates))]
    x = early_panel(sample_dates, sample_ids)
    assert len(set(x)) == EARLY_SIZE
    np.testing.assert_array_equal(np.unique(sample_dates[x], return_counts=True)[1], [1280, 768])
    print("Controlled nested-minimum, noise, Euler integration and panel checks passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("score", "timing", "self-check"), required=True)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--checkpoint", type=Path, default=OUT / "independent.pt")
    parser.add_argument("--checkpoint-step", type=int, help="Required completed training step for scoring.")
    parser.add_argument("--output", type=Path, default=OUT / "native_time_scoring")
    parser.add_argument("--device", choices=("cpu", "mps", "cuda"), default="mps")
    parser.add_argument("--batch", type=int, default=DEFAULT_BATCH_WINDOWS)
    parser.add_argument("--chunk", type=int, default=DEFAULT_CHUNK_WINDOWS)
    parser.add_argument("--panel", choices=("early", "all"), default="all")
    parser.add_argument("--timing-batches", type=int, nargs="+", default=DEFAULT_TIMING_BATCHES)
    args = parser.parse_args()
    if args.mode == "self-check":
        controlled_checks()
    elif args.mode == "timing":
        time_dummy(args.device, args.timing_batches)
    else:
        if args.checkpoint_step is None or args.batch < 1 or args.chunk < 1:
            parser.error("Scoring needs --checkpoint-step and positive batch and chunk sizes")
        score(args)


if __name__ == "__main__":
    main()
