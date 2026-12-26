"""PROCEDURAL: offline checks of the cap, parser, ladder and scorer (no network).

    python -m unittest report_allocation.test_allocation
"""
import argparse
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from . import agents, features, llm, run_agents
from .conflicts import closest_approach
from .forecasts import FlowDraws
from .uncertainty import day_bootstrap
from .windows import Windows

USAGE = {"input_tokens": 1000, "output_tokens": 100}


def reply(output):
    return 200, {"id": "r", "model": "fake", "status": "completed", "usage": USAGE, "output": output}


def fake_send(payload, key):
    """Answer each level the way a model would, choosing ids 0 to 3."""
    request = json.loads(payload)
    if "tools" in request:
        if "list_pairs(" not in request["input"]:
            return reply([{"type": "function_call", "name": "list_pairs", "arguments": '{"aircraft": 0}'}])
        return reply([{"type": "function_call", "name": "submit_selection",
                       "arguments": '{"aircraft": [0, 1, 2, 3], "reason": "x"}'}])
    name = request["text"]["format"]["name"]
    text = {"level": 3, "reason": "x"} if name == "level" else {"aircraft": [0, 1, 2, 3], "reason": "x"}
    return reply([{"type": "message", "content": [{"type": "output_text", "text": json.dumps(text)}]}])


def toy_view(n=10):
    rng = np.random.default_rng(0)
    t = np.tile([-1200.0, -600.0, 0.0], (n, 1))
    start = rng.uniform(-2e5, 2e5, (n, 2))
    velocity = rng.uniform(-240, 240, (n, 2))
    xy = start[:, None, :] + velocity[:, None, :] * t[:, :, None]
    windows = Windows("toy", t, xy, np.full(n, 36000.0), np.full(n, 600.0), start + velocity * 600,
                      np.arange(n) * 86400.0, np.arange(n), np.ones((n, 2)))
    with tempfile.TemporaryDirectory() as folder:
        draws = (velocity * 600)[:, None, :] + rng.normal(0, 8000, (n, 16, 2))
        np.savez(Path(folder) / "toy.npz", sparse=draws, extra=draws)
        forecaster = FlowDraws(folder)
    return {"site": "toy", "snapshot": 0, "windows": windows, "forecaster": forecaster, "separation_nm": 50.0,
            "flag_probability": 0.2, "aircraft": features.aircraft_table(windows),
            "pairs": features.pair_table(windows, forecaster, separation_nm=50.0)}


class AllocationTests(unittest.TestCase):
    def test_closest_approach_head_on(self):
        distance, time = closest_approach(np.array([[1000.0, 0.0]]), np.array([[-10.0, 0.0]]), np.array([500.0]))
        self.assertAlmostEqual(distance[0], 0.0)
        self.assertAlmostEqual(time[0], 100.0)

    def test_parser_drops_bad_ids_and_never_fills(self):
        mask, valid = agents.parse_selection('{"aircraft": [1, 1, 99, 2]}', 5, 4)
        self.assertEqual(np.flatnonzero(mask).tolist(), [1, 2])
        self.assertFalse(valid)
        mask, valid = agents.parse_selection("not json", 5, 4)
        self.assertEqual((mask.sum(), valid), (0, False))

    def test_every_level_runs_and_self_choice_is_not_paid_twice(self):
        view = toy_view()
        args = argparse.Namespace(model="gpt-6-luna", effort="low", budget=4, repeat=0)
        with tempfile.TemporaryDirectory() as folder:
            client = llm.Client(Path(folder) / "calls.jsonl", 1.0, send=fake_send)
            _, results = run_agents.run_snapshot(args, client, view)
            self.assertEqual(set(results), set(agents.LEVELS))
            self.assertEqual(results[5][2]["turns"], 2)
            # levels 2-4, two free turns, one level choice; level 3 is reused
            self.assertEqual(len(client.done), 6)
            again = llm.Client(Path(folder) / "calls.jsonl", 1.0, send=fake_send)
            self.assertAlmostEqual(again.spent, client.spent)
            self.assertEqual(len(again.done), 6)

    def test_rules_ignore_pairs_already_inside(self):
        view = toy_view()
        kept = features.developing_pairs(view["pairs"], 50.0)
        self.assertTrue((kept["distance_now_nm"] >= 50).all())
        self.assertEqual(agents.procedure_in_code(view, 4).sum(), 4)

    def test_cap_blocks_before_sending(self):
        sent = []
        with tempfile.TemporaryDirectory() as folder:
            client = llm.Client(Path(folder) / "calls.jsonl", 0.001, send=lambda *a: sent.append(a))
            with self.assertRaises(llm.CapReached):
                client.request("x", {"model": "gpt-6-luna", "max_output_tokens": 4096, "input": "a"})
        self.assertEqual(sent, [])

    def test_unknown_outcome_counts_at_ceiling_after_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "calls.jsonl"
            path.write_text(json.dumps({"id": "1", "state": "reserved", "ceiling_usd": 0.5}) + "\n")
            self.assertEqual(llm.Client(path, 1.0).spent, 0.5)

    def test_day_bootstrap_of_constant_difference(self):
        total, low, high = day_bootstrap(np.arange(50), np.arange(50) + 1, np.ones(50))
        self.assertEqual((total, round(low), round(high)), (50.0, 50, 50))


if __name__ == "__main__":
    unittest.main()
