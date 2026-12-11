"""PROCEDURAL: Exercise the Agents SDK and repository receipts without network use."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx2
from PIL import Image
from pydantic import BaseModel

from forecast_agents.visual_sdk import VisualAdvisor, VisualAgentsSDK, VisualSDKError, VisualTurn


class Choice(BaseModel):
    choice: str


class Advice(BaseModel):
    conclusion: str


def message(text):
    return {"id": "msg_result", "type": "message", "role": "assistant", "status": "completed",
            "content": [{"type": "output_text", "text": json.dumps(text), "annotations": []}]}


def consult():
    return {"id": "fc_001", "call_id": "call_001", "type": "function_call", "name": "read_frames",
            "arguments": json.dumps({"provisional_first": "A", "provisional_second": "B",
                                     "question": "Free-form question that must not reach the advisor"}),
            "status": "completed"}


class FakeSDK(VisualAgentsSDK):
    def __init__(self, receipt_dir, scripted):
        super().__init__(receipt_dir)
        self.scripted = iter(scripted)
        self.requests = []

    def _http_client(self, **kwargs):
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle), **kwargs)

    def handle(self, request):
        incoming = json.loads(request.content)
        self.requests.append(incoming)
        result = next(self.scripted)
        if isinstance(result, Exception):
            raise result
        status, output = result
        return httpx2.Response(200, headers={"x-request-id": f"req_{len(self.requests)}"}, json={
            "id": f"resp_{len(self.requests)}", "object": "response", "status": status,
            "model": incoming["model"], "created_at": 1, "error": None,
            "incomplete_details": {"reason": "max_output_tokens"} if status == "incomplete" else None,
            "output": output, "service_tier": "default", "tools": incoming.get("tools", []),
            "tool_choice": incoming.get("tool_choice", "auto"), "parallel_tool_calls": False,
            "top_p": None, "temperature": None,
            "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                      "input_tokens_details": {"cached_tokens": 10, "cache_write_tokens": 5},
                      "output_tokens_details": {"reasoning_tokens": 7}},
        })


class VisualSDKTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.first = self.root / "frame1.png"
        self.second = self.root / "frame2.png"
        Image.new("RGB", (48, 24), "red").save(self.first)
        Image.new("RGB", (64, 32), "blue").save(self.second)
        self.turn = VisualTurn("visual:test", "Executor", "Use the supplied information.", "Forecast issue A",
                               Choice, "gpt-6-luna", "low", 1600, (self.first, self.second))
        self.advisor = VisualAdvisor("Visual specialist", "read_frames", "Read evidence and advise.",
                                     "Read frames independently.", Advice, "gpt-6.2-astra", "medium", 1000,
                                     "Allowed evidence only.", (self.second,), "What is the ordering?")

    def test_direct_image_result_and_keyless_replay(self):
        sdk = FakeSDK(self.root / "direct", [("completed", [message({"choice": "B"})])])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "offline-sentinel"}):
            result = sdk.run(self.turn)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["output"], {"choice": "B"})
        self.assertEqual(len(sdk.requests), 1)
        item = result["provider_calls"][0]
        self.assertEqual([img["width_px"] for img in item["input_images"]], [48, 64])
        self.assertEqual(item["token_counts"]["reasoning_tokens"], 7)
        self.assertIsNone(item["token_counts"]["image_input_tokens"])
        self.assertEqual(item["cost_nanodollars"], 19_225)
        body = json.dumps(result)
        for absent in ("data:image/png;base64,", "offline-sentinel", "Forecast issue A"):
            self.assertNotIn(absent, body)
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            replayed = sdk.run(self.turn)
        self.assertTrue(replayed["cache_hit"])
        self.assertEqual(replayed["output"], result["output"])
        self.assertEqual(len(sdk.requests), 1)
        with self.assertRaises(VisualSDKError):
            sdk.run(replace(self.turn, image_paths=(self.second, self.first)))

    def test_required_advisor_native_transcript(self):
        sdk = FakeSDK(self.root / "native", [
            ("completed", [consult()]), ("completed", [message({"conclusion": "B then A"})]),
            ("completed", [message({"choice": "B"})]),
        ])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "offline-sentinel"}):
            result = sdk.run(replace(self.turn, advisor=self.advisor, advisor_choice="required"))
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual([item["role"] for item in result["provider_calls"]], ["executor", "advisor", "executor"])
        self.assertEqual([item["image_count"] for item in result["provider_calls"]], [2, 1, 2])
        parsed = result["advisor_calls"][0]
        self.assertEqual(parsed["arguments"]["provisional_first"], "A")
        self.assertEqual(parsed["output"], {"conclusion": "B then A"})
        advisor_wire = json.dumps(sdk.requests[1])
        self.assertIn("What is the ordering?", advisor_wire)
        self.assertNotIn("Free-form question", advisor_wire)
        self.assertNotIn("Forecast issue A", advisor_wire)
        self.assertNotIn("provisional_first", advisor_wire)
        self.assertEqual(sdk.requests[0]["tool_choice"], "required")
        self.assertFalse(sdk.requests[2].get("tools"))
        self.assertIn(parsed["tool_result"], [item.get("output") for item in sdk.requests[2]["input"]])
        self.assertEqual(result["usage"]["by_model"]["gpt-6-luna"]["input_tokens"], 200)
        self.assertEqual(result["usage"]["by_model"]["gpt-6.2-astra"]["reasoning_tokens"], 7)

    def test_optional_advisor_can_be_skipped(self):
        sdk = FakeSDK(self.root / "optional", [("completed", [message({"choice": "A"})])])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "offline-sentinel"}):
            result = sdk.run(replace(self.turn, advisor=self.advisor))
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["advisor_calls"], [])
        self.assertEqual(sdk.requests[0]["tool_choice"], "auto")

    def test_parallel_duplicate_id_dispatches_once(self):
        sdk = FakeSDK(self.root / "parallel", [("completed", [message({"choice": "A"})])] * 2)
        different = replace(self.turn, request_id="visual:independent")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "offline-sentinel"}):
            with ThreadPoolExecutor(max_workers=3) as pool:
                first, second, independent = list(pool.map(sdk.run, (self.turn, self.turn, different)))
        self.assertEqual(sorted([first["cache_hit"], second["cache_hit"]]), [False, True])
        self.assertEqual(independent["status"], "completed")
        self.assertEqual(len(sdk.requests), 2)

    def test_ambiguous_transport_failure_does_not_repeat(self):
        sdk = FakeSDK(self.root / "ambiguous", [httpx2.ReadError("offline fake secret")])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "offline-sentinel"}):
            result = sdk.run(self.turn)
            replay = sdk.run(self.turn)
        self.assertEqual(result["status"], "unresolved")
        self.assertIsNone(result["estimated_cost_usd"])
        self.assertEqual(len(sdk.requests), 1)
        self.assertTrue(replay["cache_hit"])
        self.assertNotIn("offline fake secret", json.dumps(result))

    def test_incomplete_and_invalid_outputs_do_not_repeat(self):
        sdk = FakeSDK(self.root / "terminal", [
            ("incomplete", []), ("completed", [message({"choice": "B", "invalid": "x"})]),
        ])
        with patch.dict(os.environ, {"OPENAI_API_KEY": "offline-sentinel"}):
            capped = sdk.run(self.turn)
            invalid = sdk.run(replace(self.turn, request_id="visual:invalid"))
        self.assertEqual(capped["status"], "incomplete", capped)
        self.assertEqual(capped["provider_calls"][0]["reason"], "max_output_tokens")
        self.assertEqual(invalid["status"], "failed")
        self.assertIsNone(invalid["output"])
        self.assertEqual(len(sdk.requests), 2)


if __name__ == "__main__":
    unittest.main()
