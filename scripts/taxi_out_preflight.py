"""Prepare matched visual inputs and scalar remaining-taxi-time targets.

The video JSONL has one row per departure with flight_id (canonical movement
ID), clip (NPZ key), source_group (original recording session), split (train,
validation, or test), observed_start_seconds, cutoff_seconds, and frames in
original presentation order (seconds, source_frame, file, sha256). The cutoff
must be chosen from pre-cutoff information and recorded before inspecting OFF.
The alignment object records video_start_utc, max_error_seconds (absolute
clock error bound), tolerance_seconds (predeclared acceptance threshold),
method (utc_capture_clock or independent_landmarks), review_ref, and the
reviewed flags identity_verified, continuous, and reuse_permitted. The method
attests to a checked capture clock or independent landmarks validating a
constant offset. The tool checks these declarations.

The separate timing JSONL has flight_id, airport, out_event (OUT or AOBT),
off_event (OFF or ATOT), out_utc, off_utc, max_error_seconds (absolute endpoint
error bound), source_ref and verified=true. The verification attests to both
operational endpoints, their semantics and a plausible duration. All *_utc
fields use ISO 8601 with an explicit UTC offset. The frozen NPZ contains one
independently encoded feature row per video frame in the same order. Keep source
records and real preflight outputs in private storage as applicable. IDs and
paths are join and loading metadata, not model features.
"""
import argparse
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import tempfile

import numpy as np

from shared_visual_memory import (CURRENT_FRAMES, HISTORY_SLOTS, digest,
                                  frame_record, read_rows, select_history,
                                  validate_input, write_rows)


POLICIES = ("recent", "feature_change")
ARMS = tuple(f"{policy}_b{HISTORY_SLOTS}" for policy in POLICIES)
SPLITS = ("train", "validation", "test")
MIN_OBSERVED_FRAMES = HISTORY_SLOTS + 1 + CURRENT_FRAMES


def required_text(row, field):
    value = row.get(field)
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{field} requires a non-empty, trimmed string")
    return value


def nonnegative_seconds(row, field):
    value = row.get(field)
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{field} requires finite, nonnegative seconds")
    return float(value)


def utc_time(row, field):
    value = required_text(row, field)
    try:
        time = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO 8601 timestamp in {field}") from exc
    if time.utcoffset() != timedelta(0):
        raise ValueError(f"{field} requires an explicit UTC offset")
    return time


def scalar_target(video, timing, cutoff):
    """Validate the declared reviews and compute OFF minus cutoff in seconds."""
    alignment = video["alignment"]
    required_text(alignment, "review_ref")
    if alignment.get("method") not in ("utc_capture_clock", "independent_landmarks"):
        raise ValueError("Video needs a verified UTC capture clock or independent landmarks")
    if any(alignment.get(field) is not True
           for field in ("identity_verified", "continuous", "reuse_permitted")):
        raise ValueError("Video needs a reviewed flight match, continuity and reuse permission")
    required_text(timing, "source_ref")
    if (timing.get("verified") is not True or timing.get("out_event") not in ("OUT", "AOBT")
            or timing.get("off_event") not in ("OFF", "ATOT")):
        raise ValueError("Verified operational OUT/AOBT and OFF/ATOT are required")
    out = utc_time(timing, "out_utc")
    off = utc_time(timing, "off_utc")
    if out >= off:
        raise ValueError("Operational OUT must precede OFF")

    cutoff_utc = utc_time(alignment, "video_start_utc") + timedelta(seconds=cutoff)
    clock_error = nonnegative_seconds(alignment, "max_error_seconds")
    if clock_error > nonnegative_seconds(alignment, "tolerance_seconds"):
        raise ValueError("Video clock error exceeds the predeclared alignment tolerance")
    uncertainty = nonnegative_seconds(timing, "max_error_seconds") + clock_error
    elapsed = (cutoff_utc - out).total_seconds()
    remaining = (off - cutoff_utc).total_seconds()
    if elapsed < uncertainty or remaining <= uncertainty:
        raise ValueError("Cutoff must fall within OUT to OFF after accounting for clock error")
    return dict(case_id=video["flight_id"], flight_id=video["flight_id"],
                airport=required_text(timing, "airport"), split=video["split"],
                source_group=video["source_group"], cutoff_utc=cutoff_utc.isoformat(),
                remaining_seconds=remaining)


def verify_frames(frames, root):
    """Check bytes for the eligible prefix, including unselected candidates."""
    for frame in frames:
        path = root / required_text(frame, "file")
        if digest(path) != required_text(frame, "sha256"):
            raise ValueError(f"Frame checksum mismatch: {frame['file']}")


