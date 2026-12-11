"""PROCEDURAL: verify the submission's core experiment entry points."""

import math
import unittest

import numpy as np

from flowatc.execution import smoke
from flowatc.results import reproduce
from audit_jfk_occupancy import cell_metrics
from evaluate_occupancy_prediction_regions import fit_radius


class ReproductionTest(unittest.TestCase):
    def test_archive_and_main_numeric_conclusions(self):
        data = reproduce()
        policy = data['terminal']['later']['departure_proxy']['errors_m']
        self.assertLess(policy['recent']['three_d']['ade'], policy['spaced']['three_d']['ade'])
        transfer = data['august_heathrow']['point']['errors_m']
        self.assertGreater(transfer['recent']['three_d']['ade'], transfer['cv']['three_d']['ade'])
        jfk = data['september_regions']['airports']['jfk']['departure_proxy']
        heathrow = data['september_regions']['airports']['heathrow']['departure_proxy']
        self.assertAlmostEqual(jfk['methods']['jfk_flow_disk']['coverage'][-1], 0.8)
        self.assertAlmostEqual(heathrow['methods']['jfk_flow_disk']['coverage'][-1], 180 / 362)
        self.assertEqual(data['bluebird']['forecast_windows'], 60)

    def test_grid_includes_tied_cells_at_the_mass_boundary(self):
        draws = np.array([[0, 0]] * 3 + [[100, 0], [200, 0]])
        brier, covered, area = cell_metrics(draws, np.array([200, 0]), 100)
        self.assertTrue(covered)
        self.assertEqual(area, 30_000)
        self.assertAlmostEqual(brier, 1.04)

    def test_radius_is_a_finite_order_statistic(self):
        errors = np.arange(1, 11)[:, None]
        np.testing.assert_array_equal(fit_radius(errors, 0.8), [9])
        with self.assertRaises(ValueError):
            fit_radius(errors[:2], 0.8)

    def test_smoke_runs_both_trainers_on_a_user_selected_seed(self):
        result = smoke(41)
        self.assertEqual(result['seed'], 41)
        self.assertEqual((result['train'], result['validation'], result['test']), (16, 8, 8))
        self.assertEqual(set(result['fits']), {'compact_residual', 'transformer_direct'})
        self.assertTrue(all(math.isfinite(row['ade_m']) for row in result['fits'].values()))


if __name__ == '__main__':
    unittest.main()
