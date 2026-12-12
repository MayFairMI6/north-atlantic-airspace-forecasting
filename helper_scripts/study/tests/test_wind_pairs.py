"""PROCEDURAL: check paired wind scoring with issue-time synthetic fixtures."""

from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from score_wind_pairs import (
    BOOTSTRAP_DRAWS,
    accuracy_weights,
    break_even_accuracy,
    issue_forecasts,
    profile_bootstrap_indices,
    score_cells,
)


class WindPairScoreTests(unittest.TestCase):
    def test_signal_applies_only_issued_change_and_scores_fit_seeds_separately(self):
        archive = {
            "source_heading_aligned_flow_draws_m": np.array([[[[1, 0]]], [[[-1, 0]]]]),
            "two_report_constant_velocity_draws_m": np.zeros((1, 1, 1, 2)),
        }
        basis = np.array([[[0, -1], [1, 0]]])
        protocol = {
            "prior_wind_east_north_mps": [18, -4],
            "no_warning_wind_east_north_mps": [18, -4],
            "issued_warning_wind_east_north_mps": [-9, 2],
        }
        prior, issued, forecasts = issue_forecasts(archive, np.array([True]), basis, protocol)
        for _, centre, predictions in forecasts.values():
            np.testing.assert_array_equal(predictions[0], centre)
            np.testing.assert_array_equal(
                predictions[1] - centre, np.broadcast_to([-16_200, 3_600], centre.shape),
            )

        endpoints = np.array([[[0, 0]], [[-21_600, 4800]]])
        winds = np.array([[[18, -4]], [[-18, 4]]])
        base, updated = score_cells(prior, issued, forecasts, endpoints, winds)
        self.assertEqual(base["flow_endpoint_error_m"][0, 0, 0], 1.0)
        self.assertEqual(base["constant_velocity_endpoint_error_m"][0, 0, 0], 0.0)
        for key in base:
            np.testing.assert_array_equal(updated[key][:, 0], base[key][:, 0])
            self.assertGreater(updated[key][0, 1, 0], base[key][0, 1, 0])
            self.assertLess(updated[key][1, 1, 0], base[key][1, 1, 0])

    def test_accuracy_preserves_truth_prevalence_and_solves_break_even(self):
        deltas = np.array([[0.0, 3.0], [0.0, -5.0]])
        weights = accuracy_weights(0.75)
        np.testing.assert_array_equal(weights.sum(axis=1), [0.5, 0.5])
        self.assertEqual(np.sum(weights * deltas), -1.5)
        threshold = break_even_accuracy(deltas)["symmetric_accuracy"]
        self.assertEqual(threshold, 0.375)
        self.assertEqual(np.sum(accuracy_weights(threshold) * deltas), 0)
        self.assertTrue(break_even_accuracy(np.zeros((2, 2)))["all_accuracies_tie"])
        self.assertIsNone(break_even_accuracy(np.ones((2, 2)))["symmetric_accuracy"])

    def test_profile_bootstrap_preserves_case_pairs_and_site_counts(self):
        sites = np.repeat(["west", "east"], 16)
        profiles = np.tile(np.repeat(np.arange(8), 2), 2)
        selected = np.ones(32, dtype=bool)
        draws = profile_bootstrap_indices(sites, profiles, selected)
        self.assertEqual(draws.shape, (BOOTSTRAP_DRAWS, 32))
        np.testing.assert_array_equal(draws, profile_bootstrap_indices(sites, profiles, selected))
        np.testing.assert_array_equal(sites[draws[:, :16]], np.full((BOOTSTRAP_DRAWS, 16), "east"))
        np.testing.assert_array_equal(sites[draws[:, 16:]], np.full((BOOTSTRAP_DRAWS, 16), "west"))
        np.testing.assert_array_equal(profiles[draws[:, ::2]], profiles[draws[:, 1::2]])
        np.testing.assert_array_equal(draws[:, ::2] + 1, draws[:, 1::2])


if __name__ == "__main__":
    unittest.main()
