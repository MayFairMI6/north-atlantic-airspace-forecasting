"""PROCEDURAL. Test navigation geometry and issue-time controls without simulated targets."""

from math import radians
import unittest

from . import intent_forecasts as original
from .intent_forecasts_flyby import check_path, flyby_lead_m, navigate, turn_towards


class FlyByNavigationTest(unittest.TestCase):
    def setUp(self):
        origin = original.Position(50.0, -35.0)
        self.track = original.Track((origin.forward(270, 138000), origin.forward(270, 69000), origin))
        entry = origin.forward(90, 20000)
        crossing = entry.forward(90, 38000)
        bend = crossing.forward(270, 12000).forward(0, 22000)
        rejoin = crossing.forward(90, 120000)
        self.fixes = tuple(
            original.Fix(ident, position) for ident, position in
            zip(("IN", "BEND", "CROSS", "RE"), (entry, bend, crossing, rejoin), strict=True)
        )

    def test_turn_lead_matches_radius_at_right_angle(self):
        at_fix = original.Position(0.0, 0.0)
        start = at_fix.forward(270, 50000)
        after_fix = at_fix.forward(0, 100000)
        self.assertAlmostEqual(flyby_lead_m(start, at_fix, after_fix, 1000, 12000), 12000)
        self.assertAlmostEqual(flyby_lead_m(start, at_fix, after_fix, 1000, 200000), 50000)

    def test_straight_reference_is_unchanged(self):
        self.assertEqual(navigate(self.track).endpoint, original.continuation(self.track))

    def test_filed_dogleg_sequences_the_boundary_fix(self):
        path = navigate(self.track, self.fixes)
        check_path(path, self.fixes, self.track, "synthetic dogleg")
        self.assertEqual(path.sequenced_waypoints, ("IN", "BEND", "CROSS"))
        self.assertLessEqual(max(abs(turn_towards(b, a)) for a, b in zip(path.courses_deg, path.courses_deg[1:])),
                             original.TURN_RATE_DEG_S * original.STEP_S + 1e-10)
        self.assertGreater(flyby_lead_m(self.track.origin, self.fixes[0].position, self.fixes[1].position,
                                       1150, 230 / radians(original.TURN_RATE_DEG_S)), 1150)

    def test_compound_vector_applies_rejoin_only_after_its_duration(self):
        path = navigate(self.track, self.fixes[-1:], vector_heading_deg=110)
        vector_only = navigate(self.track, vector_heading_deg=110)
        end_vector = original.VECTOR_DURATION_S // original.STEP_S
        self.assertEqual(path.points[:end_vector + 1], vector_only.points[:end_vector + 1])
        self.assertNotEqual(path.points[end_vector + 1], vector_only.points[end_vector + 1])
        check_path(path, self.fixes[-1:], self.track, "synthetic vector and rejoin")


if __name__ == "__main__":
    unittest.main()
