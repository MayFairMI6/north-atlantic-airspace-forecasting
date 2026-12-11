"""Build Amelia forecast windows with eligibility determined at the observation cutoff."""

import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import NamedTuple

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SPLITS = ("train", "validation", "test")
HISTORY_SECONDS = 60
STRIDE_SECONDS = 90
HISTORY_OFFSETS = tuple(range(4, HISTORY_SECONDS, 5))
TARGET_OFFSETS = tuple(range(5, 31, 5))
COUNTS = (
    "raw_rows", "tracks", "aircraft_tracks", "candidates", "eligible", "scoreable",
    "missing_truth", "missing_or_duplicate_history", "non_aircraft_history",
    "nonfinite_history", "not_low_altitude_low_speed", "interpolated", "position_jump",
)


class Observation(NamedTuple):
    x_m: float
    y_m: float
    altitude_ft: float
    speed_kt: float
    aircraft: bool
    original: bool


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def load_sources(manifest_path, root):
    manifest = json.loads(manifest_path.read_text())
    airport_elevation = manifest.get("airport_elevation_ft_msl", 0)
    if type(airport_elevation) not in (int, float) or not math.isfinite(airport_elevation):
        raise ValueError("airport_elevation_ft_msl must be a finite number")
    entries = manifest["files"]
    if not entries:
        raise ValueError("Expected at least one file in the source manifest")

    days = {}
    paths = set()
    hashes = set()
    sources = []
    for entry in entries:
        split = entry["split"]
        if split not in SPLITS:
            raise ValueError(f"Unknown split {split!r}")
        day = date.fromisoformat(entry["date"]).isoformat()
        if day != entry["date"] or days.setdefault(day, split) != split:
            raise ValueError(f"Noncanonical date or date assigned across splits: {entry['date']}")

        path = (root / entry["file"]).resolve(strict=True)
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {entry['file']}")
        if path in paths or digest in hashes:
            raise ValueError(f"Duplicate source file or file contents: {entry['file']}")
        paths.add(path)
        hashes.add(digest)
        sources.append((entry, path))
    return sources, airport_elevation


