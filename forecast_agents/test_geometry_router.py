"""PROCEDURAL. Exercise issue-image routing, proof of evidence, and receipt replay offline."""

from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from . import geometry_router as router
from .visual_sdk_test import FakeSDK, message


class PolicyTests(unittest.TestCase):
    def test_ambiguous_boundary_is_inclusive_on_both_sides(self):
        threshold = router.geometry.AMBIGUOUS_PX
        for signed in (-threshold, 0, threshold):
            result = router.route_decision(signed_clearance_km=signed, pixels_per_km=1,
                                           luna_intersects=signed <= 0, astra_intersects=signed <= 0)
            self.assertEqual(result["escalation_reasons"], ["pixel_ambiguity"])
            self.assertEqual(result["visual_status"], "confirmed_astra")
            self.assertEqual(result["verified_intersects"], signed <= 0)

    def test_disagreement_escalates_at_any_distance_and_is_never_authoritative(self):
        result = router.route_decision(signed_clearance_km=25, pixels_per_km=3,
                                       luna_intersects=True, astra_intersects=True)
        self.assertEqual(result["escalation_reasons"], ["luna_disagrees_with_geometry"])
        self.assertEqual(result["visual_abstention_reason"], "astra_disagrees_with_geometry")
        self.assertIsNone(result["visual_intersects"])
        self.assertFalse(result["verified_intersects"])

    def test_both_reasons_preserve_original_evidence(self):
        result = router.route_decision(signed_clearance_km=-0.2, pixels_per_km=3,
                                       luna_intersects=False, astra_intersects=True)
        self.assertEqual(result["escalation_reasons"], ["pixel_ambiguity", "luna_disagrees_with_geometry"])
        self.assertEqual(result["visual_status"], "confirmed_astra")
        self.assertTrue(result["verified_intersects"])

    def test_abstention_alone_does_not_trigger_a_second_read(self):
        result = router.route_decision(signed_clearance_km=11, pixels_per_km=3, luna_intersects=None)
        self.assertFalse(result["escalate"])
        self.assertFalse(result["verified_intersects"])
        self.assertEqual(result["visual_status"], "abstained")
        self.assertEqual(result["visual_abstention_reason"], "luna_unavailable_or_uncertain")

    def test_ambiguous_malformed_inputs_raise(self):
        for invalid in ({"signed_clearance_km": float("nan")}, {"pixels_per_km": 0}, {"luna_intersects": "false"}):
            inputs = {"signed_clearance_km": 1, "pixels_per_km": 3, "luna_intersects": False, **invalid}
            with self.assertRaises(ValueError):
                router.route_decision(**inputs)
        with self.assertRaisesRegex(ValueError, "requires escalation"):
            router.route_decision(signed_clearance_km=10, pixels_per_km=3, luna_intersects=False, astra_intersects=False)


class RoutedTurnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = router.geometry.OUT
        cls.case_file = cls.archive / "cases.json"
        cls.cases = json.loads(cls.case_file.read_bytes())
        cls.near = cls.fixture("C06")
        cls.far = cls.fixture("C02")

    @classmethod
    def fixture(cls, case_id):
        return router.load_issue_evidence(cls.case_file, cls.archive / "frames" / f"{case_id}.png",
                                          case_id=case_id, manifest=cls.archive / "protocol.json")

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_ambiguous_route_uses_independent_stages_on_identical_image_and_replays(self):
        sdk = FakeSDK(self.root / "api", [("completed", [message({"judgment": "intersects"})])] * 2)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "geometry-offline-sentinel"}):
            result = router.run_route(self.near, sdk)
        self.assertEqual(result["final"]["visual_status"], "confirmed_astra")
        self.assertTrue(result["final"]["verified_intersects"])
        self.assertEqual([request["model"] for request in sdk.requests],
                         ["gpt-6-luna", "gpt-6.2-astra"])
        luna, astra = sdk.requests
        for field in ("input", "instructions"):
            self.assertEqual(luna[field], astra[field])
        for request in sdk.requests:
            self.assertEqual(len(request["input"][0]["content"]), 2)
            self.assertFalse(request.get("tools"))
            self.assertFalse(request.get("previous_response_id"))
        self.assertEqual(result["provider_usage"]["this_invocation"]["provider_calls"], 2)
        self.assertIsNotNone(result["luna"]["sdk_receipt_sha256"])
        serialized = json.dumps(result)
        self.assertNotIn("geometry-offline-sentinel", serialized)
        self.assertNotIn("data:image/png;base64,", serialized)

        cache = router._CacheOnlySDK(sdk.receipt_dir)
        with patch.object(cache, "_http_client", side_effect=AssertionError("network dispatch")):
            replayed = router.run_route(self.near, cache, cache_only=True)
        self.assertEqual(replayed["final"], result["final"])
        self.assertTrue(replayed["luna"]["cache_hit"])
        self.assertTrue(replayed["astra"]["cache_hit"])
        self.assertEqual(replayed["provider_usage"]["this_invocation"]["provider_calls"], 0)

    def test_clear_separation_reads_only_luna(self):
        sdk = FakeSDK(self.root / "api", [("completed", [message({"judgment": "separate"})])])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "geometry-offline-sentinel"}):
            result = router.run_route(self.far, sdk)
        self.assertFalse(result["final"]["escalate"])
        self.assertEqual(result["final"]["visual_status"], "confirmed_luna")
        self.assertEqual(result["astra"]["status"], "not_requested")
        self.assertEqual(len(sdk.requests), 1)

    def test_clear_disagreement_reaches_astra_and_correct_geometry_survives(self):
        sdk = FakeSDK(self.root / "api", [
            ("completed", [message({"judgment": "intersects"})]),
            ("completed", [message({"judgment": "separate"})]),
        ])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "geometry-offline-sentinel"}):
            result = router.run_route(self.far, sdk)
        self.assertEqual(result["final"]["escalation_reasons"], ["luna_disagrees_with_geometry"])
        self.assertEqual(result["final"]["visual_status"], "confirmed_astra")
        self.assertTrue(result["luna"]["intersects"])
        self.assertFalse(result["final"]["verified_intersects"])

    def test_uncertainty_and_incomplete_response_abstain(self):
        sdk = FakeSDK(self.root / "api", [
            ("completed", [message({"judgment": "uncertain"})]),
            ("incomplete", []),
        ])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "geometry-offline-sentinel"}):
            result = router.run_route(self.near, sdk)
        self.assertEqual(result["luna"]["reason"], "model_uncertain")
        self.assertEqual(result["astra"]["reason"], "response_unavailable")
        self.assertEqual(result["final"]["visual_status"], "abstained")
        self.assertTrue(result["final"]["verified_intersects"])

    def test_cache_miss_preserves_verified_geometry_without_dispatch(self):
        sdk = FakeSDK(self.root / "api", [])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "geometry-offline-sentinel"}):
            result = router.run_route(self.near, sdk, cache_only=True)
        self.assertEqual(result["luna"]["reason"], "cache_miss")
        self.assertEqual(result["astra"]["reason"], "cache_miss")
        self.assertEqual(sdk.requests, [])
        self.assertTrue(result["final"]["verified_intersects"])
        self.assertEqual(result["provider_usage"]["this_invocation"]["provider_calls"], 0)

    def test_unknown_provider_model_and_invalid_payload_abstain(self):
        sdk = router._CacheOnlySDK(self.root / "api")
        receipt = {"status": "completed", "cache_hit": True, "provider_calls": [
            {"status": "completed", "model": "unregistered-reader"},
        ], "output": {"judgment": "separate"}}
        with patch.object(sdk, "run", return_value=receipt):
            result = router.run_route(self.far, sdk, cache_only=True)
        self.assertEqual(result["luna"]["reason"], "provider_model_unverified")
        self.assertFalse(result["final"]["verified_intersects"])

        receipt["provider_calls"][0]["model"] = "gpt-6-luna"
        receipt["output"]["judgment"] = False
        with patch.object(sdk, "run", return_value=receipt):
            result = router.run_route(self.far, sdk, cache_only=True)
        self.assertEqual(result["luna"]["reason"], "response_invalid")
        self.assertIsNone(result["final"]["visual_intersects"])

    def test_issue_png_and_case_must_match_and_future_frames_are_rejected(self):
        wrong_image = self.archive / "frames" / "C02.png"
        with self.assertRaisesRegex(ValueError, "does not bind"):
            router.load_issue_evidence(self.case_file, wrong_image, case_id="C06",
                                       manifest=self.archive / "protocol.json")
        case = deepcopy(self.cases["C06"])
        case_json = self.root / "case.json"
        case_json.write_text(json.dumps(case))
        issue_png = self.root / "canonical.png"
        router.renderer.render_frame(case, "C06", issue_png)
        evidence = router.load_issue_evidence(case_json, issue_png)
        self.assertEqual(evidence.metadata["image_binding"]["method"], "matched_canonical_issue_render")
        with self.assertRaisesRegex(ValueError, "differs from the canonical issue-only render"):
            router.load_issue_evidence(case_json, wrong_image)

        case["frames"].append({**case["frames"][-1], "clock_s": case["issue_s"] + 1, "frame_id": "future"})
        case_json.write_text(json.dumps(case))
        with self.assertRaisesRegex(ValueError, "through issue time"):
            router.load_issue_evidence(case_json, issue_png)

    def test_direct_issue_png_passes_only_canonical_bytes_to_the_readers(self):
        source = self.root / "canonical.png"
        router.renderer.render_frame(self.cases["C06"], "C06", source)
        annotated = self.root / "with-ancillary-data.png"
        metadata = PngInfo()
        metadata.add_text("comment", "irrelevant future evidence")
        with Image.open(source) as image:
            image.save(annotated, pnginfo=metadata)

        evidence = router.load_issue_evidence(self.case_file, annotated, case_id="C06")
        self.assertEqual(evidence.png, source.read_bytes())
        self.assertNotEqual(evidence.metadata["source_image_sha256"], evidence.metadata["image_sha256"])

    def test_noncanonical_raster_dimensions_are_rejected(self):
        image = self.root / "wrong.png"
        Image.new("RGB", (512, 512)).save(image)
        with self.assertRaisesRegex(ValueError, "still PNG"):
            router.load_issue_evidence(self.case_file, image, case_id="C06")


if __name__ == "__main__":
    unittest.main()
