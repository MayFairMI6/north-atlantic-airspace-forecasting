"""SUBSTANTIVE. Build recorded 43+43 Bay Area windows and verify partition integrity."""

from collections import Counter, defaultdict
from datetime import date
import argparse
import gzip
from itertools import groupby
import json
from pathlib import Path
import re

import numpy as np

from acquire_sfo_independent_adsb import OUTPUT, SPLITS, sha256_file, write_json

EARTH_RADIUS_M = 6_371_000
SFO = (37.6213, -122.3790)
FT_TO_M = 0.3048
KT_TO_M_PER_S = 1852 / 3600
HALF = 43
STRIDE = 10
MAX_GAP_MS = 120_000
ICAO24 = re.compile(r"[0-9a-f]{6}\Z")


def local_position(lat_deg, lon_deg, altitude_ft):
    # Follow the paper's Eq. 13, including altitude in the east scale and latitude at the report.
    phi, lam = np.deg2rad([lat_deg, lon_deg])
    phi0, lam0 = np.deg2rad(SFO)
    z = altitude_ft * FT_TO_M
    return np.array([(EARTH_RADIUS_M + z) * np.cos(phi) * (lam - lam0), EARTH_RADIUS_M * (phi - phi0), z])


def positions(rows):
    latitude = np.deg2rad(np.asarray([row[2] for row in rows]))
    longitude = np.deg2rad(np.asarray([row[3] for row in rows]))
    altitude = np.asarray([row[4] for row in rows]) * FT_TO_M
    phi0, lam0 = np.deg2rad(SFO)
    east = (EARTH_RADIUS_M + altitude) * np.cos(latitude) * (longitude - lam0)
    north = EARTH_RADIUS_M * (latitude - phi0)
    return np.column_stack((east, north, altitude))


def select_candidate(records, counters):
    # The table converts ground and absent altitude to 0. An airborne-only numeric filter
    # rejects those ambiguous fixes before any target window is formed.
    eligible = []
    ground_or_invalid = False
    for row in records:
        altitude, speed, track, flags = row[4], row[5], row[6], row[8]
        if flags & 9:
            counters["stale_or_geometric_altitude_reports"] += 1
        elif speed is None or track is None or not (0 < altitude <= 60_000 and 25 <= speed <= 700 and 0 <= track <= 360):
            ground_or_invalid = True
            counters["ground_or_out_of_range_reports"] += 1
        else:
            eligible.append(row)
    if len(eligible) > 1:
        counters["duplicate_timestamp_extra_eligible_reports"] += len(eligible) - 1
        if len({tuple(row[2:8]) for row in eligible}) > 1:
            counters["conflicting_timestamps"] += 1
            return None, True
        # Prefer a barometric rate and retain any explicit known callsign or new-leg marker.
        row = min(eligible, key=lambda row: (bool(row[8] & 4), not bool(row[9]))).copy()
        row[9] = next((fix[9] for fix in eligible if fix[9]), "")
        row[8] |= int(any(fix[8] & 2 for fix in eligible)) * 2
        return row, False
    return (eligible[0], False) if eligible else (None, ground_or_invalid)


def segments(rows, counters):
    run = []
    last_call = ""
    previous_xyz = None
    for _timestamp, candidates in groupby(rows, key=lambda row: row[1]):
        fix, break_run = select_candidate(candidates, counters)
        if fix is None:
            if break_run and run:
                yield run
                run, last_call, previous_xyz = [], "", None
            continue
        counters["eligible_unique_reports"] += 1
        xyz = local_position(fix[2], fix[3], fix[4])
        if run:
            dt_ms = fix[1] - run[-1][1]
            assert dt_ms > 0, "Source receipt must be sorted with increasing time after deduplication"
            dt_s = dt_ms / 1000
            known_call_change = fix[9] and last_call and fix[9] != last_call
            jump = (
                np.linalg.norm(xyz[:2] - previous_xyz[:2]) > 100 + 450 * dt_s
                or abs(xyz[2] - previous_xyz[2]) > 30 + 100 * dt_s
            )
            if dt_ms > MAX_GAP_MS or known_call_change or fix[8] & 2 or jump:
                counters["break_gap_over_120s"] += int(dt_ms > MAX_GAP_MS)
                counters["break_callsign_change"] += int(bool(known_call_change))
                counters["break_readsb_new_leg"] += int(bool(fix[8] & 2))
                counters["break_implausible_step"] += int(jump)
                yield run
                run, last_call = [], ""
        run.append(fix)
        last_call = fix[9] or last_call
        previous_xyz = xyz
    if run:
        yield run