def paired_inputs(video, features, start, cutoff, frame_root, data_status):
    frames = video["frames"]
    times = [nonnegative_seconds(frame, "seconds") for frame in frames]
    if any(left >= right for left, right in zip(times, times[1:])):
        raise ValueError("Frame times must strictly increase")
    source_frames = [frame.get("source_frame") for frame in frames]
    if (any(type(index) is not int or index < 0 for index in source_frames)
            or any(left >= right for left, right in zip(source_frames, source_frames[1:]))):
        raise ValueError("Source frame numbers must be nonnegative and strictly increase")
    features = np.asarray(features)
    if features.ndim != 2 or features.shape[0] != len(frames) or features.shape[1] == 0:
        raise ValueError("Features require one non-empty vector per frame")
    first = int(np.searchsorted(times, start, side="left"))
    end = int(np.searchsorted(times, cutoff, side="right"))
    if end - first < MIN_OBSERVED_FRAMES:
        raise ValueError("Cutoff requires at least five historical candidates and two current frames")
    verify_frames(frames[first:end], frame_root)
    prefix = features[first:end]
    if prefix.dtype.kind != "f" or not np.isfinite(prefix).all():
        raise ValueError("Observed frame features must be finite floating-point values")

    clip = dict(source_group=video["source_group"], frames=frames)
    current = [frame_record(clip, i) for i in range(end - CURRENT_FRAMES, end)]
    inputs = []
    for policy, arm in zip(POLICIES, ARMS):
        selected = select_history(prefix, HISTORY_SLOTS, policy)
        history = [frame_record(clip, first + i) for i in selected]
        row = dict(case_id=video["flight_id"], arm=arm,
                   budget=HISTORY_SLOTS, policy=policy, clip=video["clip"],
                   split=video["split"], source_group=video["source_group"],
                   query_time=cutoff, observed_start=start, history=history,
                   current=current, dialogue=[], data_status=data_status)
        validate_input(row)
        inputs.append(row)
    return inputs


def build_preflight(videos, timings, features, frame_root, *, synthetic=False):
    """Join each departure once and enforce flight- and session-disjoint splits."""
    by_flight = {}
    for timing in timings:
        flight_id = required_text(timing, "flight_id")
        if flight_id in by_flight:
            raise ValueError(f"Duplicate operational record for {flight_id}")
        by_flight[flight_id] = timing

    if not videos:
        raise ValueError("At least one reviewed departure is required")
    flight_splits, session_splits, clips = {}, {}, set()
    for video in videos:
        flight_id = required_text(video, "flight_id")
        split = required_text(video, "split")
        session = required_text(video, "source_group")
        clip = required_text(video, "clip")
        if split not in SPLITS:
            raise ValueError(f"Unknown split for {flight_id}: {split}")
        if flight_splits.setdefault(flight_id, split) != split:
            raise ValueError(f"Flight occurs in more than one split: {flight_id}")
        if session_splits.setdefault(session, split) != split:
            raise ValueError(f"Source session occurs in more than one split: {session}")
        if clip in clips:
            raise ValueError(f"Duplicate feature clip: {clip}")
        clips.add(clip)
    if len(flight_splits) != len(videos):
        raise ValueError("Use one frozen cutoff per departure")

    inputs, targets = [], []
    data_status = "synthetic_taxi_out_fixture" if synthetic else "taxi_out_preflight"
    for video in videos:
        flight_id = video["flight_id"]
        if flight_id not in by_flight:
            raise ValueError(f"No operational timing record for {flight_id}")
        start = nonnegative_seconds(video, "observed_start_seconds")
        cutoff = nonnegative_seconds(video, "cutoff_seconds")
        if start >= cutoff:
            raise ValueError("Observed start must precede cutoff")
        target = scalar_target(video, by_flight[flight_id], cutoff)
        targets.append(dict(target, synthetic=synthetic))
        inputs.extend(paired_inputs(video, features[video["clip"]], start, cutoff, frame_root,
                                    data_status))
    return inputs, targets


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--videos", type=Path, required=True, help="Reviewed video manifest JSONL")
    parser.add_argument("--timings", type=Path, required=True, help="Operational OUT/OFF JSONL")
    parser.add_argument("--features", type=Path, required=True, help="Frozen frame feature NPZ")
    parser.add_argument("--frame-root", type=Path, required=True, help="Root for frame paths")
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    parser.add_argument("--synthetic", action="store_true", help="Mark fixture-only outputs")
    args = parser.parse_args()
    try:
        with np.load(args.features, allow_pickle=False) as features:
            inputs, targets = build_preflight(read_rows(args.videos), read_rows(args.timings),
                                              features, args.frame_root, synthetic=args.synthetic)
        summary = dict(stage="preflight", synthetic=args.synthetic, departures=len(targets),
                       departures_by_split={split: sum(row["split"] == split for row in targets)
                                            for split in SPLITS},
                       paired_input_rows=len(inputs), history_frames=HISTORY_SLOTS,
                       current_frames=CURRENT_FRAMES, target_unit="seconds")
        if args.out.exists():
            raise ValueError(f"Use a new output directory: {args.out}")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as staging:
            staged = Path(staging)
            write_rows(staged / "inference_manifest.jsonl", inputs)
            write_rows(staged / "taxi_out_targets.jsonl", targets)
            (staged / "preflight_status.json").write_text(json.dumps(summary, indent=2) + "\n")
            staged.rename(args.out)
    except (KeyError, OSError, TypeError, ValueError, OverflowError) as exc:
        parser.exit(2, f"Taxi-out preflight failed: {exc}\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
