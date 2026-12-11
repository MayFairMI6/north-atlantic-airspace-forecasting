"""PROCEDURAL: Offline checks for request accounting and interruption handling."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forecast_agents import transport


FIXTURE_KEY = "sk-proj-" + "x" * 30
FIXTURE_ORG = "org-transport-test"
BODY = {"model": transport.MODEL, "input": "Forecast from positions α and β.",
        "max_output_tokens": 256}
RESULT = {"status": "incomplete", "output": [], "usage": {
    "input_tokens": 500,
    "input_tokens_details": {"cached_tokens": 50, "cache_write_tokens": 100},
    "output_tokens": 256,
    "output_tokens_details": {"reasoning_tokens": 220},
    "total_tokens": 756,
}}


class TransportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.run_dir = Path(folder.name)
        self.transport = transport.Transport(self.run_dir)
        credentials = patch.dict("os.environ", {"OPENAI_API_KEY": FIXTURE_KEY,
                                                 "OPENAI_ORG_ID": FIXTURE_ORG})
        credentials.start()
        self.addCleanup(credentials.stop)

    def ledger(self):
        return json.loads(self.transport.ledger_path.read_text(encoding="utf-8"))

    def test_incomplete_response_is_accounted_and_can_be_replayed(self):
        result = {**RESULT, "authorization": FIXTURE_KEY, "other": FIXTURE_ORG}
        with patch.object(transport, "_post", return_value=(200, "req_test", result)) as post:
            first = self.transport.request("forecaster", BODY)
            reloaded = transport.Transport(self.run_dir)
            self.assertEqual(reloaded.request("forecaster", BODY), first)
            post.assert_called_once()
            payload, _, _, client_id = post.call_args.args
        ledger = self.ledger()
        self.assertEqual(first["status"], "incomplete")
        self.assertEqual(first["usage"], RESULT["usage"])
        self.assertEqual(ledger["calls"], 1)
        self.assertEqual(ledger["estimated_cost_usd"], 0.000176)
        self.assertEqual(ledger["reserved_usd"], 0)
        self.assertEqual(ledger["reasoning_tokens"], 220)
        attempt, = ledger["attempts"]
        self.assertEqual(attempt["request_id"], "req_test")
        self.assertEqual(attempt["client_request_id"], client_id)
        self.assertEqual(attempt["request_bytes"], len(payload))
        self.assertEqual(attempt["input_token_bound"], len(payload) + transport.INPUT_TOKEN_MARGIN)
        self.assertFalse(json.loads(payload)["store"])
        self.assertEqual(json.loads(payload)["service_tier"], "default")
        trace = self.transport.ledger_path.read_text(encoding="utf-8")
        self.assertNotIn(FIXTURE_KEY, trace)
        self.assertNotIn(FIXTURE_ORG, trace)

    def test_missing_usage_reserves_possible_charge_and_stops(self):
        with patch.object(transport, "_post", return_value=(429, "req_test", {"usage": None})) as post:
            with self.assertRaisesRegex(transport.TransportError, "HTTP 429"):
                self.transport.request("forecaster", BODY)
            with self.assertRaisesRegex(transport.TransportError, "previously interrupted or failed"):
                transport.Transport(self.run_dir).request("other role", BODY)
            post.assert_called_once()
        ledger = self.ledger()
        self.assertEqual(ledger["estimated_cost_usd"], 0)
        self.assertEqual(ledger["reserved_usd"], ledger["attempts"][0]["ceiling_usd"])

    def test_interruption_reserves_possible_charge_and_stops(self):
        with patch.object(transport, "_post", side_effect=KeyboardInterrupt) as post:
            with self.assertRaises(KeyboardInterrupt):
                self.transport.request("forecaster", BODY)
            with self.assertRaises(transport.TransportError):
                transport.Transport(self.run_dir).request("forecaster", BODY)
            post.assert_called_once()
        ledger = self.ledger()
        self.assertEqual(ledger["attempts"][0]["state"], "reserved")
        self.assertGreater(ledger["committed_usd"], 0)

    def test_cap_and_call_limit_prevent_dispatch(self):
        with patch.object(transport, "_post", return_value=(200, None, RESULT)) as post:
            small = transport.Transport(self.run_dir / "small", cap_usd=0.0001)
            with self.assertRaisesRegex(transport.TransportError, "spending ceiling"):
                small.request("forecaster", BODY)
            post.assert_not_called()
            for call_index in range(transport.MAX_CALLS):
                self.transport.request(f"forecaster-{call_index}", BODY)
            with self.assertRaisesRegex(transport.TransportError, "12 requests"):
                self.transport.request("one more", BODY)
            self.assertEqual(post.call_count, transport.MAX_CALLS)
        self.assertEqual(self.ledger()["calls"], transport.MAX_CALLS)

    def test_second_writer_cannot_dispatch_during_request(self):
        another = transport.Transport(self.run_dir)

        def pending_request(*args):
            self.assertEqual(self.ledger()["attempts"][0]["state"], "reserved")
            with self.assertRaisesRegex(transport.TransportError, "already holds"):
                another.request("other role", BODY)
            return 200, None, RESULT

        with patch.object(transport, "_post", side_effect=pending_request) as post:
            self.transport.request("forecaster", BODY)
            post.assert_called_once()

    def test_rejects_provider_tools_and_calls_with_credentials_in_body(self):
        with patch.object(transport, "_post") as post:
            with self.assertRaisesRegex(transport.TransportError, "function tools"):
                self.transport.request("forecaster", {**BODY, "tools": [{"type": "web_search"}]})
            with self.assertRaisesRegex(transport.TransportError, "credential"):
                self.transport.request("forecaster", {**BODY, "input": FIXTURE_KEY})
            with self.assertRaisesRegex(transport.TransportError, "2048"):
                self.transport.request("forecaster", {**BODY, "max_output_tokens": 2049})
            post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