def add_windows(arrays, segment, split, day, iso, flight_id):
    starts = np.arange(0, len(segment) - 2 * HALF + 1, STRIDE)
    if not len(starts):
        return 0
    indices = starts[:, None] + np.arange(2 * HALF)
    times = np.asarray([row[1] for row in segment], dtype=np.int64)[indices]
    issue = times[:, HALF - 1]
    relative = ((times - issue[:, None]) / 1000).astype(np.float32)
    xyz = positions(segment).astype(np.float32)[indices]
    speed = (np.asarray([row[5] for row in segment], dtype=np.float32) * KT_TO_M_PER_S)[indices]
    track = np.asarray([row[6] for row in segment], dtype=np.float32)[indices] % 360
    rate = (np.asarray([row[7] for row in segment], dtype=np.float32) * (FT_TO_M / 60))[indices]
    flags = np.asarray([row[8] for row in segment], dtype=np.uint32)[indices]
    n = len(starts)
    arrays["history_xyz_m"].append(xyz[:, :HALF])
    arrays["future_xyz_m"].append(xyz[:, HALF:])
    arrays["history_t_s"].append(relative[:, :HALF])
    arrays["future_t_s"].append(relative[:, HALF:])
    arrays["history_speed_mps"].append(speed[:, :HALF])
    arrays["future_speed_mps"].append(speed[:, HALF:])
    arrays["history_track_deg"].append(track[:, :HALF])
    arrays["future_track_deg"].append(track[:, HALF:])
    arrays["history_vrate_mps"].append(rate[:, :HALF])
    arrays["future_vrate_mps"].append(rate[:, HALF:])
    arrays["history_vrate_is_geometric"].append((flags[:, :HALF] & 4) != 0)
    arrays["future_vrate_is_geometric"].append((flags[:, HALF:] & 4) != 0)
    arrays["issue_time_unix_s"].append(issue / 1000)
    arrays["split"].append(np.repeat(split, n))
    arrays["flight_id"].append(np.repeat(flight_id, n))
    arrays["icao24"].append(np.repeat(iso, n))
    arrays["source_utc_date"].append(np.repeat(day, n))
    arrays["window_id"].append(np.asarray([f"{flight_id}/{start}" for start in starts]))
    return n


def summarize_seconds(values):
    if not len(values):
        return {}
    return {
        "mean": float(values.mean()), "std": float(values.std()),
        "p05": float(np.quantile(values, 0.05)), "median": float(np.median(values)),
        "p95": float(np.quantile(values, 0.95)),
    }


def valid_120_seconds(future):
    right = np.count_nonzero(future < 120, axis=1)
    row = np.arange(len(future))
    right_t = future[row, np.clip(right, 0, HALF - 1)]
    left_t = future[row, np.clip(right - 1, 0, HALF - 1)]
    return (right_t == 120) | ((right > 0) & (right < HALF) & (right_t - left_t <= 12))


def dataset_summary(data, mask):
    hist = data["history_t_s"][mask]
    future = data["future_t_s"][mask]
    t = np.concatenate((hist, future), axis=1)
    eligible = valid_120_seconds(future)
    issue = data["issue_time_unix_s"][mask]
    flight = data["flight_id"][mask]
    return {
        "windows": int(mask.sum()), "aircraft": len(set(data["icao24"][mask])),
        "observed_flight_fragments": len(set(flight)),
        "source_utc_dates": sorted(set(data["source_utc_date"][mask])),
        "issue_unix_s_range": [float(issue.min()), float(issue.max())],
        "inter_report_gap_seconds_window_weighted": summarize_seconds(np.diff(t, axis=1).ravel()),
        "history_span_seconds": summarize_seconds(-hist[:, 0]),
        "future_span_seconds": summarize_seconds(future[:, -1]),
        "windows_covering_120s_with_12s_maximum_bracket": int(eligible.sum()),
        "flight_fragments_covering_120s_with_12s_maximum_bracket": len(set(flight[eligible])),
    }


