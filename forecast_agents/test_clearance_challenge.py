"""PROCEDURAL. Verify geometry invariants and the clearance challenge replay controls."""

from collections import Counter
from copy import deepcopy
from math import cos, radians
import unittest
from unittest.mock import patch

import numpy as np
from pydantic import ValidationError

from . import clearance_challenge as challenge
from . import clearance_challenge_run as runner
from . import map_reading as records
from . import visual_frames as frames


class GeometryTests(unittest.TestCase):
    def test_closed_region_gap_overlap_tangency_and_center(self):
        for x, expected in ((12.2, 2.0), (8.2, -2.0), (10.2, 0.0), (0, -10.2)):
            region = frames.region("flow", "NAT0", x, 4, 12, east_radius_km=10.2)
            self.assertEqual(challenge.signed_clearance(region, 0), expected)
            self.assertEqual(challenge.independently_intersects(region, 0, frames.CAMERA_KM), expected <= 0)
            self.assertEqual(frames.intersects_boundary(region), expected <= 0)

    def test_reflection_and_coordinate_translation(self):
        for x in (-21.125, -19.5, 19.5, 21.125):
            region = frames.region("flow", "NAT0", x, 4, 20)
            reflected = {**region, "center_east_km": -x}
            translated = {**region, "center_east_km": x + 63.125, "center_north_km": 9}
            self.assertEqual(challenge.signed_clearance(region, 0), challenge.signed_clearance(reflected, 0))
            self.assertEqual(challenge.signed_clearance(region, 0), challenge.signed_clearance(translated, 63.125))
            self.assertEqual(challenge.independently_intersects(region, 0, frames.CAMERA_KM),
                             challenge.independently_intersects(translated, 63.125, (-156.875, 283.125, -130, 140)))

    def test_region_projection_uses_report_latitude(self):
        for boundary, source in frames.BOUNDARIES.items():
            reference = source["boundary_lat_deg"]
            for latitude in (reference - 6, reference, reference + 6):
                radius = 20
                region = frames.projected_region(boundary, "flow", "NAT0",
                                                 (latitude, source["boundary_lon_deg"]), (2, 0), radius)
                scale = cos(radians(reference)) / cos(radians(latitude))
                self.assertAlmostEqual(region["east_radius_km"], radius * scale, places=5)
                self.assertAlmostEqual(region["center_east_km"], 2 * scale, places=5)
                self.assertEqual(region["radius_km"], radius)

    def test_band_threshold_depends_on_physical_strokes_and_raster(self):
        self.assertAlmostEqual(challenge.horizontal_scale(frames.CAMERA_KM), 3.4116622)
        boundary = challenge.AMBIGUOUS_PX
        self.assertEqual(challenge.clearance_band(boundary), "ambiguous")
        self.assertEqual(challenge.clearance_band(-(boundary + .001)), "near")
        self.assertEqual(challenge.clearance_band(challenge.NEAR_PX), "near")
        self.assertEqual(challenge.clearance_band(challenge.NEAR_PX + .001), "far")

    def test_future_positions_can_be_removed_or_poisoned(self):
        fitted, _, _ = challenge.source._frozen_model()
        with np.load(challenge.ARCHIVE) as archive:
            clocks = archive["time_s"]
            states = archive["states_lat_lon_fl"][[0, 17], :, :2]
        issue = 1080
        poisoned = states.copy()
        poisoned[:, clocks > issue] = np.nan
        config = challenge.source._protocol()
        baseline = challenge._recommendations(fitted, clocks, states, issue, config)
        changed = challenge._recommendations(fitted, clocks, poisoned, issue, config)
        trimmed = challenge._recommendations(fitted, clocks[clocks <= issue], states[:, clocks <= issue], issue, config)
        for expected, result, short in zip(baseline, changed, trimmed, strict=True):
            np.testing.assert_array_equal(expected, result)
            np.testing.assert_array_equal(expected, short)


class TrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol, cls.keys = runner.load_protocol(challenge.OUT)
        cls.cases = records.read(challenge.OUT / "cases.json")

    def test_all_precommitted_strata_have_one_unique_simulation_run(self):
        keys = self.keys
        strata = Counter((row["boundary_id"], row["center_side"], row["truth"], row["band"]) for row in keys.values())
        self.assertEqual(len(strata), 24)
        self.assertEqual(set(strata.values()), {1})
        self.assertEqual(len({row["run"] for row in keys.values()}), len(keys))
        for ids in self.protocol["groups"].values():
            self.assertEqual(Counter(keys[case]["truth"] for case in ids), {"intersects": 3, "separate": 3})
        for frame_id, case in self.cases.items():
            view = frames.visible_frame(case, frame_id)
            region, = view["regions"]
            self.assertEqual(len(case["frames"]), 1)
            self.assertEqual(view["clock_s"], case["issue_s"])
            self.assertEqual(challenge.independently_intersects(region, 0, case["camera_km"]),
                             keys[frame_id]["truth"] == "intersects")

    def test_every_trial_has_a_required_boolean_for_every_image(self):
        for group, frame_ids in self.protocol["groups"].items():
            schema = runner.response_type(group, frame_ids)
            response = dict.fromkeys(frame_ids, True)
            self.assertEqual(schema.model_validate(response).model_dump(), response)
            missing = deepcopy(response)
            missing.pop(frame_ids[0])
            with self.assertRaises(ValidationError):
                schema.model_validate(missing)
            with self.assertRaises(ValidationError):
                schema.model_validate({**response, frame_ids[0]: "false"})
            requests = self.protocol["requests"][group]
            for family in challenge.MODELS:
                map_only = requests[f"{family}_map"]
                with_clearance = requests[f"{family}_clearance"]
                self.assertEqual(map_only["image_files"], with_clearance["image_files"])
                self.assertEqual(map_only["schema"], with_clearance["schema"])
                self.assertEqual(map_only["instructions_sha256"], with_clearance["instructions_sha256"])
                self.assertNotIn(runner.CLEARANCE, map_only["prompt"])
                self.assertTrue(with_clearance["prompt"].startswith(map_only["prompt"] + runner.CLEARANCE))

    def test_offline_replay_recovers_stored_judgments_without_dispatch(self):
        with patch("forecast_agents.visual_sdk.VisualAgentsSDK.run", side_effect=AssertionError("network dispatch")):
            replay = runner.freeze(challenge.OUT)
        self.assertEqual(replay, records.read(challenge.OUT / "frozen_responses.json"))


if __name__ == "__main__":
    unittest.main()
