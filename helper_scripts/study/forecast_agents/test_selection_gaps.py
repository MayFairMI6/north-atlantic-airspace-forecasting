"""PROCEDURAL. Check the exact tests and the hindsight gap used by selection_gaps."""
from itertools import product
import unittest

import numpy as np

from forecast_agents.selection_gaps import exact_sign_flip_test, exact_sign_test, rank_against


class SelectionGapTests(unittest.TestCase):
    def test_sign_flip_matches_brute_force(self):
        values = np.random.default_rng(3).normal(size=9)
        observed = abs(values.sum())
        expected = sum(abs(np.dot(signs, values)) >= observed - 1e-12 for signs in product((-1, 1), repeat=9))
        self.assertEqual(exact_sign_flip_test(values)["as_or_more_extreme"], expected)

    def test_sign_test(self):
        self.assertAlmostEqual(exact_sign_test([1.0] * 5)["p_two_sided"], 2 / 32)
        self.assertEqual(exact_sign_test([0.0, 0.0])["p_two_sided"], 1.0)
        result = exact_sign_test([-1.0, 1.0, 0.0])
        self.assertEqual((result["lower"], result["higher"], result["ties"]), (1, 1, 1))

    def test_rank_counts_strictly_better(self):
        self.assertEqual(rank_against(2.0, [1.0, 2.0, 3.0]), 2)
        self.assertEqual(rank_against(0.5, [1.0, 2.0]), 1)


if __name__ == "__main__":
    unittest.main()