def read_tracks(path, counts):
    tracks = defaultdict(lambda: defaultdict(list))
    with path.open(newline="") as source:
        reader = csv.DictReader(source)
        required = {"ID", "Frame", "Type", "Interp", "x", "y", "Altitude", "Speed"}
        missing = required.difference(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Missing columns in {path.name}: {', '.join(sorted(missing))}")
        for row in reader:
            counts["raw_rows"] += 1
            if not row["ID"]:
                raise ValueError(f"Missing ID in {path.name} on line {reader.line_num}")
            try:
                frame = int(row["Frame"])
            except (TypeError, ValueError) as error:
                raise ValueError(f"Invalid frame in {path.name} on line {reader.line_num}") from error
            tracks[row["ID"]][frame].append(Observation(
                number(row["x"]) * 1000, number(row["y"]) * 1000,
                number(row["Altitude"]), number(row["Speed"]),
                number(row["Type"]) == 0, row["Interp"] == "[ORG]",
            ))
    counts["tracks"] = len(tracks)
    return tracks


def check_prefix(rows_by_frame, start, airport_elevation=0):
    rows = [rows_by_frame.get(frame, ()) for frame in range(start, start + HISTORY_SECONDS)]
    if any(len(observations) != 1 for observations in rows):
        return "missing_or_duplicate_history", None, None
    prefix = [observations[0] for observations in rows]
    if not all(observation.aircraft for observation in prefix):
        return "non_aircraft_history", None, None

    values = np.array([observation[:4] for observation in prefix])
    if (not np.isfinite(values[:, [0, 1, 3]]).all()
            or (airport_elevation is not None and not np.isfinite(values[:, 2]).all())):
        return "nonfinite_history", None, None
    altitude = values[:, 2]
    if (np.any(values[:, 3] > 40)
            or (airport_elevation is not None and (
                np.any(altitude < airport_elevation - 50)
                or np.any(altitude > airport_elevation + 50)))):
        return "not_low_altitude_low_speed", None, None

    original_fraction = sum(observation.original for observation in prefix) / HISTORY_SECONDS
    if original_fraction < 0.9:
        return "interpolated", None, None

    xy = values[:, :2]
    if np.any(np.linalg.norm(np.diff(xy, axis=0), axis=1) > 30):
        return "position_jump", None, None
    return None, xy[list(HISTORY_OFFSETS)], original_fraction


def target_positions(rows_by_frame, cutoff, *, original_only=False):
    xy = []
    unavailable = {}
    for offset in TARGET_OFFSETS:
        frame = cutoff + offset
        positions = {
            (row.x_m, row.y_m) for row in rows_by_frame.get(frame, ())
            if (not original_only or row.original) and math.isfinite(row.x_m) and math.isfinite(row.y_m)
        }
        if len(positions) == 1:
            xy.append(positions.pop())
        else:
            unavailable[frame] = "ambiguous_position" if positions else "no_finite_position"
    return xy, unavailable


def build_file(entry, path, arrays, records, airport_elevation):
    counts = Counter()
    tracks = read_tracks(path, counts)
    return collect_windows(entry, tracks, counts, arrays, records, airport_elevation)


def collect_windows(entry, tracks, counts, arrays, records, airport_elevation, *, measured_endpoints=False):
    split = entry["split"]
    for ident, rows_by_frame in sorted(tracks.items()):
        frames = sorted(rows_by_frame)
        first_aircraft_frame = next(
            (frame for frame in frames if any(row.aircraft for row in rows_by_frame[frame])), None,
        )
        if first_aircraft_frame is None:
            continue
        counts["aircraft_tracks"] += 1
        last_start = frames[-1] - HISTORY_SECONDS + 1
        for start in range(first_aircraft_frame, last_start + 1, STRIDE_SECONDS):
            counts["candidates"] += 1
            rejection, observed, original_fraction = check_prefix(rows_by_frame, start, airport_elevation)
            if rejection:
                counts[rejection] += 1
                continue

            cutoff = start + HISTORY_SECONDS - 1
            if measured_endpoints and not (rows_by_frame[start][0].original
                                           and rows_by_frame[cutoff][0].original):
                counts["interpolated_history_endpoint"] += 1
                continue
            counts["eligible"] += 1
            truth, unavailable = target_positions(rows_by_frame, cutoff, original_only=measured_endpoints)
            array_index = None
            if unavailable:
                counts["missing_truth"] += 1
            else:
                counts["scoreable"] += 1
                array_index = len(arrays[split])
                arrays[split].append(np.concatenate((observed, truth)) - observed[-1])
            observed_change = np.linalg.norm(np.diff(observed[-6:], n=2, axis=0), axis=1).max() / 25
            records.append(dict(
                split=split, file=entry["file"], date=entry["date"], id=ident,
                start_frame=start, cutoff_frame=cutoff, end_frame=cutoff + TARGET_OFFSETS[-1],
                original_fraction=original_fraction, observed_change_m_per_s2=float(observed_change),
                scoreable=array_index is not None,
                array_index=array_index, missing_target_frames=list(unavailable),
                unavailable_targets=unavailable,
            ))
    return counts


def build_windows(manifest_path, out, root=ROOT):
    if out.exists():
        raise FileExistsError(out)
    sources, airport_elevation = load_sources(manifest_path, root)
    arrays = {split: [] for split in SPLITS}
    split_counts = {split: Counter() for split in SPLITS}
    file_counts = []
    records = []
    for entry, path in sources:
        counts = build_file(entry, path, arrays, records, airport_elevation)
        split_counts[entry["split"]].update(counts)
        file_counts.append(dict(
            file=entry["file"], date=entry["date"], split=entry["split"], sha256=entry["sha256"],
            **{name: counts[name] for name in COUNTS},
        ))

    altitude_rule = (f"altitude within 50 ft of {airport_elevation:g} ft MSL"
                     if airport_elevation else "absolute altitude <=50 ft")
    audit = dict(
        source_manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        history_seconds=HISTORY_SECONDS, stride_seconds=STRIDE_SECONDS,
        observed_seconds=[offset - HISTORY_SECONDS + 1 for offset in HISTORY_OFFSETS],
        target_seconds=TARGET_OFFSETS, position_units="metres relative to the cutoff position",
        candidate_schedule=(
            "Each file-scoped ID starts its fixed 90-second grid at its first Type=0 row. "
            "A grid point becomes a candidate when its cutoff is within the recorded track span. "
            "The grid does not restart after gaps."
        ),
        eligibility=(
            "Exactly one Type=0 observation at every second of the 60-second prefix, "
            f"finite x/y/altitude/speed, {altitude_rule} and speed <=40 kt at every row, "
            "at least 90% original rows, and successive position jumps <=30 m."
        ),
        truth_availability=(
            "A unique finite position exists at each of six target timestamps. "
            "Eligibility and future positions require no intermediate future records."
        ),
        observed_change=(
            "Maximum Euclidean second difference of the final six sampled prefix positions "
            "divided by 25 s^2."
        ),
        counts={split: len(arrays[split]) for split in SPLITS},
        by_split={split: {name: split_counts[split][name] for name in COUNTS} for split in SPLITS},
        by_file=file_counts,
    )
    if airport_elevation:
        audit["airport_elevation_ft_msl"] = airport_elevation
    out.mkdir(parents=True, exist_ok=False)
    np.savez(out / "windows.npz", **{
        split: np.asarray(windows, dtype=np.float32).reshape(-1, 18, 2)
        for split, windows in arrays.items()
    })
    (out / "windows_manifest.json").write_text(json.dumps(records, indent=2) + "\n")
    (out / "data_audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    audit = build_windows(args.manifest, args.out, args.root)
    print(json.dumps(audit["by_split"], indent=2))


if __name__ == "__main__":
    main()
