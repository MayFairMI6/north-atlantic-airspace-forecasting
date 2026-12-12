"""PROCEDURAL. Verify scoring, assignment, case isolation and issue-time controls with tiny fixtures."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forecast_agents import intent_evaluation as ev


def fixture():
    start = {"lon_deg": -30., "lat_deg": 0.}
    fix = {"ident": "EAST", "lat_deg": 0., "lon_deg": -28.}
    issues, forecasts, targets = {}, {}, {}
    for variant in ev.VARIANTS:
        sid = "track-" + variant
        row = {"scenario_id": sid, "profile_id": "profile", "boundary_id": "site", "aircraft_id": "A1",
               "variant": variant, "weather_id": "steady", "issue_s": 1500, "target_s": 2100}
        issues[sid] = {**row, "reports": [start], "filed_route": [fix], "next_filed_waypoint_ident_at_issue": "EAST"}
        endpoint = {"lon_deg": -28.9, "lat_deg": 0.}
        targets[sid] = {**row, "issue_position": start, "next_filed_waypoint_at_issue": fix,
                        "target_position": endpoint}
        for method, info in product(ev.METHODS, ev.INFORMATION):
            used = variant != "filed" and info == "visible_clearance"
            forecasts[(sid, method, info)] = {**row, "method": method, "information": info,
                "status": "ok", "lat_deg": 0., "lon_deg": -28.9 if used else -29.,
                "clearance_available_s": 1500 if used else None, "clearance_used": used}
    return issues, forecasts, targets


class IntentEvaluationTests(unittest.TestCase):
    def test_axes_metres_and_right_positive(self):
        r = {"lon_deg": 0., "lat_deg": 0.}
        north = ev.score_endpoint(r, {**r, "lat_deg": 1.}, 0.)
        east = ev.score_endpoint(r, {**r, "lon_deg": 1.}, 0.)
        self.assertAlmostEqual(north["horizontal_m"], 110574.388558, places=5)
        self.assertAlmostEqual(east["cross_m"], 111319.490793, places=5)
        self.assertAlmostEqual(north["along_m"], north["horizontal_m"])
        self.assertAlmostEqual(east["along_m"], 0.)
        west = ev.score_endpoint(r, {**r, "lon_deg": -1.}, 0.)
        self.assertLess(west["cross_m"], 0)
        self.assertEqual(west["absolute_cross_m"], -west["cross_m"])

    def test_visibility_and_exact_aliases(self):
        issues, forecasts, _ = fixture()
        ev.check_forecasts(issues, forecasts)
        mutations = [
            (("track-direct", ev.METHODS[0], "withheld_clearance"), "clearance_available_s", 1800),
            (("track-filed", ev.METHODS[0], "visible_clearance"), "lon_deg", -29.0001),
            (("track-vector_rejoin", ev.METHODS[0], "track_only"), "lon_deg", -29.01),
            (("track-vector_rejoin", ev.METHODS[0], "visible_clearance"), "clearance_used", False),
        ]
        for key, field, value in mutations:
            changed = deepcopy(forecasts)
            changed[key][field] = value
            with self.subTest(field=field, key=key), self.assertRaises(ValueError):
                ev.check_forecasts(issues, changed)

    def test_freeze_failure_prevents_target_access(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(ev, "verify_freeze", side_effect=ValueError("freeze error")), patch.object(ev, "rows") as read:
                with self.assertRaisesRegex(ValueError, "freeze error"):
                    ev.evaluate(Path(directory))
                read.assert_not_called()

    def test_second_seal_failure_prevents_outcome_access(self):
        issues, forecasts, _ = fixture()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(ev, "verify_freeze", side_effect=[(issues, forecasts), ValueError("flyby seal")]):
                with patch.object(ev, "released_targets") as read:
                    with self.assertRaisesRegex(ValueError, "flyby seal"):
                        ev.evaluate(Path(directory))
                    read.assert_not_called()

    def test_version_interaction_uses_paired_absolute_losses(self):
        issues, forecasts, targets = fixture()
        before, _, _ = ev.geometry_and_scores(issues, forecasts, targets)
        changed = deepcopy(forecasts)
        changed["track-direct", ev.METHODS[0], "filed_intent"]["lon_deg"] = -28.9
        after, _, _ = ev.geometry_and_scores(issues, changed, targets)
        contrast = ev.changed_disclosure_effect(issues, before, after)
        d = contrast["direct"][ev.METHODS[0]]["horizontal_m"]
        self.assertAlmostEqual(d["mean_delta"], 11131.9490793, places=5)
        self.assertEqual(contrast["filed"][ev.METHODS[0]]["horizontal_m"]["mean_delta"], 0.)

    def test_targets_are_matched_and_never_modify_frozen_forecasts(self):
        issues, forecasts, targets = fixture()
        original = deepcopy(forecasts)
        scores, _, _ = ev.geometry_and_scores(issues, forecasts, targets)
        self.assertEqual(scores["track-direct", ev.METHODS[0], "visible_clearance"]["horizontal_m"], 0)
        mutated = deepcopy(targets)
        mutated["track-vector_rejoin"]["target_position"]["lat_deg"] = 2.
        revised, _, _ = ev.geometry_and_scores(issues, forecasts, mutated)
        self.assertEqual(forecasts, original)
        for key in scores:
            if key[0] == "track-vector_rejoin":
                self.assertNotEqual(scores[key], revised[key])
            else:
                self.assertEqual(scores[key], revised[key])
        mutated["track-filed"]["variant"] = "direct"
        with self.assertRaisesRegex(ValueError, "descriptor"):
            ev.geometry_and_scores(issues, forecasts, mutated)

    def test_paired_contrast_intervals_and_failed_assignment(self):
        issues, forecasts, targets = fixture()
        del targets["track-vector_rejoin"]
        scores, axes, failures = ev.geometry_and_scores(issues, forecasts, targets)
        self.assertEqual(failures, {"track-vector_rejoin": "target missing"})
        summary = ev.analyses(issues, scores, axes)
        for variant, expected in (("direct", -11131.9490793), ("filed", 0.)):
            pair = summary[variant][ev.METHODS[0]]["comparisons"]["visible_clearance_minus_filed_intent"]
            self.assertEqual(pair["paired"], 1)
            for value in [pair["horizontal_m"]["mean_delta"], *pair["horizontal_m"]["percentile_95"]]:
                self.assertAlmostEqual(value, expected, places=5)
        failed = summary["vector_rejoin"][ev.METHODS[0]]["comparisons"]["visible_clearance_minus_filed_intent"]
        self.assertEqual(failed, {"assigned": 1, "paired": 0, "unpaired": 1})

    def test_independent_recalculation_respects_partial_forecast_pairs(self):
        issues, forecasts, targets = fixture()
        forecasts["track-filed", ev.METHODS[0], "filed_intent"]["status"] = "unable to forecast"
        scores, axes, _ = ev.geometry_and_scores(issues, forecasts, targets)
        summary = ev.analyses(issues, scores, axes)
        audit = ev.independent_check(issues, targets, forecasts, scores, summary)
        self.assertLess(audit["max_mean_delta_discrepancy_m"], 1e-5)
        self.assertLess(audit["max_signed_component_discrepancy_m"], 1e-5)
        self.assertEqual(audit["worked_example_first_lexical_direct_flow"]["scenario_id"], "track-direct")
        self.assertEqual(summary["filed"][ev.METHODS[0]]["comparisons"]["visible_clearance_minus_filed_intent"]["unpaired"], 1)

    def test_bootstrap_keeps_whole_profiles_and_boundary_counts(self):
        rows = {f"{site}{profile}{wind}{ac}": {"boundary_id": site, "profile_id": profile}
                for site, profile, wind, ac in product(("a", "b"), ("1", "2", "3"), range(2), range(4))}
        clusters, index = ev.cluster_plan(rows)
        labels = np.array([site for site, _ in clusters])
        self.assertEqual(index.shape, (4000, 6))
        self.assertTrue(np.all(labels[index[:, :3]] == "a"))
        self.assertTrue(np.all(labels[index[:, 3:]] == "b"))
        self.assertTrue(np.array_equal(index, ev.cluster_plan(rows)[1]))


if __name__ == "__main__":
    unittest.main()
