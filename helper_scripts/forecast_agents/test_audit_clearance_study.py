"""PROCEDURAL. Verify the clearance audit's quantized geometry and scoring rules."""

import unittest

from .audit_clearance_study import exact_sign, geometry_label, panel_interaction


class ClearanceAuditTest(unittest.TestCase):
    def test_exact_tangency_and_subpixel_gaps_from_both_sides(self):
        for center, expected, gap in ((0.4, "intersects", 0), (-0.2, "intersects", 0),
                                      (0.400001, "separate", 0.000001),
                                      (0.399999, "intersects", -0.000001), (0.1, "intersects", -0.3)):
            with self.subTest(center=center):
                result = geometry_label({"center_east_km": center, "east_radius_km": 0.3}, 0.1)
                self.assertEqual(result["value"], expected)
                self.assertEqual(result["clearance_km"], gap)

    def test_reflection_translation_and_east_semiaxis(self):
        region = {"center_east_km": -3.2, "east_radius_km": 1.1, "radius_km": 5}
        source = geometry_label(region, -2)
        reflected = geometry_label({**region, "center_east_km": -0.8}, -2)
        translated = geometry_label({**region, "center_east_km": 7.8}, 9)
        self.assertEqual(source, translated)
        self.assertEqual(source, {**reflected, "side": "west"})
        self.assertEqual(source["value"], "separate")
        wider = geometry_label({**region, "east_radius_km": 1.3}, -2)
        self.assertEqual(wider["value"], "intersects")

    def test_score_direction_and_non_tie_reference_set(self):
        result = exact_sign([0, 0.000000001, -2, -1, -0.5])
        self.assertEqual(result["negative_profiles"], 3)
        self.assertEqual(result["tied_profiles"], 2)
        self.assertEqual(result["two_sided_exact_sign_p"], 0.25)
        self.assertEqual(panel_interaction({
            "flow_cell_horizontal_error_km": {
                "straight_short": 10, "straight_long": 12, "turn_short": 14, "turn_long": 19,
            },
            "straight_long_minus_short_km": 2,
            "turn_long_minus_short_km": 5,
            "signed_flow_gap_turn_interaction_km": 3,
        }), 3)


if __name__ == "__main__":
    unittest.main()
