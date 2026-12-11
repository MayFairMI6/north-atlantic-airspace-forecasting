"""PROCEDURAL: test the frozen second holdout and its truth-release boundary."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from forecast_agents.evidence import AGES, BASELINES
from forecast_agents.holdout import ENERGY, HOLDOUT_CASES, HOLDOUT_DIR, HoldoutArchive


class HoldoutTests(unittest.TestCase):
    def test_both_ages_share_truth_and_agree_with_reference(self):
        archive = HoldoutArchive()
        for case, (_, _, index, seed) in HOLDOUT_CASES.items():
            with self.subTest(case=case):
                scenario = archive.scenario(case)
                self.assertEqual((scenario["profile_index"], scenario["profile_seed"]), (index, seed))
                for age in AGES:
                    observed = archive.observe(case, age)
                    self.assertEqual((observed["issue_min"], observed["target_min"]), (20, 30))
                    self.assertEqual(observed["report_minutes"], [10 - age, 15 - age, 20 - age])
                    forecast = archive.forecast(case, age)
                    self.assertEqual(set(forecast["methods"]), set(BASELINES))
                    self.assertNotIn("truth_signed_distance_km", forecast)
                    flow = forecast["methods"]["source_heading_aligned_flow"]["predictions"]
                    self.assertEqual([prediction["seed"] for prediction in flow], [17, 29, 41])
                    self.assertEqual([prediction["draw_count"] for prediction in flow], [32, 32, 32])
                    self.assertNotIn("draws_key", flow[0])
                outcome = archive.outcome(case)
                for age in AGES:
                    score = archive.score(case, age)
                    self.assertEqual(score["truth_signed_distance_km"], outcome["truth_signed_distance_km"])
                    self.assertEqual(set(score[ENERGY]), set(BASELINES))
                    cv = score["methods"]["two_report_constant_velocity"]["metrics"]
                    self.assertAlmostEqual(cv[ENERGY], cv["horizontal_error_km"])
                    for method in BASELINES:
                        self.assertAlmostEqual(score[ENERGY][method], score["methods"][method]["metrics"][ENERGY])

    def test_preforecast_tools_do_not_open_hidden_files(self):
        case = "gander_shanwick_p1"
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            for filename in ("manifest.json", "inputs.json", "draws.json"):
                shutil.copyfile(HOLDOUT_DIR / filename, directory / filename)
            archive = HoldoutArchive(directory)
            archive.scenario(case)
            archive.observe(case, 0)
            archive.forecast(case, 0)
            with self.assertRaisesRegex(RuntimeError, "both ages"):
                archive.outcome(case)
            with self.assertRaisesRegex(RuntimeError, "outcome"):
                archive.score(case, 0)
            archive.forecast(case, 10)
            with self.assertRaises(FileNotFoundError):
                archive.outcome(case)

    def test_rejects_tampered_draws(self):
        case = "new_york_santa_maria_p2"
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            for filename in ("manifest.json", "inputs.json", "draws.json"):
                shutil.copyfile(HOLDOUT_DIR / filename, directory / filename)
            path = directory / "draws.json"
            draws = json.loads(path.read_bytes())
            next(iter(draws.values()))[0][0] += 1
            path.write_text(json.dumps(draws))
            with self.assertRaisesRegex(ValueError, "draws.json digest"):
                HoldoutArchive(directory).forecast(case, 0)


if __name__ == "__main__":
    unittest.main()
