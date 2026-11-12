"""Synthetic tests for the taxi-out CLI and its shared-model input adapter."""
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from shared_visual_memory import forecast_features, read_rows, validate_input, write_rows
from taxi_out_preflight import build_preflight
from taxi_out_score import score_predictions


def fixture(root, split, index):
    flight = f"synthetic-{index}"
    session = f"synthetic-session-{index}"
    origin = datetime(2025, 1, 1, 12, index, tzinfo=timezone.utc)
    frames = []
    for frame in range(12):
        file = root / f"{flight}-{frame}.png"
        content = f"synthetic image bytes {flight}-{frame}".encode()
        file.write_bytes(content)
        frames.append(dict(seconds=float(frame), source_frame=frame, file=file.name,
                           sha256=hashlib.sha256(content).hexdigest()))
    features = np.array([0, 0, 9, 9, 9, 9, 18, 18, 18, 40, 80, 0], dtype=np.float32)
    alignment = dict(video_start_utc=origin.isoformat(), max_error_seconds=0.1, tolerance_seconds=0.2,
                     method="independent_landmarks", review_ref="synthetic-alignment",
                     identity_verified=True, continuous=True, reuse_permitted=True)
    video = dict(flight_id=flight, clip=flight, source_group=session, split=split,
                 observed_start_seconds=1, cutoff_seconds=8.5, frames=frames,
                 alignment=alignment)
    timing = dict(flight_id=flight, airport="TEST", out_event="OUT", off_event="OFF",
                  out_utc=(origin - timedelta(seconds=10)).isoformat(),
                  off_utc=(origin + timedelta(seconds=30 + index)).isoformat(),
                  max_error_seconds=0.1, verified=True, source_ref="synthetic-timing")
    return video, timing, features[:, None]


class TaxiOutPreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        video, timing, features = fixture(self.root, "test", 0)
        self.video, self.timing = video, timing
        self.features = {video["clip"]: features}

    def build(self):
        return build_preflight([self.video], [self.timing], self.features, self.root)

    def test_off_minus_cutoff_and_matched_six_slot_inputs(self):
        (recent, selected), (target,) = self.build()
        self.assertEqual(target["remaining_seconds"], 21.5)
        self.assertEqual(target["cutoff_utc"], "2025-01-01T12:00:08.500000+00:00")
        self.assertEqual(recent["current"], selected["current"])
        self.assertEqual([frame["index"] for frame in recent["current"]], [7, 8])
        self.assertEqual([frame["index"] for frame in recent["history"]], [3, 4, 5, 6])
        self.assertEqual([frame["index"] for frame in selected["history"]], [1, 2, 3, 6])
        for row in (recent, selected):
            self.assertEqual(row["case_id"], target["case_id"])
            self.assertEqual(row["query_time"], 8.5)
            self.assertEqual(row["observed_start"], 1)
            self.assertFalse({"remaining_seconds", "off_utc", "out_utc"} & row.keys())
            features, times, mask = forecast_features(row, self.features)
            self.assertEqual(features.shape, (6, 1))
            self.assertTrue(np.all(times <= 0))
            np.testing.assert_array_equal(mask, np.ones(6))

    def test_future_frames_features_and_off_timestamp_cannot_change_inputs(self):
        rows, targets = self.build()
        self.features[self.video["clip"]][9:] = np.nan
        for frame in self.video["frames"][9:]:
            (self.root / frame["file"]).unlink()
        self.timing["off_utc"] = "2025-01-01T12:00:34Z"
        changed, updated_targets = self.build()
        self.assertEqual(rows, changed)
        self.assertEqual(updated_targets[0]["remaining_seconds"], targets[0]["remaining_seconds"] + 4)
        corrupted = copy.deepcopy(rows[0])
        corrupted["current"][-1]["seconds"] = corrupted["query_time"] + 1
        with self.assertRaisesRegex(ValueError, "Future frame"):
            validate_input(corrupted)

    def test_cutoff_includes_same_timestamp_frame(self):
        self.video["cutoff_seconds"] = 8
        rows, _ = self.build()
        for row in rows:
            self.assertEqual(row["current"][-1]["seconds"], row["query_time"])

    def test_rejects_invalid_endpoint_semantics_and_order(self):
        for patch, message in (
            ({"verified": False}, "Verified operational"),
            ({"off_event": "ADS-B airborne"}, "Verified operational"),
            ({"out_utc": "2025-01-01T12:00:30Z"}, "OUT must precede OFF"),
            ({"out_utc": "2025-01-01T12:00:31Z"}, "OUT must precede OFF"),
            ({"off_utc": "2025-01-01T12:00:30"}, "explicit UTC"),
            ({"off_utc": "2025-01-01T13:00:30+01:00"}, "explicit UTC"),
            ({"off_utc": "2025-01-01T12:00:08.60Z"}, "accounting for clock error"),
            ({"out_utc": "2025-01-01T12:00:08.40Z"}, "accounting for clock error"),
        ):
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, message):
                build_preflight([self.video], [dict(self.timing, **patch)], self.features, self.root)

    def test_requires_alignment_review_and_operational_record(self):
        with self.assertRaisesRegex(ValueError, "No operational timing"):
            build_preflight([self.video], [], self.features, self.root)
        self.video["alignment"]["max_error_seconds"] = 0.3
        with self.assertRaisesRegex(ValueError, "predeclared alignment tolerance"):
            self.build()
        self.video["alignment"]["reuse_permitted"] = False
        with self.assertRaisesRegex(ValueError, "reviewed flight match, continuity and reuse permission"):
            self.build()

    def test_enforces_flight_and_session_split_isolation(self):
        other, other_timing, features = fixture(self.root, "train", 1)
        self.features[other["clip"]] = features
        with self.assertRaisesRegex(ValueError, "Flight occurs in more than one split"):
            build_preflight([self.video, dict(other, flight_id=self.video["flight_id"])],
                            [self.timing], self.features, self.root)
        with self.assertRaisesRegex(ValueError, "Source session occurs in more than one split"):
            build_preflight([self.video, dict(other, source_group=self.video["source_group"])],
                            [self.timing, other_timing], self.features, self.root)
        with self.assertRaisesRegex(ValueError, "one frozen cutoff per departure"):
            build_preflight([self.video, dict(other, split="test", flight_id=self.video["flight_id"])],
                            [self.timing], self.features, self.root)
        with self.assertRaisesRegex(ValueError, "Duplicate operational record"):
            build_preflight([self.video], [self.timing, self.timing], self.features, self.root)

    def test_requires_an_eligible_prefix_with_five_history_candidates(self):
        self.video["cutoff_seconds"] = 6
        with self.assertRaisesRegex(ValueError, "at least five historical candidates"):
            self.build()

    def test_checks_bytes_even_for_an_unselected_candidate(self):
        unselected = self.video["frames"][0]
        self.video["observed_start_seconds"] = 0
        self.features[self.video["clip"]][:7, 0] = [0, 0, 0, 3, 6, 9, 12]
        rows, _ = self.build()
        self.assertTrue(all(unselected["file"] not in [f["file"] for f in row["history"]]
                            for row in rows))
        (self.root / unselected["file"]).write_text("wrong")
        with self.assertRaisesRegex(ValueError, "Frame checksum mismatch"):
            self.build()

    def test_cli_emits_separate_artifacts_for_three_synthetic_departures(self):
        videos, timings = [self.video], [self.timing]
        for index, split in enumerate(("train", "validation"), start=1):
            video, timing, features = fixture(self.root, split, index)
            videos.append(video)
            timings.append(timing)
            self.features[video["clip"]] = features
        video_file, timing_file = self.root / "videos.jsonl", self.root / "timings.jsonl"
        feature_file, out = self.root / "features.npz", self.root / "preflight"
        write_rows(video_file, videos)
        write_rows(timing_file, timings)
        np.savez(feature_file, **self.features)
        command = [sys.executable, str(Path(__file__).with_name("taxi_out_preflight.py")),
                   "--videos", str(video_file), "--timings", str(timing_file),
                   "--features", str(feature_file), "--frame-root", str(self.root),
                   "--out", str(out), "--synthetic"]
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        status = json.loads(result.stdout)
        self.assertEqual(json.loads((out / "preflight_status.json").read_text()), status)
        self.assertTrue(status["synthetic"])
        self.assertEqual(status["departures_by_split"], {"train": 1, "validation": 1, "test": 1})
        inputs = read_rows(out / "inference_manifest.jsonl")
        targets = read_rows(out / "taxi_out_targets.jsonl")
        self.assertEqual(len(inputs), 6)
        self.assertTrue(all(row["data_status"] == "synthetic_taxi_out_fixture" for row in inputs))
        self.assertTrue(all(row["synthetic"] for row in targets))
        self.assertEqual([row["remaining_seconds"] for row in targets], [21.5, 22.5, 23.5])
        predictions = self.root / "predictions.jsonl"
        write_rows(predictions, self.predictions(self.video["flight_id"], 22.5, 21.5))
        scored = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("taxi_out_score.py")),
             "--targets", str(out / "taxi_out_targets.jsonl"), "--predictions", str(predictions)],
            check=True, capture_output=True, text=True,
        )
        scores = json.loads(scored.stdout)
        self.assertTrue(scores["synthetic"])
        self.assertEqual(scores["overall"]["mae_seconds"],
                         {"recent_b4": 1.0, "feature_change_b4": 0.0, "train_median": 1.0})
        rerun = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(rerun.returncode, 2)
        self.assertIn("Use a new output directory", rerun.stderr)

    @staticmethod
    def predictions(case_id, recent, selected):
        return [dict(case_id=case_id, arm="recent_b4", predicted_remaining_seconds=recent),
                dict(case_id=case_id, arm="feature_change_b4", predicted_remaining_seconds=selected)]

    def test_scores_equal_departure_weight_and_train_only_median(self):
        videos, timings = [self.video], [self.timing]
        for index, split in enumerate(("train", "validation", "test", "train", "test"), start=1):
            video, timing, features = fixture(self.root, split, index)
            videos.append(video)
            timings.append(timing)
            self.features[video["clip"]] = features
        timings[5]["airport"] = "ALT"
        _, targets = build_preflight(videos, timings, self.features, self.root, synthetic=True)
        targets[2]["remaining_seconds"] = 500  # A validation label must not affect the baseline.
        predictions = (self.predictions(videos[0]["flight_id"], 22.5, 24.5)
                       + self.predictions(videos[3]["flight_id"], 26.5, 24.5)
                       + self.predictions(videos[5]["flight_id"], 35.5, 29.5))
        scores = score_predictions(targets, predictions)
        self.assertEqual(scores["train_median_seconds"], 24.0)
        self.assertEqual(scores["overall"]["departures"], 3)
        self.assertEqual(scores["overall"]["mae_seconds"],
                         {"recent_b4": 4.0, "feature_change_b4": 2.0, "train_median": 5.5 / 3})
        self.assertEqual(scores["overall"]["paired_selected_minus_recent_mae_seconds"], -2.0)
        self.assertEqual(scores["by_airport"]["ALT"]["departures"], 1)
        self.assertEqual(scores["by_airport"]["TEST"]["departures"], 2)

    def test_scoring_rejects_incomplete_duplicate_or_invalid_predictions(self):
        other, timing, features = fixture(self.root, "train", 1)
        self.features[other["clip"]] = features
        _, targets = build_preflight([self.video, other], [self.timing, timing],
                                     self.features, self.root, synthetic=True)
        recent, selected = self.predictions(self.video["flight_id"], 22.5, 21.5)
        with self.assertRaisesRegex(ValueError, "cover every test departure"):
            score_predictions(targets, [recent])
        for row in (recent, dict(selected, case_id=other["flight_id"]), dict(selected, arm="unknown")):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "unique test departure/arm"):
                score_predictions(targets, [recent, row])
        for value in (-1, float("nan"), float("inf"), "2", False):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "nonnegative seconds"):
                score_predictions(targets, [recent, dict(selected, predicted_remaining_seconds=value)])
        with self.assertRaisesRegex(ValueError, "distinct train and test"):
            score_predictions(targets[:1], [recent, selected])
        with self.assertRaisesRegex(ValueError, "synthetic and reviewed"):
            score_predictions([targets[0], dict(targets[1], synthetic=False)], [recent, selected])


if __name__ == "__main__":
    unittest.main()
