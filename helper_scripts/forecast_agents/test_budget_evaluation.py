"""PROCEDURAL. Verify frozen-panel scoring with synthetic choices and outcomes."""

from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import budget_estimators as estimators
from . import budget_evaluation as evaluation


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _fixture(out, rounds):
    decisions, menus, order = [], [], []
    input_assets, panels = {}, {}
    for boundary, index in product(("gander_shanwick", "new_york_santa_maria"), range(12)):
        case_id = f"{boundary}_{index:02d}"
        order.append(case_id)
        east_count = 2 if index < 8 else 3 if index < 10 else 1
        candidates = [
            {"candidate_id": f"A{aircraft}_{wind}", "wind": wind, "initial_bearing_deg": 90 if aircraft <= east_count else 270}
            for wind, aircraft in product(("steady", "gusts"), range(1, 5))
        ]
        menu = {"case_id": case_id, "boundary_id": boundary, "candidates": candidates}
        clearances = [{"candidate_id": row["candidate_id"], "signed_clearance_km": 1.5 * step - 3}
                      for step, row in enumerate(candidates)]
        geometry = {
            wind: {"regions": [
                {"region_id": row["candidate_id"], "radius_km": 3 + step / 2}
                for step, row in enumerate(candidates) if row["wind"] == wind
            ]}
            for wind in ("steady", "gusts")
        }
        folder = out / "inputs" / case_id
        input_assets[case_id] = {"hashes": {}}
        for name, content in (("menu", menu), ("clearance", clearances), ("geometry", geometry)):
            path = folder / f"{name}.json"
            _write(path, content)
            input_assets[case_id]["hashes"][str(path.relative_to(out))] = evaluation._digest(path)

        outcomes = []
        for candidate in candidates:
            signed = 2 if candidate["initial_bearing_deg"] == 90 else 0
            outcomes.append({
                **candidate, estimators.INTERACTION: signed,
                "flow_cell_horizontal_error_km": {
                    "turn_long": 7 + signed, "turn_short": 5, "straight_long": 4, "straight_short": 2,
                },
            })
        panel = out / "unblinded_panels" / f"{case_id}.json"
        _write(panel, {"case_id": case_id, "candidates": outcomes})
        panels[str(panel.relative_to(out))] = evaluation._digest(panel)
        east, west = ([row["candidate_id"] for row in candidates if row["initial_bearing_deg"] == bearing]
                      for bearing in (90, 270))
        menus.append(estimators.load_menu(out, case_id))
        for repeat, budget, arm in product(range(1, rounds + 1), evaluation.BUDGETS, evaluation.ARMS):
            counts = {2: 1, 3: repeat, 4: 2}
            east_slots = counts[budget]
            if arm == "team" and budget == 3 and index == 8 and repeat == 1:
                east_slots = 2
            decisions.append({
                "case_id": case_id, "budget": budget, "round": repeat, "arm": arm,
                "routed": index % 2 == 0, "selection": east[:east_slots] + west[:budget - east_slots],
            })

    comparators = {str(budget): {"selector": "uniform", "weight": "equal"} for budget in evaluation.BUDGETS}
    _write(out / "estimator_protocol.json",
           {"feature_scaling": estimators.fit_feature_scaling(menus[:12]), "comparators": comparators})
    _write(out / "grid_registration.json", {"profile_order": order})
    _write(out / "input_manifest.json", {"profile_order": order, "profiles": input_assets})
    frozen_inputs = ("grid_registration.json", "input_manifest.json", "estimator_protocol.json")
    _write(out / "protocol.json", {
        "profile_order": order,
        "inputs": {name: evaluation._digest(out / name) for name in frozen_inputs},
        "code": {"budget_estimators.py": evaluation._digest(Path(estimators.__file__))},
    })
    seal = {
        "decisions": decisions, "rounds": rounds, "profile_order": order,
        "protocol_sha256": evaluation._digest(out / "protocol.json"),
    }
    choice_path = out / "frozen_choices.json"
    _write(choice_path, seal)
    _write(out / "outcome_manifest.json", {
        "panel_sha256": panels, "profile_order": order, "choice_freeze_sha256": evaluation._digest(choice_path),
    })
    return seal


