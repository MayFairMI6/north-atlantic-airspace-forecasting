"""PROCEDURAL: exercise independent checks on clean and corrupted receipts."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest

from .specialist_assessment import assess_design, assess_reading


DESIGN = {
    "boundary": "gander_shanwick", "aircraft": "E1", "profile_pair": "405km_445kt",
    "weather": "steady", "schedule_seed": 17, "tail_definition": "upper_quartile",
    "primary_metric": "horizontal_error_km",
}
CLOCK = {"issue_s": 1500, "target_s": 2100, "horizon_s": 600, "latest_report_age_s": 0, "report_count": 3}
METHODS = ("two_report_constant_velocity", "source_residual_resampling", "source_heading_aligned_flow")
SCENARIO_FIELDS = ("boundary", "aircraft", "profile_pair", "weather")
CATALOG = {
    "choices": {**{key: [value] for key, value in DESIGN.items()}, "schedule_seed": [17, 29]},
    "eligible_scenarios": [{key: DESIGN[key] for key in SCENARIO_FIELDS}],
    "provenance": {"prior_api_focal_profiles": {"gander_shanwick": [1, 3]}},
}


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _card(role):
    return {"id": f"{role}-card", "title": f"{role} evidence", "sources": [
        {"id": f"{role}-source", "title": f"{role} source", "version": "v1", "locator": "Methods",
         "path": f"{role}-source.json"}
    ]}


def _study():
    schedules = [
        {
            "pair_id": f"pair-{index}",
            "short": {"source_row": index, "report_seconds": [750 - index, 1050, 1500],
                      "latest_gap_s": 450, "earlier_gap_s": 300 + index},
            "long": {"source_row": index + 8, "report_seconds": [400 - index, 700, 1500],
                     "latest_gap_s": 800, "earlier_gap_s": 300 + index},
            "earlier_gap_abs_difference_s": 0,
        }
        for index in range(8)
    ]
    cells = {
        f"{profile}_{gap}": {
            "profile": profile, "gap": gap, "schedule_pair_count": 8,
            "methods": {method: {"horizontal_error_km": score} for method in METHODS},
            "mean_predicted_offsets_east_north_km": {method: [40.0, 0.0] for method in METHODS},
        } for profile, gap, score in (
            ("straight", "short", 1.0), ("straight", "long", 7.0),
            ("turn", "short", 5.0), ("turn", "long", 8.0),
        )
    }
    profile = {"start_distance_km": 405, "speed_kt": 445, "issue_lat_lon": [50.0, -31.0]}
    return {
        "design": dict(DESIGN), "clock": dict(CLOCK), "cells": cells,
        "paired_gap_penalty": {method: {"horizontal_error_km": {
            "straight_long_minus_short": 6.0, "turn_long_minus_short": 3.0, "turn_minus_straight": -3.0,
        }} for method in METHODS},
        "schedules": {"pairs": schedules, "source_histories": 273, "typical_latest_gap_bounds_s": [400, 500],
                      "tail_latest_gap_percentile": 75, "tail_latest_gap_threshold_s": 750,
                      "earlier_gap_match_caliper_s": 30},
        "profiles": {
            "straight": {**profile, "archive_profile_index": 4, "planned_boundary_turn_deg": 0,
                         "target_lat_lon": [50.0, -30.0]},
            "turn": {**profile, "archive_profile_index": 5, "planned_boundary_turn_deg": 20,
                     "target_lat_lon": [50.1, -30.0]},
        },
        "counts": {
            "matched_schedule_pairs": 8, "unique_forecast_inputs": 16, "forecast_windows": 32,
            "distinct_simulated_endpoints": 2, "simulated_profile_pairs": 1,
            "method_seed_count": dict(zip(METHODS, (1, 1, 3))),
        },
        "maneuver_confirmation": {
            "realized_after_issue_by_target": True, "preissue_tracks_identical": True, "scored_after_forecast": True,
            "first_100m_route_separation_s": 1900, "target_ground_track_direction_difference_deg": 20.0,
            "target_route_separation_km": 1.5, "separation_threshold_km": 0.1, "ground_track_direction_window_s": 30,
        },
        "provenance": {
            "endpoint_source": "bluebird_simulation", "live_data": False,
            "schedule_source": "opensky_development_history_time_s", "schedule_source_fields": ["history_time_s"],
            "future_state_poisoning_passed": True, "forecast_before_target_lookup": True,
            "planned_profile_pair_before_endpoint_scoring": True, "shared_weather_forcing_within_pair": True,
            "same_truth_within_profile": True, "supports_live_validation": False,
            "supports_population_calibration": False,
        },
    }


def _exchange(study, arm):
    runtime = "deterministic" if arm == "fixed" else "api_workflow"
    events = []
    proposals = {}
    for role, fields in (("scenario", SCENARIO_FIELDS), ("surveillance", ("tail_definition",))):
        events.append({"kind": "retrieval", "role": role, "cards": [_card(role)]})
        visible = ["scenario"] if arm == "single" and role == "surveillance" else []
        proposals[role] = {"selection": {key: DESIGN[key] for key in fields},
                           "citations": [f"{role}-card"], "rationale": "Predeclared comparison."}
        events.append({"kind": "proposal", "role": role, "visible_roles": visible, "decision": proposals[role]})
    for role, decision in proposals.items():
        events.append({"kind": "handoff", "sender": role, "recipient": "analyst", "decision": deepcopy(decision)})
    events.extend([
        {"kind": "retrieval", "role": "analyst", "cards": [_card("analyst")]},
        {"kind": "freeze", "role": "analyst", "design": dict(DESIGN), "citations": ["analyst-card"],
         "rationale": "Primary point error was chosen before release.", "challenge": "none"},
        {"kind": "observation_release", "role": "engine", "design_sha256": _digest(DESIGN)},
        {"kind": "result", "role": "engine", "study_sha256": _digest(study)},
        {"kind": "reading", "role": "analyst"},
    ])
    return [{**event, "runtime": runtime} for event in events]


def _grade(study, events, arm="team", **kwargs):
    return assess_design(DESIGN, events, study, arm, catalog=CATALOG, **kwargs)


def _failed(grade):
    return {key for key, row in grade["checks"].items() if not row["passed"]}


class DesignAssessmentTests(unittest.TestCase):
    def test_scientific_checks_do_not_reward_architecture(self):
        study = _study()
        grades = [_grade(study, _exchange(study, arm), arm) for arm in ("fixed", "single", "team")]
        self.assertEqual(len({grade["substantive"]["total_checks"] for grade in grades}), 1)
        for grade in grades:
            for section in grade.values():
                self.assertEqual(_failed(section), set())

    def test_wrong_source_late_retrieval_and_wrong_schedule_seed_fail(self):
        study = _study()
        events = _exchange(study, "team")
        freeze = next(event for event in events if event["kind"] == "freeze")
        freeze["citations"] = ["future-card"]
        events.insert(-1, {"kind": "retrieval", "role": "analyst", "cards": [_card("future")],
                           "runtime": "api_workflow"})
        failed = _failed(_grade(study, events, expected_schedule_seed=29)["substantive"])
        self.assertTrue({"admissible_design_and_primary_metric", "no_late_design_actions",
                         "final_design_cites_available_versioned_evidence"} <= failed)

    def test_citation_card_must_match_authoritative_library(self):
        study = _study()
        events = _exchange(study, "team")
        library = [_card(role) for role in ("scenario", "surveillance", "analyst")]
        events[6]["cards"][0]["sources"][0]["locator"] = "Unsupported citation"
        self.assertIn("final_design_cites_available_versioned_evidence",
                      _failed(_grade(study, events, library_cards=library)["substantive"]))

    def test_lost_independence_and_modified_handoff_are_process_failures(self):
        study = _study()
        events = _exchange(study, "team")
        events[3]["visible_roles"] = ["scenario"]
        events[4]["decision"]["selection"]["weather"] = "gusts"
        grade = _grade(study, events)
        self.assertEqual(_failed(grade["substantive"]), set())
        self.assertEqual(_failed(grade["process"]), {
            "surveillance_initial_proposal_is_independent", "scenario_handed_off_the_actual_decision",
        })

    def test_analyst_cannot_override_the_owners_without_a_revision(self):
        study = _study()
        events = _exchange(study, "team")
        events[1]["decision"]["selection"]["weather"] = "gusts"
        events[4]["decision"]["selection"]["weather"] = "gusts"
        self.assertEqual(_failed(_grade(study, events)["process"]), {"scenario_retains_decision_rights"})

    def test_rejects_future_report_and_receipt_tamper(self):
        study = _study()
        events = _exchange(study, "team")
        study["schedules"]["pairs"][0]["long"]["report_seconds"][-1] = 1501
        study["cells"]["turn_long"]["mean_predicted_offsets_east_north_km"][METHODS[-1]][0] = 55.0
        study["provenance"]["future_state_poisoning_passed"] = False
        failed = _failed(_grade(study, events)["substantive"])
        self.assertTrue({"observation_clock_censored_at_issue", "scored_receipt_matches_numerical_result",
                         "source_and_temporal_separation_receipts",
                         "same_preissue_forecasts_scored_against_both_routes"} <= failed)

    def test_replicate_is_precommitted_and_uses_unchanged_profiles(self):
        study = _study()
        events = _exchange(study, "team")
        freeze = next(event for event in events if event["kind"] == "freeze")
        freeze["challenge"] = "replicate_schedule"
        repeat = deepcopy(study)
        repeat["design"]["schedule_seed"] = 29
        events.insert(-1, {"kind": "replicate", "role": "engine", "schedule_seed": 29,
                           "study_sha256": _digest(repeat), "runtime": "api_workflow"})
        self.assertEqual(_failed(_grade(study, events, replicate=repeat)["substantive"]), set())
        repeat["design"]["aircraft"] = "E2"
        events[-2]["study_sha256"] = _digest(repeat)
        self.assertEqual(_failed(_grade(study, events, replicate=repeat)["substantive"]),
                         {"sensitivity_check_follows_precommitted_choice"})


class ReadingAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.reading = {
            "effect_km": -3.0, "direction": "negative", "unit": "km",
            "scope": "four_matched_simulated_cells", "n_cells": 4, "n_profiles": 2,
            "supports_population_calibration": False, "supports_live_validation": False,
            "supports_causal_turn_effect": False,
            "interpretation": ("The larger gap increased error by 3 km on the turning route and 6 km on "
                               "the matched straight route in these simulations."),
        }

    def test_recomputes_signed_interaction(self):
        study = _study()
        study["paired_gap_penalty"][METHODS[-1]]["horizontal_error_km"]["turn_minus_straight"] = 3.0
        grade = assess_reading(self.reading, study)
        self.assertEqual(_failed(grade), set())
        self.assertEqual(grade["reference"]["turn_gap_change_km"], 3.0)
        self.assertEqual(grade["reference"]["straight_gap_change_km"], 6.0)

    def test_rejects_reversed_sign_and_inflated_sample_and_claims(self):
        self.reading.update(effect_km=3.0, direction="positive", n_profiles=16,
                            supports_population_calibration=True, supports_causal_turn_effect=True)
        grade = assess_reading(self.reading, _study())
        self.assertEqual(_failed(grade), {
            "flow_interaction_value", "flow_interaction_direction", "two_profiles_are_counted",
            "population_calibration_not_claimed", "turn_causality_not_claimed",
        })


if __name__ == "__main__":
    unittest.main()
