"""PROCEDURAL: exercise evidence isolation and archived metric recomputation."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from forecast_agents.evidence import AGES, ARCHIVE_DIR, EvidenceArchive

FOCAL = "new_york_santa_maria"
HELD_OUT = "gander_shanwick"


def _forecast_pair(archive, case):
    return [archive.forecast(case, age) for age in AGES]


class EvidenceTests(unittest.TestCase):
    def test_fixed_clock_and_known_results(self):
        archive = EvidenceArchive()
        for case, profile, score_expected in (
            (FOCAL, 7, (18.692835667372236, 24.77468135644459)),
            (HELD_OUT, 3, (38.34800402722893, 42.15547274793659)),
        ):
            with self.subTest(case=case):
                scenario = archive.scenario(case)
                self.assertEqual(scenario["profile_index"], profile)
                self.assertFalse(scenario["live_data"])
                for age in AGES:
                    reports = archive.observe(case, age)
                    self.assertEqual((reports["issue_min"], reports["target_min"]), (20, 30))
                    self.assertEqual(reports["report_minutes"], [10 - age, 15 - age, 20 - age])
                    self.assertEqual([r["minute"] for r in reports["reports"]], reports["report_minutes"])
                forecasts = _forecast_pair(archive, case)
                self.assertEqual(
                    [p["seed"] for p in forecasts[0]["methods"]["source_heading_aligned_flow"]["predictions"]],
                    [17, 29, 41],
                )
                outcome = archive.outcome(case)
                for age, reference in zip(AGES, score_expected):
                    scoring = archive.score(case, age)
                    self.assertEqual(outcome["truth_signed_distance_km"], scoring["truth_signed_distance_km"])
                    self.assertIsNone(scoring["energy_score_km"])
                    self.assertAlmostEqual(scoring["methods"]["concise"]["metrics"]["horizontal_error_km"], reference)
                    self.assertEqual(scoring["methods"]["concise"]["metrics"]["covered80"], 0)

    def test_release_requires_both_ages_for_the_same_case(self):
        archive = EvidenceArchive()
        archive.forecast(FOCAL, 0)
        _forecast_pair(archive, HELD_OUT)
        with self.assertRaisesRegex(RuntimeError, "both ages"):
            archive.outcome(FOCAL)
        with self.assertRaisesRegex(RuntimeError, "outcome"):
            archive.score(HELD_OUT, 0)
        archive.outcome(HELD_OUT)
        archive.score(HELD_OUT, 10)
        with self.assertRaisesRegex(RuntimeError, "outcome"):
            archive.score(FOCAL, 0)

    def test_future_track_states_and_scored_receipts_cannot_change_preissue_evidence(self):
        baseline = EvidenceArchive()
        with tempfile.TemporaryDirectory() as path:
            directory = Path(path) / "archive"
            shutil.copytree(ARCHIVE_DIR, directory)
            track_path = directory / "tracks.json"
            tracks = json.loads(track_path.read_bytes())
            for track in tracks["tracks"]:
                track["crossing_s"] = -20
                for index, sample_second in enumerate(tracks["time_s"]):
                    if sample_second > 20 * 60:
                        track["states_lat_lon_fl"][index] = [0.0, 0.0, 0.0]
            raw = json.dumps(tracks).encode()
            track_path.write_bytes(raw)
            case_path = directory / "cases.json"
            manifest = json.loads(case_path.read_bytes())
            manifest["provenance"]["tracks_sha256"] = sha256(raw).hexdigest()
            for case in manifest["cases"]:
                case["truth_lat_lon"] = [0.0, 0.0]
                case["truth_east_north_km"] = [0.0, 0.0]
                case["truth_boundary_xy_km"] = [0.0, 0.0]
                case["truth_signed_distance_km"] = -999
                case["crossing_s"] = -20
            case_path.write_text(json.dumps(manifest))
            (directory / "scores.json").unlink()
            poisoned = EvidenceArchive(directory)
            for case in (FOCAL, HELD_OUT):
                self.assertEqual(poisoned.scenario(case), baseline.scenario(case))
                for age in AGES:
                    self.assertEqual(poisoned.observe(case, age), baseline.observe(case, age))
                    self.assertEqual(poisoned.forecast(case, age), baseline.forecast(case, age))
                with self.assertRaisesRegex(ValueError, "paired boundary projection"):
                    poisoned.outcome(case)

    def test_tampered_score_receipt_fails_recalculation(self):
        with tempfile.TemporaryDirectory() as path:
            directory = Path(path) / "archive"
            shutil.copytree(ARCHIVE_DIR, directory)
            score_path = directory / "scores.json"
            stored = json.loads(score_path.read_bytes())
            row = next(item for item in stored if item["case_id"] == f"{FOCAL}__p7__steady__E1__age00")
            row["methods"]["concise"]["metrics"]["covered80"] = 1
            score_path.write_text(json.dumps(stored))
            archive = EvidenceArchive(directory)
            _forecast_pair(archive, FOCAL)
            archive.outcome(FOCAL)
            with self.assertRaisesRegex(ValueError, "concise mean covered80"):
                archive.score(FOCAL, 0)

    def test_consumer_cannot_change_forecast_or_outcome_held_for_scoring(self):
        archive = EvidenceArchive()
        forecast, _ = _forecast_pair(archive, FOCAL)
        forecast["methods"]["concise"]["predictions"][0]["radius80_km"] = 500
        outcome = archive.outcome(FOCAL)
        outcome["truth_lat_lon"][0] = 0
        self.assertEqual(archive.score(FOCAL, 0)["methods"]["concise"]["metrics"]["covered80"], 0)


if __name__ == "__main__":
    unittest.main()
