"""PROCEDURAL. Exercise scoring and offline report generation without API calls."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from .experience_ablation_report import ARMS, EFFECT, render, score_cases


def _cases():
    effects = (-4, -3, -2, -1, 1, 2, 3, 4)
    candidates = [
        {"candidate_id": f"c{i}", "aircraft": f"a{i // 2}",
         "weather": ("steady", "gusts")[i % 2], EFFECT: effect}
        for i, effect in enumerate(effects)
    ]
    choices = [("c0", "c3")] * 5 + [("c3", "c0")] * 2 + [("c0", "c7")]
    return [
        {"id": f"trial_{i + 1:02}", "candidates": candidates, "choices": dict(zip(ARMS, choice)),
         "boundary": ("gander_shanwick" if i < 4 else "new_york_santa_maria")}
        for i, choice in enumerate(choices)
    ]


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


class ExperienceAblationReportTests(unittest.TestCase):
    def test_scoring_uses_whole_paired_profiles_and_all_candidates(self):
        cases = _cases()
        scored = score_cases(cases)
        result = scored["primary"]
        self.assertEqual((result["experience_wins"], result["literature_wins"], result["ties"]), (5, 2, 1))
        self.assertEqual(result["pairs_with_different_choices"], 8)
        self.assertEqual(result["two_sided_exact_sign_p"], 0.453125)
        self.assertEqual(result["mean_paired_delta_km"], -9 / 8)
        self.assertEqual(scored["uniform_random_expected_loss_km"], 2.5)
        self.assertEqual(scored["nearest_candidate_mean_loss_km"], 1.0)
        self.assertIsNone(score_cases([cases[-1]])["primary"]["two_sided_exact_sign_p"])

        incomplete = dict(cases[0], candidates=cases[0]["candidates"][:-1])
        with self.assertRaisesRegex(ValueError, "complete four-aircraft"):
            score_cases([incomplete])

    def test_renderer_requires_matching_commitments_and_uses_logged_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            case = _cases()[0]
            _write(root / "protocol.json", {"cases": [case["id"]]})
            folder = root / case["id"]
            specs = {"case_id": case["id"], "boundary": case["boundary"]}
            _write(folder / "oracle.json", dict(specs, candidates=case["candidates"]))
            _write(folder / "menu.json", dict(specs, candidates=[
                {key: value for key, value in candidate.items() if key != EFFECT}
                for candidate in case["candidates"]
            ]))
            hashes = {}
            for arm in ARMS:
                branch = folder / arm
                cards = [{"id": "published", "kind": "primary_research", "title": "Published source"}]
                if arm == "experience":
                    cards.append({"id": "experience-1", "kind": "verified_experience", "title": "Verified case"})
                decision = {"candidate_id": case["choices"][arm], "rationale": "Lead with mechanism.",
                            "citations": [cards[-1]["id"]], "tradeoff": "Shared conditions."}
                _write(branch / "exchange.json", [
                    {"kind": "retrieval", "role": "analyst", "query": "forecast mechanism", "cards": cards},
                    {"kind": "freeze", "role": "analyst", "decision": decision},
                ])
                _write(branch / "decision.json", decision)
                _write(branch / "usage.json", {"calls": 5, "estimated_cost_usd": 0.005})
                hashes[f"{case['id']}/{arm}"] = hashlib.sha256((branch / "decision.json").read_bytes()).hexdigest()
            _write(root / "choices_frozen.json", hashes)

            summary = render(root)
            self.assertEqual(summary["process"]["experience"]["freezes_citing_experience"], 1)
            self.assertEqual(summary["process"]["literature"]["freezes_citing_experience"], 0)
            self.assertEqual(summary["total_new_api_usage"]["calls"], 10)
            self.assertIn("Lead with mechanism.", (root / "REPORT.md").read_text())
            decision_path = branch / "decision.json"
            decision_path.write_text(decision_path.read_text() + " ")
            with self.assertRaisesRegex(ValueError, "commitment"):
                render(root)
