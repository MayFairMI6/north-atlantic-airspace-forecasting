"""PROCEDURAL. Check subset enumeration, calibrated weights, and outcome separation."""

from dataclasses import asdict
import json
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from . import budget_estimators as study


def candidate(candidate_id, heading, wind, clearance=0.0, radius=2.0):
    return study.Candidate(candidate_id, heading, wind, clearance, radius)


class EstimatorTests(unittest.TestCase):
    def setUp(self):
        self.menu = study.Menu("case", "boundary", (
            candidate("9ab", 90, "gusts", 1), candidate("e675", 270, "gusts", 3),
            candidate("%", 90, "steady", -1), candidate("::", 90, "steady", -2),
            candidate("...", 90, "gusts", -3), candidate("Q", 270, "gusts", 6),
            candidate("Z", 270, "steady", 4), candidate("?", 90, "gusts", 8),
        ))
        self.scaling = study.fit_feature_scaling([self.menu])
        self.outcomes = {row.candidate_id: float(index ** 2) for index, row in enumerate(self.menu.candidates)}

    def test_every_subset_and_shared_scoring(self):
        for budget in study.BUDGETS:
            plan = study.plan_budget(self.menu, budget, self.scaling)
            score = study.score_budget(plan, self.outcomes)
            self.assertEqual(len(score["subsets"]), comb(8, budget))
            self.assertEqual(len(plan.control_indices["uniform"]), comb(8, budget))
            row = score["subsets"][0]
            self.assertEqual(row, study.score_selection(self.menu, reversed(row["selection"]),
                                                       self.outcomes, self.scaling))
            self.assertAlmostEqual(score["hindsight"]["loss_km"],
                                   min(item["weights"]["equal"]["loss_km"] for item in score["subsets"]))
        with self.assertRaises(ValueError):
            study.score_selection(self.menu, ["9ab", "9ab"], self.outcomes, self.scaling)
        with self.assertRaises(ValueError):
            study.score_selection(self.menu, ["unknown ID", "9ab"], self.outcomes, self.scaling)

    def test_direction_uses_unequal_population_masses(self):
        results = study.score_selection(self.menu, ["9ab", "%", "Z"], self.outcomes, self.scaling)
        weights = results["weights"]["direction"]["weights"]
        self.assertAlmostEqual(weights["9ab"], 5 / 16)
        self.assertAlmostEqual(weights["%"], 5 / 16)
        self.assertAlmostEqual(weights["Z"], 3 / 8)

    def test_weight_fallback_flags_infeasible_margins(self):
        # Population direction and wind margins disagree on these two opposing
        # cells even though each marginal is individually feasible.
        opposing = study.score_selection(self.menu, ["%", "Q"], self.outcomes, self.scaling)["weights"]
        self.assertTrue(opposing["direction"]["feasible"])
        self.assertTrue(opposing["wind"]["feasible"])
        self.assertFalse(opposing["joint"]["feasible"])
        self.assertEqual(opposing["joint"]["applied_weight"], "direction")
        self.assertEqual(opposing["joint"]["weights"], opposing["direction"]["weights"])
        one_stratum = study.score_selection(self.menu, ["...", "?"], self.outcomes, self.scaling)["weights"]
        for weight in ("direction", "wind", "joint"):
            self.assertFalse(one_stratum[weight]["feasible"])
            self.assertEqual(one_stratum[weight]["applied_weight"], "equal")

    def test_projection_can_land_on_nonnegative_boundary(self):
        # Unconstrained projection is (-1/8, 1/4, 1/4, 5/8). For these
        # constraints the closest nonnegative point puts zero on the first cell.
        matrix = np.array([[1, 1, 0, 0], [0, 0, 1, 1], [1, 0, 1, 0], [0, 1, 0, 1]], dtype=float)
        weights = study._project_uniform(matrix, np.array([1 / 8, 7 / 8, 1 / 8, 7 / 8]))
        np.testing.assert_allclose(weights, [0, 1 / 8, 1 / 8, 3 / 4], atol=study.TOLERANCE)

    def test_voronoi_splits_tied_mass(self):
        menu = study.Menu("geometry", "boundary", (candidate("a", 90, "steady", 0),
                                                  candidate("b", 90, "steady", 2),
                                                  candidate("c", 90, "steady", 1),
                                                  candidate("d", 90, "steady", 4)))
        score = study.score_selection(menu, ["a", "b"], dict.fromkeys("abcd", 0), study.fit_feature_scaling([menu]))
        self.assertEqual(score["weights"]["geometry"]["weights"], {"a": 0.375, "b": 0.625})

    def test_outcomes_cannot_change_preplanned_controls(self):
        plan = study.plan_budget(self.menu, 3, self.scaling)
        original = asdict(plan)
        before = study.score_budget(plan, self.outcomes)
        permutation = dict(zip(self.outcomes, reversed(tuple(self.outcomes.values())), strict=True))
        after = study.score_budget(plan, permutation)
        self.assertEqual(asdict(plan), original)
        self.assertNotEqual(before["controls"], after["controls"])
        for first, second in zip(before["subsets"], after["subsets"], strict=True):
            self.assertEqual(first["selection"], second["selection"])
            for key in study.WEIGHTS:
                self.assertEqual(first["weights"][key]["weights"], second["weights"][key]["weights"])
                self.assertEqual(first["weights"][key]["applied_weight"], second["weights"][key]["applied_weight"])
                self.assertEqual(first["weights"][key]["feasible"], second["weights"][key]["feasible"])

    def test_issue_time_loader_works_without_outcomes_or_structured_ids(self):
        ids = ["e45f/opaque", "c 03#"]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "inputs" / "panel"
            folder.mkdir(parents=True)
            json_sources = {
                "menu": {"case_id": "panel", "boundary_id": "boundary", "candidates": [
                    {"candidate_id": ids[0], "initial_bearing_deg": 90, "wind": "steady"},
                    {"candidate_id": ids[1], "initial_bearing_deg": 270, "wind": "gusts"},
                ]},
                "geometry": {
                    "steady": {"regions": [{"region_id": ids[0], "radius_km": 3}]},
                    "gusts": {"regions": [{"region_id": ids[1], "radius_km": 4}]},
                },
                "clearance": [{"candidate_id": ids[0], "signed_clearance_km": -2},
                              {"candidate_id": ids[1], "signed_clearance_km": 9}],
            }
            for name, value in json_sources.items():
                (folder / f"{name}.json").write_text(json.dumps(value))
            menu = study.load_menu(root, "panel")
            plan = study.plan_budget(menu, 2, study.fit_feature_scaling([menu]))
            self.assertEqual(plan.subsets[0].selection, tuple(sorted(ids)))
            self.assertEqual({row.heading_deg for row in menu.candidates}, {90, 270})
            self.assertEqual({row.radius_km for row in menu.candidates}, {3, 4})
            with self.assertRaises(FileNotFoundError):
                study.load_outcomes(root, menu)

    def test_archived_triplets_and_protocol_reproduce(self):
        if not (study.TRIPLETS / "live_analyst_results.json").is_file():
            self.skipTest("Published development archive is absent")
        with TemporaryDirectory() as tmp:
            protocol, results = study.freeze_development(tmp)
            self.assertEqual((protocol, results), study.freeze_development(tmp))
        triplets = results["triplet_reproduction"]
        selective = triplets["archived_live_analyst_triplets"]["selective_astra"]
        self.assertAlmostEqual(1000 * selective["equal"]["mean_loss_km"], 96.95, places=2)
        self.assertAlmostEqual(1000 * selective["direction"]["mean_loss_km"], 15.14, places=2)
        reference = triplets["exact_uniform_most_direction_balanced_triplets"]["direction"]
        self.assertEqual(reference["subsets_per_case"], 48)
        self.assertAlmostEqual(1000 * reference["mean_loss_km"], 12.21, places=2)
        self.assertEqual(set(protocol["comparators"]), {"2", "3", "4", "5", "6"})
        for budget, comparator in protocol["comparators"].items():
            self.assertEqual(comparator["selector"], "direction_balanced")
            self.assertEqual(comparator["weight"], "direction" if int(budget) % 2 else "equal")


if __name__ == "__main__":
    unittest.main()
