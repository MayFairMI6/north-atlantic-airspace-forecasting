"""PROCEDURAL: test timing isolation, reproducibility, and paired score arithmetic."""

import importlib.util
import json
import os
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec("numpy"), "Scenario lab tests need the NumPy scorer environment")
class ScenarioLabTests(unittest.TestCase):
    def setUp(self):
        from forecast_agents import scenario_lab

        self.lab = scenario_lab
        self.design = dict(boundary="gander_shanwick", aircraft="E1", profile_pair="405km_445kt",
                           weather="steady", schedule_seed=17, tail_definition="upper_quartile",
                           primary_metric="energy_score_km")

    def test_catalog_contains_choices_without_target_scores(self):
        catalog = self.lab.catalog()
        self.assertEqual(len(catalog["eligible_scenarios"]), 32)
        self.assertEqual(catalog["clock"], {"issue_s": 1500, "target_s": 2100, "horizon_s": 600,
                                           "latest_report_age_s": 0, "report_count": 3})
        self.assertNotIn("cells", catalog)
        self.assertNotIn("covered80", catalog["choices"]["primary_metric"])
        self.assertIsNone(catalog["profiles"]["405km_460kt"]["archive_profile_indices"])
        for field, value in self.design.items():
            self.assertIn(value, catalog["choices"][field])

    def test_schedules_hold_latest_report_and_match_earlier_gap(self):
        source = self.lab._observed_offsets()
        for tail in self.lab.TAILS:
            schedule = self.lab._schedules(tail, 17)
            self.assertEqual(schedule, self.lab._schedules(tail, 17))
            self.assertNotEqual(schedule["pairs"], self.lab._schedules(tail, 29)["pairs"])
            self.assertEqual(len(schedule["pairs"]), self.lab.SCHEDULE_PAIR_COUNT)
            all_source_rows, selected_clocks = set(), set()
            for pair in schedule["pairs"]:
                for gap in ("short", "long"):
                    entry = pair[gap]
                    report = entry["report_seconds"]
                    self.assertEqual(report, (source[entry["source_row"]] + self.lab.ISSUE_S).tolist())
                    self.assertTrue(0 <= report[0] < report[1] < report[2] == self.lab.ISSUE_S)
                    self.assertNotIn(entry["source_row"], all_source_rows)
                    self.assertNotIn(tuple(report), selected_clocks)
                    all_source_rows.add(entry["source_row"])
                    selected_clocks.add(tuple(report))
                short, long = pair["short"], pair["long"]
                lower, upper = schedule["typical_latest_gap_bounds_s"]
                self.assertTrue(lower <= short["latest_gap_s"] <= upper)
                self.assertGreaterEqual(long["latest_gap_s"], schedule["tail_latest_gap_threshold_s"])
                difference = abs(short["earlier_gap_s"] - long["earlier_gap_s"])
                self.assertEqual(difference, pair["earlier_gap_abs_difference_s"])
                self.assertLessEqual(difference, self.lab.EARLIER_GAP_CALIPER_S)

    def test_invalid_design_fails_before_execution(self):
        with patch.object(self.lab, "_execute") as runner:
            for invalid in ({**self.design, "schedule_seed": 17.0}, {**self.design, "aircraft": "E3"},
                            {**self.design, "primary_metric": "covered80"}, {**self.design, "late_report": 12}, {}):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    self.lab.execute(invalid)
            runner.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("torch"), "Forecast scoring requires PyTorch")
    def test_archived_steady_design_scores_paired_endpoints_after_frozen_predictions(self):
        result = self.lab.execute(self.design)
        json.dumps(result, allow_nan=False)
        self.assertEqual(set(result["cells"]), set(self.lab.CELLS))
        self.assertEqual(result["counts"]["distinct_simulated_endpoints"], 2)
        self.assertEqual(result["counts"]["matched_schedule_pairs"], 8)
        self.assertEqual(result["counts"]["unique_forecast_inputs"], 16)
        self.assertEqual(result["counts"]["forecast_windows"], 32)
        self.assertEqual(result["provenance"]["source_type"], "simulation_archive_replay")
        self.assertEqual(result["provenance"]["schedule_source_fields"], ["history_time_s"])
        self.assertTrue(result["provenance"]["future_state_poisoning_passed"])
        self.assertTrue(result["provenance"]["forecast_before_target_lookup"])
        self.assertFalse(result["provenance"]["live_data"])
        self.assertFalse(result["provenance"]["supports_population_calibration"])
        maneuver = result["maneuver_confirmation"]
        self.assertTrue(maneuver["preissue_tracks_identical"])
        self.assertTrue(maneuver["realized_after_issue_by_target"])
        self.assertGreater(maneuver["first_100m_route_separation_s"], self.lab.ISSUE_S)
        self.assertLessEqual(maneuver["first_100m_route_separation_s"], self.lab.TARGET_S)
        self.assertEqual(result["profiles"]["straight"]["issue_lat_lon"], result["profiles"]["turn"]["issue_lat_lon"])
        self.assertNotEqual(result["profiles"]["straight"]["target_lat_lon"], result["profiles"]["turn"]["target_lat_lon"])
        for gap in ("short", "long"):
            self.assertEqual(result["cells"][f"straight_{gap}"]["mean_predicted_offsets_east_north_km"],
                             result["cells"][f"turn_{gap}"]["mean_predicted_offsets_east_north_km"])
        for method, metrics in result["paired_gap_penalty"].items():
            for metric, gaps in metrics.items():
                cells = {key: row["methods"][method][metric] for key, row in result["cells"].items()}
                straight = cells["straight_long"] - cells["straight_short"]
                turn = cells["turn_long"] - cells["turn_short"]
                self.assertAlmostEqual(gaps["straight_long_minus_short"], straight)
                self.assertAlmostEqual(gaps["turn_long_minus_short"], turn)
                self.assertAlmostEqual(gaps["turn_minus_straight"], turn - straight)
        result["cells"].clear()
        rerun = self.lab.execute({**self.design, "primary_metric": "horizontal_error_km"})
        self.assertEqual(rerun["primary_result"]["metric"], "horizontal_error_km")
        self.assertEqual(set(rerun["cells"]), set(self.lab.CELLS))

    def test_new_gust_pair_reuses_forcing_and_turns_after_issue(self):
        lab = self.lab
        bluebird = lab.ROOT.parent / "BluebirdATC-v0.4.0/.venv/bin/python"
        if not (bluebird.is_file() or os.getenv("BLUEBIRD_PYTHON") or importlib.util.find_spec("bluebird_dt")):
            self.skipTest("Matched gust simulation requires Bluebird 0.4.0")
        import numpy as np

        clock, tracks, source = lab._tracks("new_york_santa_maria", "405km_460kt", "gusts")
        self.assertEqual(source, "bluebird_simulation")
        np.testing.assert_array_equal(tracks[0, clock <= lab.ISSUE_S], tracks[1, clock <= lab.ISSUE_S])
        for plane in range(tracks.shape[2]):
            confirmation = lab._confirm_maneuver(clock, tracks[:, :, plane])
            self.assertTrue(confirmation["realized_after_issue_by_target"])
            self.assertGreater(confirmation["target_ground_track_direction_difference_deg"], 19)


if __name__ == "__main__":
    unittest.main()