def verify_splits(data):
    issue = data["issue_time_unix_s"]
    dates = data["source_utc_date"]
    split = data["split"]
    for day in np.unique(dates):
        midnight = (date.fromisoformat(day) - date(1970, 1, 1)).days * 86400
        mask = dates == day
        assert np.all(issue[mask] + data["history_t_s"][mask, 0] >= midnight)
        assert np.all(issue[mask] + data["future_t_s"][mask, -1] < midnight + 86400)
    assert len(set(data["window_id"])) == len(split)
    assert not np.any(data["history_t_s"][:, -1])
    t = np.concatenate((data["history_t_s"], data["future_t_s"]), axis=1)
    assert np.all(np.diff(t, axis=1) > 0)
    assert np.max(np.diff(t, axis=1)) <= 120.0001
    for first, second in (("train", "val"), ("val", "test"), ("train", "test")):
        left, right = split == first, split == second
        assert left.any() and right.any(), (first, second)
        assert not set(dates[left]) & set(dates[right])
        assert not set(data["icao24"][left]) & set(data["icao24"][right])
        assert not set(data["flight_id"][left]) & set(data["flight_id"][right])
        assert max(issue[left] + data["future_t_s"][left, -1]) < min(issue[right] + data["history_t_s"][right, 0])


def prepare(output):
    receipt = json.loads((output / "acquisition_manifest.json").read_text())
    arrays = defaultdict(list)
    counts = {}
    for source in receipt["slices"]:
        day, split = source["dataset_slice_utc"], source["split"]
        path = output / source["path"]
        if sha256_file(path) != source["compressed_sha256"]:
            raise ValueError(f"Source checksum changed: {path}")
        with gzip.open(path, "rt") as stream:
            parsed = json.load(stream)
        counters = Counter(source_reports=len(parsed["data"]))
        for iso, rows in groupby(parsed["data"], key=lambda row: row[0]):
            if not ICAO24.fullmatch(iso):
                counters["non_icao24_reports"] += sum(1 for _ in rows)
                continue
            for run in segments(rows, counters):
                flight_id = f"{day}/{iso}/{run[0][1]}"
                counters["eligible_flight_fragments"] += 1
                n = add_windows(arrays, run, split, day, iso, flight_id)
                counters["windows"] += n
                counters["flight_fragments_with_windows"] += int(n > 0)
        counts[day] = {"split": split, **dict(counters)}
        print(day, counts[day], flush=True)
    data = {key: np.concatenate(values) for key, values in arrays.items()}
    verify_splits(data)
    temporary = output / "windows.partial.npz"
    destination = output / "windows.npz"
    np.savez_compressed(temporary, **data)
    temporary.replace(destination)
    manifest = {
        "dataset": "Independent recorded Bay Area ADS-B 43+43 trajectories",
        "protocol": "data_protocol.md",
        "source_manifest": "acquisition_manifest.json",
        "dataset_path": destination.name,
        "dataset_sha256": sha256_file(destination),
        "archive_source_counts": counts,
        "dataset_by_split": {split: dataset_summary(data, data["split"] == split) for split in SPLITS},
        "dataset_by_date": {day: dataset_summary(data, data["source_utc_date"] == day)
                            for day in sorted(set(data["source_utc_date"]))},
        "partition_checks": {
            "pairwise_utc_date_overlap": 0,
            "pairwise_icao24_overlap": 0,
            "pairwise_segment_id_overlap": 0,
            "ordered_disjoint_observation_times": True,
            "all_issue_windows_within_utc_date": True,
        },
        "array_shapes": {key: list(values.shape) for key, values in data.items()},
    }
    write_json(output / "data_manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    manifest = prepare(args.output)
    print(json.dumps(manifest["dataset_by_split"], indent=2))


if __name__ == "__main__":
    main()