class BudgetEvaluationTest(unittest.TestCase):
    def test_repeats_are_averaged_within_profile_before_pairing(self):
        first = {"case_id": "first", "boundary_id": "east", "direction_ratio": "2:2"}
        second = {"case_id": "second", "boundary_id": "east", "direction_ratio": "3:1"}
        data = [(first, 7, 1), (first, 10, 4), (second, 2, 4)]
        result = evaluation.paired_summary(data)
        self.assertEqual(result["matched_rounds"], 3)
        self.assertEqual(result["profiles"], 2)
        self.assertEqual(result["mean_difference_m"], 2)
        self.assertEqual(result["bootstrap_95_m"], [2, 2])
        self.assertEqual(result["lower_profiles"], 1)
        self.assertEqual(result["higher_profiles"], 1)

    def test_launches_offline_for_two_complete_rounds(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            _fixture(out, 2)
            result = evaluation.score(out)
            self.assertEqual(result["summary"]["frozen_decisions"], 432)
            first = result["comparisons"]["by_budget"]["3"]["direction_minus_equal"]["selective"]
            for label in ("round_1", "round_2", "both_rounds"):
                self.assertAlmostEqual(first[label]["mean_left_m"], 0)
                self.assertAlmostEqual(first[label]["mean_difference_m"], -3500 / 9)
                self.assertEqual(first[label]["profiles"], 24)
                self.assertEqual(first[label]["lower_profiles"], 24)
            self.assertEqual(first["round_1"]["matched_rounds"], 24)
            self.assertEqual(first["both_rounds"]["matched_rounds"], 48)
            self.assertEqual(first["subgroups"]["round_1"]["direction_ratio"]["3:1"]["profiles"], 4)
            self.assertAlmostEqual(first["subgroups"]["round_1"]["direction_ratio"]["3:1"]["mean_difference_m"],
                                   -2500 / 3)
            diagnostics = result["summary"]["agent_diagnostics"]["3"]["selective"]
            self.assertEqual(diagnostics["exact_repeat_matches"], 0)
            self.assertEqual(diagnostics["both_directions"], 48)
            self.assertEqual(diagnostics["direction_counts"], {"east": 72, "west": 72})
            self.assertEqual(sum(diagnostics["wind_counts"].values()), 144)
            self.assertEqual(diagnostics["fallbacks"]["direction"], {})
            routed = result["comparisons"]["by_budget"]["3"]["selective_minus_team"]["direction"]["routed_only"]
            self.assertEqual(routed["both_rounds"]["profiles"], 12)
            self.assertAlmostEqual(routed["both_rounds"]["mean_difference_m"], 0)
            routed_equal = result["comparisons"]["by_budget"]["3"]["selective_minus_team"]["equal"]["routed_only"]
            self.assertAlmostEqual(routed_equal["round_1"]["mean_difference_m"], 1000 / 9)
            self.assertAlmostEqual(routed_equal["both_rounds"]["mean_difference_m"], 500 / 9)
            self.assertEqual(evaluation._read(out / "results.json"), result)
            self.assertIn("Averaging two rounds within each profile", (out / "REPORT.md").read_text())

    def test_accepts_one_complete_round_without_synthesizing_repeats(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            _fixture(out, 1)
            result = evaluation.score(out)
            self.assertEqual(result["summary"]["frozen_decisions"], 216)
            first = result["comparisons"]["by_budget"]["3"]["direction_minus_equal"]["selective"]
            self.assertEqual(first["round_1"]["profiles"], 24)
            self.assertIsNone(first["both_rounds"])
            self.assertIsNone(result["summary"]["agent_diagnostics"]["3"]["selective"]["exact_repeat_matches"])

    def test_incomplete_choices_never_open_outcomes(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            seal = _fixture(out, 2)
            seal["decisions"].pop()
            _write(out / "frozen_choices.json", seal)
            with patch.object(estimators, "load_outcomes", side_effect=AssertionError("opened outcomes")):
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    evaluation.evaluate(out)

    def test_outcome_hash_mismatch_never_opens_outcomes(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            seal = _fixture(out, 1)
            panel = out / "unblinded_panels" / f"{seal['profile_order'][-1]}.json"
            panel.write_text(panel.read_text() + "\n", encoding="utf-8")
            with patch.object(estimators, "load_outcomes", side_effect=AssertionError("opened outcomes")):
                with self.assertRaisesRegex(ValueError, "Outcome file does not match"):
                    evaluation.evaluate(out)


if __name__ == "__main__":
    unittest.main()
