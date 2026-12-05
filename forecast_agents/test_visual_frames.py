"""PROCEDURAL: verify the isolated views and answer geometry of the replay."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from . import visual_frames as vf
from .visual_frames_stage1 import case_answers


def _case():
    frames = [vf.frame(f"F{number}", time_s, [vf.aircraft_position("E1", east, -60)])
              for number, (time_s, east) in enumerate(((960, -85), (1080, -60), (1200, -35)), 1)]
    regions = [vf.region(method, "E1", east, -66, 24, east_radius_km=22, label=label)
               for (method, label), east in zip(vf.METHOD_LABELS.items(), (8, 32, 12), strict=True)]
    return vf.public_case("V01", "gander_shanwick", 1200, 1500, frames, regions, "E1")


class VisualFramesTest(unittest.TestCase):
    def test_public_view_hides_future_and_earlier_frames(self):
        case = _case()
        case["private_target"] = "poison"
        case["frames"][0]["aircraft"][0]["hidden_truth"] = "poison"
        case["regions"][0]["hidden_truth"] = "poison"
        self.assertNotIn("poison", str(vf.visible_frame(case, "F3")))
        readout = vf.numeric_readout(case)
        self.assertEqual([item["clock_s"] for item in readout], [960, 1080, 1200])
        self.assertEqual([len(item["regions"]) for item in readout], [0, 0, 3])
        self.assertNotIn("target_s", str(readout))
        self.assertNotIn("camera_km", str(readout))
        self.assertNotIn("poison", str(readout))
        self.assertNotIn("F1", str(vf.numeric_readout(case, ["F3"])))
        source = _case()
        with self.assertRaises(ValueError):
            vf.public_case(source["case_id"], source["boundary_id"], 1080, 1500, source["frames"], source["regions"], "E1")
        with self.assertRaises(ValueError):
            vf.frame("F3", 1200.5, source["frames"][-1]["aircraft"])

    def test_exact_geometry_and_across_condition_keys(self):
        case = _case()
        expected = case_answers(case)
        for condition, motion, clocks in (("single_frame", "indeterminate", [1200]),
                                          ("ordered_frames", "toward", [960, 1080, 1200]),
                                          ("numeric", "toward", [960, 1080, 1200])):
            with self.subTest(condition=condition):
                answers = expected[condition]
                self.assertEqual(answers["motion"], motion)
                self.assertEqual(answers["boundary_side"], "west")
                self.assertEqual(list(answers["forecast_intersections"].values()), [True, False, True])
                self.assertEqual(answers["supporting_timestamps_s"], clocks)
                self.assertEqual(answers["future_turn"], "not_identifiable")
        self.assertEqual(vf.boundary_motion([1.2, 5, 9]), "away")
        self.assertEqual(vf.boundary_motion([10, 10.7, 10.2]), "unchanged")
        self.assertEqual(vf.boundary_motion([-5, -2, 4]), "indeterminate")
        self.assertTrue(vf.intersects_boundary(vf.region("x", "E1", 22, 0, 24, east_radius_km=22)))
        self.assertFalse(vf.intersects_boundary(vf.region("x", "E1", 23, 0, 24, east_radius_km=22)))

    def test_same_issue_png_despite_changes_to_inaccessible_history(self):
        from .visual_frames_render import render_frame

        original = _case()
        modified = deepcopy(original)
        modified["frames"][0]["aircraft"][0]["east_km"] = 200
        modified["frames"][1]["aircraft"][0]["north_km"] = 100
        modified["target_s"] += 60
        with TemporaryDirectory() as temp:
            first = render_frame(original, "F3", Path(temp) / "first.png")
            second = render_frame(modified, "F3", Path(temp) / "second.png")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            earlier = render_frame(original, "F1", Path(temp) / "prior.png")
            self.assertNotEqual(first.read_bytes(), earlier.read_bytes())


if __name__ == "__main__":
    unittest.main()
