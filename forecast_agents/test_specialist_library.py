"""PROCEDURAL. Verify specialist source routing and development-only memory admission."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from forecast_agents.specialist_library import (
    ExperienceSnapshot,
    METHODS,
    ROOT,
    load_memory_snapshot,
    memory_snapshot_sha256,
    retrieve,
    write_verified_experience,
)


METRIC = "horizontal_error_km"


def numerical_trial():
    design = {
        "boundary": "new_york_santa_maria", "aircraft": "E1", "profile_pair": "405km_445kt",
        "weather": "steady", "schedule_seed": 41, "tail_definition": "upper_decile", "primary_metric": METRIC,
    }
    cells = {}
    for cell, value in zip(("straight_short", "straight_long", "turn_short", "turn_long"), (1, 2, 3, 6)):
        cells[cell] = {"schedule_pair_count": 4, "methods": {method: {METRIC: value} for method in METHODS}}
    penalty = {"straight_long_minus_short": 1, "turn_long_minus_short": 3, "turn_minus_straight": 2}
    result = {
        "design": design,
        "clock": {"issue_s": 1200, "target_s": 1800},
        "schedules": [],
        "profiles": {},
        "counts": {"matched_schedule_pairs": 4, "forecast_windows": 16, "distinct_simulated_endpoints": 2,
                   "simulated_profile_pairs": 1},
        "cells": cells,
        "paired_gap_penalty": {method: {METRIC: deepcopy(penalty)} for method in METHODS},
        "provenance": {"source_type": "simulation_archive_replay", "endpoint_source": "bluebird_simulation",
                       "schedule_source": "opensky_development_history_time_s", "live_data": False},
    }
    return design, result


class CuratedLibraryTest(unittest.TestCase):
    def test_each_primary_source_has_a_scoped_card(self):
        topics = {
            ("scenario", "bluebird-probabilistic-twin"): "bluebird-scitech-2026",
            ("analyst", "bluebird-fidelity"): "bluebird-assurance-2026",
            ("analyst", "flowatc-method"): "flowatc-arxiv-2026",
            ("analyst", "flowatc-forecast-regions"): "flowatc-reviewed",
            ("surveillance", "opensky-adsc-release"): "opensky-adsc-v1.4",
            ("surveillance", "opensky-position-clock"): "opensky-rest-1.4",
            ("surveillance", "nat-monitoring"): "icao-nat-007-2026-1",
            ("scenario", "sesar-experience-library"): "sesar-sids-2024-047",
        }
        for (role, card_id), source_id in topics.items():
            with self.subTest(card=card_id):
                card, = retrieve(role, card_id, limit=1)
                self.assertEqual(card_id, card["id"])
                self.assertIn(source_id, card["source_ids"])
                self.assertTrue(card["forecast_use"] and card["limitations"])
                for source in card["sources"]:
                    self.assertTrue(source["locator"] and source["version"])

    def test_development_count_is_pinned_and_distinct_from_archive_release(self):
        card, = retrieve("observer", "development-273-intervals", limit=1)
        source = next(source for source in card["sources"] if source["id"] == "project-development-next-position")
        data = (ROOT / source["path"]).read_bytes()
        self.assertEqual(sha256(data).hexdigest(), source["sha256"])
        counts = json.loads(data)["settings"]["report_position_counts"]
        self.assertEqual(counts["development"], 273)
        self.assertEqual(counts["calibration"], 73)
        self.assertIn("opensky-adsc-v1.0", card["source_ids"])
        self.assertNotIn("opensky-adsc-v1.4", card["source_ids"])

    def test_topic_and_role_ranking_are_repeatable_and_caller_mutation_is_isolated(self):
        query = "position timestamp time_position last_contact age and missing observation"
        first = retrieve("observation", query, limit=3)
        self.assertEqual(first[0]["id"], "opensky-position-clock")
        self.assertEqual(first, retrieve("surveillance", query, limit=3))
        first[0]["sources"].clear()
        self.assertTrue(retrieve("observer", query, limit=1)[0]["sources"])
        self.assertTrue(all("analyst" in card["roles"] for card in retrieve("forecast_analyst", query)))
        self.assertEqual(retrieve("single", query, limit=0), [])


class VerifiedExperienceTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.memory = self.folder / "memory"
        self.receipt = self.folder / "study.json"
        self.design, self.result = numerical_trial()
        self.repeat = deepcopy(self.result)

    def _write(self, split="development"):
        self.receipt.write_text(json.dumps(self.result), encoding="utf-8")
        return write_verified_experience(self.memory, self.design, self.result, self.repeat,
                                         split=split, source_paths=[self.receipt])

    def test_first_write_retrieval_and_deduplication(self):
        path = self._write()
        record = json.loads(path.read_bytes())
        original_content = path.read_bytes()
        self.assertEqual(path, self._write())
        self.assertEqual(path.read_bytes(), original_content)
        self.assertEqual(list(self.memory.iterdir()), [path])
        self.assertEqual(record["observed_result_sha256"], record["repeated_result_sha256"])
        self.assertEqual(record["sources"][0]["sha256"], sha256(self.receipt.read_bytes()).hexdigest())
        self.assertNotIn("schedules", record)
        self.assertNotIn("profiles", record)
        snapshot = load_memory_snapshot(self.memory)
        self.assertEqual(snapshot.sha256, memory_snapshot_sha256(self.memory))
        card, = retrieve("analyst", "turn gap development experience", snapshot=snapshot,
                         include_kinds=["verified_experience"])
        self.assertEqual(card["provenance"]["source_boundary"], "new_york_santa_maria")
        self.assertEqual(card["numerical_summary"]["penalties_km"][METHODS[0]]["turn_minus_straight"], 2)
        self.assertIn("2 distinct simulated endpoints", card["claim"])
        for hash_to_exclude in (record["observed_result_sha256"], record["sources"][0]["sha256"]):
            self.assertEqual(retrieve("analyst", "development", snapshot=snapshot, include_kinds=["verified_experience"],
                                      exclude_source_sha256=[hash_to_exclude]), [])

    def test_pinned_snapshot_does_not_see_later_development_writes(self):
        snapshot = load_memory_snapshot(self.memory)
        self._write()
        self.assertNotEqual(snapshot.sha256, memory_snapshot_sha256(self.memory))
        self.assertEqual(retrieve("single", "development", snapshot=snapshot, include_kinds=["verified_experience"]), [])
        self.assertTrue(retrieve("single", "development", memory_dir=self.memory, include_kinds=["verified_experience"]))
        wrong_digest = ExperienceSnapshot(snapshot.records, "1" * 64)
        with self.assertRaisesRegex(ValueError, "snapshot digest"):
            retrieve("single", "development", snapshot=wrong_digest)

    def test_new_process_can_verify_and_retrieve_stored_experience(self):
        self._write()
        script = "\n".join((
            "import sys",
            "from pathlib import Path",
            "from forecast_agents.specialist_library import load_memory_snapshot, retrieve",
            "snapshot = load_memory_snapshot(Path(sys.argv[1]))",
            "card, = retrieve('single', 'development', snapshot=snapshot, include_kinds=['verified_experience'])",
            "print(snapshot.sha256)",
            "print(card['id'])",
        ))
        result = subprocess.run([sys.executable, "-c", script, str(self.memory)], cwd=ROOT, check=True,
                                text=True, capture_output=True)
        digest, card_id = result.stdout.splitlines()
        self.assertEqual(digest, memory_snapshot_sha256(self.memory))
        self.assertTrue(card_id.startswith("experience-"))

    def test_rejects_transfer_and_mislabeled_transfer_pair(self):
        with self.assertRaisesRegex(ValueError, "Only verified development"):
            self._write(split="transfer")
        self.design["profile_pair"] = "405km_460kt"
        self.repeat = deepcopy(self.result)
        with self.assertRaisesRegex(ValueError, "445 kt development"):
            self._write()
        self.assertFalse(self.memory.exists())

    def test_rejects_unmatched_reproduction_and_invalid_penalty(self):
        self.repeat = self.result
        with self.assertRaisesRegex(ValueError, "separate independent numerical repeat"):
            self._write()
        self.repeat = deepcopy(self.result)
        self.repeat["clock"]["target_s"] += 1
        with self.assertRaisesRegex(ValueError, "repeat does not match"):
            self._write()
        self.result["paired_gap_penalty"][METHODS[0]][METRIC]["turn_minus_straight"] += 1
        self.repeat = deepcopy(self.result)
        with self.assertRaisesRegex(ValueError, "arithmetic check"):
            self._write()
        self.assertFalse(self.memory.exists())

    def test_rejects_unrelated_receipt_and_tampered_memory(self):
        self.receipt.write_text('{"text": "unverified language model answer"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "saved receipt containing"):
            write_verified_experience(self.memory, self.design, self.result, self.repeat, split="development",
                                      source_paths=[self.receipt])
        path = self._write()
        record = json.loads(path.read_bytes())
        record["summary"]["counts"]["forecast_windows"] = 1000
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "inconsistent development provenance"):
            load_memory_snapshot(self.memory)


if __name__ == "__main__":
    unittest.main()
