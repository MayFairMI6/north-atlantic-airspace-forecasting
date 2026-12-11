"""PROCEDURAL: test replay invalidation and API accounting with local receipts."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from . import cache_policy as cache
from .transport import MODEL, RATES, _payload, _usage_cost


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def usage_receipt():
    body, payload, _, ceiling = _payload({"model": MODEL, "input": "Current flight design", "max_output_tokens": 16})
    response = {
        "model": MODEL,
        "status": "completed",
        "service_tier": "default",
        "usage": {
            "input_tokens": 1200, "output_tokens": 10,
            "input_tokens_details": {"cached_tokens": 1024, "cache_write_tokens": 100,
                                     "cache_write_tokens_details": {"ttl_30m_tokens": 100, "ttl_12h_tokens": 0}},
        },
    }
    counts, charge = _usage_cost(response)
    billed = charge / 10**9
    return {
        "model": MODEL, "pricing_nanodollars_per_token": RATES, "attempts": [{
            "state": "accounted", "number": 1, "role": "analyst", "request": body,
            "request_sha256": sha256(b"analyst\0" + payload).hexdigest(), "request_bytes": len(payload),
            "ceiling_nanodollars": ceiling, "response": response, "token_counts": counts,
            "cost_nanodollars": charge, "estimated_cost_usd": billed,
        }],
        "calls": 1, "max_calls": 12, "cap_usd": 0.06, "reserved_usd": 0,
        "estimated_cost_usd": billed, "committed_usd": billed, **counts,
    }


class ReplayPolicyTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.run = self.root / "completed"
        self.dependency = self.root / "roles.py"
        self.dependency.write_text("version = 1\n", encoding="utf-8")
        dependency_patch = patch.object(cache, "DEPENDENCIES", ("roles.py",))
        dependency_patch.start()
        self.addCleanup(dependency_patch.stop)
        self.memory_digest = "a" * 64
        memory_patch = patch.object(cache, "load_memory_snapshot", return_value=SimpleNamespace(sha256=self.memory_digest))
        self.memory_snapshot = memory_patch.start()
        self.addCleanup(memory_patch.stop)
        api_usage = usage_receipt()
        write(self.run / "protocol.json", {"stages": cache.STAGES, "arms": cache.ARMS})
        write(self.run / "completion.json", {"memory_snapshot_sha256": self.memory_digest,
                                            "new_estimated_usd": 4 * api_usage["estimated_cost_usd"]})
        write(self.run / "verified_experience" / "experience-valid.json", {"record": "development"})
        for stage in cache.STAGES:
            designs = {}
            write(self.run / stage / "brief.json", {
                "memory_snapshot_sha256": self.memory_digest if stage == "transfer" else None,
            })
            for arm in cache.ARMS:
                folder = self.run / stage / arm
                design = {"chosen_for": arm}
                designs[arm] = design
                study = {"design": design, "effect": 30}
                reading = {"effect_km": 30}
                study_digest = cache._digest(study)
                write(folder / "design.json", design)
                write(folder / "study.json", study)
                write(folder / "reproduced.json", study)
                write(folder / "result.json", {
                    "stage": stage, "arm": arm, "design": design, "reading": reading,
                    "study_sha256": study_digest, "has_replicate": False,
                })
                write(folder / "exchange.json", [
                    {"kind": "freeze", "design": design, "challenge": "none"},
                    {"kind": "observation_release", "design_sha256": cache._digest(design)},
                    {"kind": "result", "study_sha256": study_digest},
                    {"kind": "reading", "reading": reading},
                ])
                if arm != "fixed":
                    write(folder / "usage.json", api_usage)
            write(self.run / stage / "frozen_designs.json", designs)

    def test_sealed_replay_checks_hash_and_does_not_call_api(self):
        with patch("forecast_agents.transport._post", side_effect=AssertionError("network call")):
            inputs = cache.capture_inputs(self.run, root=self.root)
            manifest = cache.seal_run(self.run, captured_inputs=inputs, root=self.root)
            restored = cache.verify_run(self.run, expected_manifest_sha256=manifest["manifest_sha256"],
                                        root=self.root)
        self.assertEqual(restored, manifest)
        self.assertEqual(restored["input_capture"], "pre_dispatch")
        self.assertEqual(restored["stage_experience_snapshot_sha256"],
                         {"development": None, "transfer": self.memory_digest})
        self.assertEqual(restored["accounting"]["this_offline_replay"],
                         {"paid_api_requests": 0, "incremental_api_usd": 0})

    def test_editing_dependency_invalidates_old_inputs(self):
        inputs = cache.capture_inputs(self.run, root=self.root)
        self.dependency.write_text("version = 2\n", encoding="utf-8")
        with self.assertRaisesRegex(cache.ReplayError, "after their pre-dispatch fingerprint"):
            cache.seal_run(self.run, captured_inputs=inputs, root=self.root)
        cache.seal_run(self.run, root=self.root)
        self.dependency.write_text("version = 3\n", encoding="utf-8")
        with self.assertRaisesRegex(cache.ReplayError, "roles.py"):
            cache.verify_run(self.run, root=self.root)

    def test_receipt_edit_and_resnapshots_invalidate(self):
        manifest = cache.seal_run(self.run, root=self.root)
        self.assertEqual(manifest["input_capture"], "at_seal_time")
        path = self.run / "transfer" / "single" / "study.json"
        with path.open("a", encoding="utf-8") as file:
            file.write("\n")
        with self.assertRaisesRegex(cache.ReplayError, "transfer/single/study.json"):
            cache.verify_run(self.run, root=self.root)
        path.write_text(path.read_text().strip(), encoding="utf-8")
        self.memory_snapshot.return_value = SimpleNamespace(sha256="b" * 64)
        with self.assertRaisesRegex(cache.ReplayError, "experience differs"):
            cache.verify_run(self.run, root=self.root)

    def test_incomplete_run_cannot_be_sealed(self):
        (self.run / "development" / "fixed" / "reproduced.json").unlink()
        with self.assertRaisesRegex(cache.ReplayError, "reproduced.json"):
            cache.seal_run(self.run, root=self.root)
        self.assertFalse((self.run / cache.MANIFEST_NAME).exists())

    def test_provider_tokens_and_charges_are_distinct(self):
        summary = cache.accounting(self.run)["historical"]
        self.assertEqual(summary["paid_api_requests"], 4)
        self.assertEqual(summary["cached_input_tokens"], 4096)
        self.assertEqual(summary["ttl_30m_write_tokens"], 400)
        self.assertEqual(summary["ttl_12h_write_tokens"], 0)
        self.assertEqual(summary["actual_nanodollars"], 141360)
        self.assertEqual(summary["uncached_counterfactual_nanodollars"], 500000)

    def test_bad_metering_is_not_a_cache_hit(self):
        path = self.run / "transfer" / "team" / "usage.json"
        ledger = read(path)
        ledger["attempts"][0]["token_counts"]["cached_input_tokens"] = 0
        write(path, ledger)
        with self.assertRaisesRegex(cache.ReplayError, "Inconsistent API attempt"):
            cache.accounting(self.run)


if __name__ == "__main__":
    unittest.main()
