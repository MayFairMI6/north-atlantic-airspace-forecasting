"""Causal frame manifests shared by forecasting and grounded video QA.

Forecast targets and QA review targets are separate from inference manifests.
Current sources are development-only: this module does not certify annotations.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

POLICIES = ("recent", "spaced", "feature_change")
BUDGETS = (0, 2, 4)
CURRENT_FRAMES = 2
HISTORY_SLOTS = 4


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line]


def write_rows(path, rows):
    Path(path).write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def select_history(observed_features, budget, policy):
    """Only the completed observed prefix enters selection; last two are current."""
    f = np.asarray(observed_features)
    count = len(f) - CURRENT_FRAMES
    if f.ndim != 2 or count < 1 or budget not in BUDGETS or budget > count:
        raise ValueError("Invalid observed feature prefix or history budget")
    if policy not in POLICIES:
        raise ValueError("Unknown retention policy")
    if budget == 0:
        return []
    if policy == "recent":
        return list(range(count - budget, count))
    if policy == "spaced":
        return np.linspace(0, count - 1, budget).astype(int).tolist()
    changes = np.r_[0.0, np.linalg.norm(np.diff(f[:count], axis=0), axis=1)]
    return sorted(np.argsort(-changes, kind="stable")[:budget].tolist())


def conditions():
    return [("current_only", 0, "recent")] + [
        (f"{policy}_b{budget}", budget, policy)
        for budget in BUDGETS if budget for policy in POLICIES
    ]


def frame_record(clip, index):
    f = clip["frames"][index]
    return dict(frame_id=f"{clip['source_group']}:{f['source_frame']}",
                index=index, seconds=f["seconds"], file=f["file"], sha256=f["sha256"])


def build_manifest(clips, labels, features):
    inputs, targets, review = [], [], []
    for clip in clips:
        name = clip["name"]
        points = np.asarray(labels[name]["points"], dtype=float)
        f = features[name]
        if len(f) != len(points) or len(points) != len(clip["frames"]):
            raise ValueError("Frame/feature/point length mismatch")
        seconds = np.array([v["seconds"] for v in clip["frames"]])
        if not np.all(np.diff(seconds) > 0):
            raise ValueError("Frame times must increase")
        for start in range(len(points) - 10):
            cutoff = start + 7
            case_id = f"{name}_{start:03d}"
            current = [frame_record(clip, i) for i in [cutoff - 1, cutoff]]
            velocity = (points[cutoff] - points[cutoff - 1]) / (seconds[cutoff] - seconds[cutoff - 1])
            dt = seconds[cutoff + 1:cutoff + 4] - seconds[cutoff]
            cv = points[cutoff] + dt[:, None] * velocity
            targets.append(dict(case_id=case_id, split=clip["split"], clip=name,
                                observed_positions=points[cutoff - 1:cutoff + 1].tolist(),
                                numeric=np.r_[points[cutoff] / [640, 360], velocity / 32].tolist(),
                                truth=points[cutoff + 1:cutoff + 4].tolist(), cv=cv.tolist(),
                                residual=((points[cutoff + 1:cutoff + 4] - cv) / 32).tolist()))
            review.append(dict(case_id=case_id, clip=name, split=clip["split"],
                               query_time=float(seconds[cutoff]), question=None,
                               acceptable_answers=[], evidence_frame_ids=[],
                               event_intervals=[], human_approved=False,
                               needs_history_review=True,
                               status="Event suitability and independent evidence review pending"))
            for arm, budget, policy in conditions():
                ix = select_history(f[start:cutoff + 1], budget, policy)
                history = [frame_record(clip, start + i) for i in ix]
                row = dict(case_id=case_id, arm=arm, budget=budget, policy=policy,
                           clip=name, split=clip["split"], source_group=clip["source_group"],
                           query_time=float(seconds[cutoff]), observed_start=float(seconds[start]),
                           history=history, current=current, dialogue=[],
                           data_status="previously_inspected_development_only")
                validate_input(row)
                inputs.append(row)
    return inputs, targets, review


def validate_input(row):
    allowed = {"case_id", "arm", "budget", "policy", "clip", "split", "source_group",
               "query_time", "observed_start", "history", "current", "dialogue", "data_status"}
    if set(row) - allowed:
        raise ValueError("Unexpected fields in inference manifest")
    old, current = row["history"], row["current"]
    if len(old) != row["budget"] or len(current) != CURRENT_FRAMES:
        raise ValueError("Unmatched memory/current budget")
    frames = old + current
    if len({f["frame_id"] for f in frames}) != len(frames):
        raise ValueError("Duplicate frame IDs")
    if any(f["seconds"] > row["query_time"] for f in frames):
        raise ValueError("Future frame in model input")
    if any(f["seconds"] < row["observed_start"] for f in frames):
        raise ValueError("Frame outside eligible past")
    if old and max(f["seconds"] for f in old) >= min(f["seconds"] for f in current):
        raise ValueError("Historical frames overlap current buffer")
    if row["dialogue"]:
        raise ValueError("Persistent dialogue is disabled in this experiment")


def forecast_features(row, feature_cache, track_only=False):
    """Six slots: four historical slots and two common current slots."""
    validate_input(row)
    f = feature_cache[row["clip"]]
    frames = row["history"] + [None] * (HISTORY_SLOTS - row["budget"]) + row["current"]
    x = np.zeros((6, f.shape[1]), dtype=np.float32)
    times, mask = np.zeros(6, dtype=np.float32), np.zeros(6, dtype=np.float32)
    for i, frame in enumerate(frames):
        if frame is not None and not track_only:
            x[i] = f[frame["index"]]
            times[i] = (frame["seconds"] - row["query_time"]) / 7
            mask[i] = 1
    return x, times, mask


def qa_input(row, annotation):
    """Export prompt fields only. Reference answers never enter generation."""
    validate_input(row)
    if row["case_id"] != annotation["case_id"]:
        raise ValueError("Question/case mismatch")
    if not annotation.get("human_approved") or not annotation.get("question"):
        raise ValueError("Question requires independent review before evaluation")
    return dict(case_id=row["case_id"], arm=row["arm"], budget=row["budget"],
                question=annotation["question"], query_time=row["query_time"],
                frames=[dict(frame, role="historical") for frame in row["history"]] +
                       [dict(frame, role="current") for frame in row["current"]],
                dialogue=[])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--features", type=Path)
    args = parser.parse_args()
    source = args.root / "outputs/visual_forecast_pilot"
    features_path = args.features or source / "run_584634/frozen_features.npz"
    clips = json.loads((source / "sources.json").read_text())
    labels = {x["name"]: x for x in json.loads((source / "labels.json").read_text())}
    for clip in clips:
        for frame in clip["frames"]:
            if digest(args.root / frame["file"]) != frame["sha256"]:
                raise ValueError("Source image checksum mismatch")
    features = dict(np.load(features_path, allow_pickle=False))
    rows, targets, review = build_manifest(clips, labels, features)
    args.out.mkdir(parents=True, exist_ok=True)
    for filename, values in [("inference_manifest.jsonl", rows),
                             ("forecast_targets.jsonl", targets),
                             ("qa_review_queue.jsonl", review)]:
        destination = args.out / filename
        if filename == "qa_review_queue.jsonl" and destination.exists():
            # Preserve annotations on an idempotent rebuild.
            old = {v["case_id"]: v for v in read_rows(destination)}
            values = [old.get(v["case_id"], v) for v in values]
        write_rows(destination, values)
    status = dict(manifest_rows=len(rows), forecast_cases=len(targets),
                  cases_by_split={s: sum(v["split"] == s for v in targets)
                                  for s in ["train", "validation", "test"]},
                  conditions=[x[0] for x in conditions()], budgets=list(BUDGETS),
                  fixed_current_frames=CURRENT_FRAMES, maximum_history_frames=HISTORY_SLOTS,
                  features_sha256=digest(features_path), labels_sha256=digest(source / "labels.json"),
                  manifest_sha256=digest(args.out / "inference_manifest.jsonl"),
                  targets_sha256=digest(args.out / "forecast_targets.jsonl"),
                  qa_status="Pending independently reviewed event questions; no fabricated labels",
                  independent_labels=False, fresh_evaluation=False, paid_calls=0)
    (args.out / "manifest_status.json").write_text(json.dumps(status, indent=2) + "\n")
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
