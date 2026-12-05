"""PROCEDURAL: verify fresh-case menus, timing, and paired-score arithmetic."""

from collections import Counter
import importlib.util
import json
import unittest
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec("numpy"), "The ablation lab requires NumPy")
class ExperienceAblationLabTests(unittest.TestCase):
    def setUp(self):
        from forecast_agents import experience_ablation_lab as lab

        self.lab = lab

    def test_menus_expose_the_same_eight_candidates_without_clock_assignments_or_truth(self):
        lab = self.lab
        with patch.object(lab, "_tracks") as simulator, patch.object(lab, "_report_clock") as clock:
            menus = [lab.menu(case_id) for case_id in lab.cases()]
        simulator.assert_not_called()
        clock.assert_not_called()
        self.assertEqual(Counter(row["boundary"] for row in menus),
                         {"gander_shanwick": 4, "new_york_santa_maria": 4})
        self.assertEqual(len({row["profile_pair"] for row in menus}), 8)
        for row in menus:
            self.assertEqual(len(row["candidates"]), 8)
            self.assertEqual({(entry["aircraft"], entry["weather"]) for entry in row["candidates"]},
                             {(aircraft, wind) for aircraft in ("E1", "E2", "W1", "W2")
                              for wind in ("steady", "gusts")})
            self.assertEqual(len({entry["candidate_id"] for entry in row["candidates"]}), 8)
            self.assertEqual(row["tail_definition"], "upper_quartile")
            self.assertEqual(row["primary_metric"], "horizontal_error_km")
            for forbidden in ("simulation_seed", "schedule_seed", "schedules", "maneuver_confirmation"):
                self.assertNotIn(forbidden, row)
            json.dumps(row, allow_nan=False)

    def test_fresh_inputs_are_fixed_and_disjoint_from_original_labs(self):
        lab = self.lab
        old_protocol = lab.lab._protocol()["profile"]
        old_profiles = {f"{distance}km_{speed}kt" for distance in old_protocol["start_distances_km"]
                        for speed in old_protocol["speed_kt"]} | set(lab.lab.PAIRS)
        old_seeds = set(old_protocol["seeds"]) | {p["straight_seed"] for p in lab.lab.PAIRS.values()}
        trials = [lab.TRIALS[case_id] for case_id in lab.cases()]
        self.assertFalse({trial.profile_pair for trial in trials} & old_profiles)
        self.assertFalse({trial.simulation_seed for trial in trials} & old_seeds)
        self.assertFalse({trial.schedule_seed for trial in trials} & set(lab.lab.SCHEDULE_SEEDS))
        self.assertEqual(len({trial.schedule_seed for trial in trials}), len(trials))

    def test_clocks_do_not_depend_on_the_simulator_or_forecaster(self):
        import numpy as np

        lab = self.lab
        with patch.object(lab, "_tracks") as simulator, patch.object(lab.lab, "_frozen_model") as fit:
            clocks = [lab._report_clock(case_id)[1] for case_id in lab.cases()]
        simulator.assert_not_called()
        fit.assert_not_called()
        self.assertEqual(len({clock.tobytes() for clock in clocks}), len(clocks))
        for clock in clocks:
            self.assertEqual(clock.shape, (16, 3))
            self.assertTrue(np.all(clock[:, -1] == 1500))
            self.assertTrue(np.all(np.diff(clock, axis=1) > 0))
            gaps = clock[:, 2] - clock[:, 1]
            self.assertTrue(np.all(gaps[8:] > gaps[:8]))

    def test_signed_interaction_is_turn_gap_penalty_minus_straight_gap_penalty(self):
        import numpy as np

        values = np.array([[[10, 20], [12, 24]], [[22, 30], [20, 35]]], dtype=float)
        output = self.lab._summarize_cells(values)
        self.assertEqual(output["flow_cell_horizontal_error_km"],
                         {"straight_short": 15, "straight_long": 18, "turn_short": 26, "turn_long": 27.5})
        self.assertEqual(output["straight_long_minus_short_km"], 3)
        self.assertEqual(output["turn_long_minus_short_km"], 1.5)
        self.assertEqual(output["signed_flow_gap_turn_interaction_km"], -1.5)
        self.assertEqual(output["interaction_range_across_timing_pairs_km"], [-4, 1])

    def test_invalid_case_rejects_before_tracks_are_requested(self):
        with patch.object(self.lab, "_tracks") as simulator, self.assertRaises(ValueError):
            self.lab.menu("unknown")
        simulator.assert_not_called()


if __name__ == "__main__":
    unittest.main()
