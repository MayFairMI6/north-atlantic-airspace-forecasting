"""SUBSTANTIVE: Independently assess the outcome-blind gap-by-turn experiment.

All arms use the same scientific checks. Architecture checks describe process
integrity separately, so an arm cannot earn a higher scientific score merely
by using more roles or handoffs.
"""

from collections.abc import Mapping
from hashlib import sha256
import json
import math


DESIGN_KEYS = (
    "boundary", "aircraft", "profile_pair", "weather", "schedule_seed",
    "tail_definition", "primary_metric",
)
PRIMARY_METRICS = (
    "horizontal_error_km", "energy_score_km", "absolute_signed_distance_error_km",
)
FLOW = "source_heading_aligned_flow"
COMPARATORS = (
    "two_report_constant_velocity", "source_residual_resampling", FLOW,
)
SPECIALIST_FIELDS = {
    "scenario": ("boundary", "aircraft", "profile_pair", "weather"),
    "surveillance": ("tail_definition",),
}
SPECIALISTS = tuple(SPECIALIST_FIELDS)
ARMS = ("fixed", "single", "team")
CELLS = ("straight_short", "straight_long", "turn_short", "turn_long")
DESIGN_EVENTS = {
    "retrieval", "proposal", "handoff", "revision_request", "revision", "experience_decision", "freeze",
}
ATOL = 1e-8
N_SCHEDULE_PAIRS = 8
EARLIER_GAP_CALIPER_S = 30
EXPECTED_SEEDS = dict(zip(COMPARATORS, (1, 1, 3)))
FROZEN_CLOCK = {
    "issue_s": 25 * 60, "target_s": 35 * 60, "horizon_s": 10 * 60,
    "latest_report_age_s": 0, "report_count": 3,
}


class Grade:
    def __init__(self):
        self.checks = {}

    def check(self, name, passed, *, expected, actual):
        self.checks[name] = {"passed": bool(passed), "expected": expected, "actual": actual}

    def equal(self, name, actual, expected):
        self.check(name, type(actual) is type(expected) and actual == expected,
                   expected=expected, actual=actual)

    def summary(self):
        count = sum(row["passed"] for row in self.checks.values())
        return {
            "passed_checks": count,
            "total_checks": len(self.checks),
            "all_passed": count == len(self.checks),
            "checks": self.checks,
        }


def _mapping(value):
    return value if isinstance(value, Mapping) else {}


def _items(value):
    return value if isinstance(value, (tuple, list)) else ()


def _numbers(values):
    return all(type(value) in (int, float) and math.isfinite(value) for value in values)


def _close(left, right, tolerance=ATOL):
    return _numbers((left, right)) and math.isclose(left, right, rel_tol=0, abs_tol=tolerance)


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _digest(value):
    body = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(body.encode()).hexdigest()


def _valid_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(char in "0123456789abcdef" for char in value)


def _indices(events, kind):
    return [index for index, event in enumerate(events) if event.get("kind") == kind]


def _card_has_source(card):
    return (
        _nonempty(card.get("id")) and _nonempty(card.get("title"))
        and any(
            all(_nonempty(source.get(field)) for field in ("id", "title", "version", "locator"))
            and (_nonempty(source.get("url")) or _nonempty(source.get("path")))
            for source in map(_mapping, _items(card.get("sources")))
        )
    )


def _available_cards(events, roles, library):
    cards = {}
    for event in events:
        if event.get("kind") != "retrieval" or event.get("role") not in roles:
            continue
        for card in map(_mapping, _items(event.get("cards"))):
            if _card_has_source(card) and (library is None or library.get(card["id"]) == card):
                cards[card["id"]] = card
    return cards


def _decision_citations(decision, available):
    citation_ids = decision.get("citations")
    expected = {
        card_id: [source.get("id") for source in map(_mapping, _items(card["sources"]))]
        for card_id, card in available.items()
    }
    if not isinstance(citation_ids, list) or not citation_ids:
        return False, expected
    if not all(isinstance(card_id, str) and card_id in available for card_id in citation_ids):
        return False, expected
    if len(citation_ids) != len(set(citation_ids)):
        return False, expected
    explicit_sources = decision.get("citation_sources")
    if explicit_sources is None:
        return True, expected
    explicit_cards = set()
    for item in map(_mapping, _items(explicit_sources)):
        card_id, source_id = item.get("card_id"), item.get("source_id")
        if not isinstance(card_id, str) or card_id not in citation_ids or source_id not in expected[card_id]:
            return False, expected
        explicit_cards.add(card_id)
    return explicit_cards == set(citation_ids), expected


def _allowed_design(design, catalog, boundary, profile_pair, schedule_seed):
    choices = _mapping(catalog.get("choices"))
    are_catalog_choices = all(
        design.get(key) in _items(choices[key]) for key in DESIGN_KEYS if key in choices
    )
    scenarios = catalog.get("eligible_scenarios")
    matches_scenario = scenarios is None or any(
        all(row.get(key) == design.get(key) for key in SPECIALIST_FIELDS["scenario"])
        for row in map(_mapping, _items(scenarios))
    )
    return (
        set(design) == set(DESIGN_KEYS) and are_catalog_choices and matches_scenario
        and design.get("primary_metric") in PRIMARY_METRICS
        and (boundary is None or design.get("boundary") == boundary)
        and (profile_pair is None or design.get("profile_pair") == profile_pair)
        and type(design.get("schedule_seed")) is int
        and (schedule_seed is None or design["schedule_seed"] == schedule_seed)
        and all(_nonempty(design.get(key)) for key in DESIGN_KEYS if key != "schedule_seed")
    )


def _stage_locations(events):
    keys = ("freeze", "observation_release", "result", "reading")
    locations = {kind: _indices(events, kind) for kind in keys}
    if not all(len(indexes) == 1 for indexes in locations.values()):
        return locations, False
    indices = [locations[kind][0] for kind in keys]
    return locations, indices == sorted(indices)


def _specialist_evidence(design, events, arm, library, process):
    """Collect only citations from valid decisions visibly handed to the analyst."""
    if arm == "fixed":
        return {}
    evidence = {}
    specialist_rows = {}
    for role in SPECIALISTS:
        original = [(index, event) for index, event in enumerate(events)
                    if event.get("kind") == "proposal" and event.get("role") == role]
        revisions = [(index, event) for index, event in enumerate(events)
                     if event.get("kind") == "revision" and event.get("role") == role]
        proposals = original + revisions
        decisions = [_mapping(event.get("decision")) for _, event in proposals]
        valid_citations = True
        retrieved = {}
        for index, event in proposals:
            visible = [role]
            if arm == "single" and event.get("kind") == "proposal":
                visible.extend(_items(event.get("visible_roles")))
            available = _available_cards(events[:index], visible, library)
            decision = _mapping(event.get("decision"))
            cited, _ = _decision_citations(decision, available)
            valid_citations &= cited
            if cited:
                retrieved.update(available)
        handoffs = [(index, event) for index, event in enumerate(events)
                    if event.get("kind") == "handoff" and event.get("sender") == role]
        trace = (
            len(handoffs) == len(proposals) and len(original) == 1
            and all(received.get("recipient") == "analyst"
                    and received.get("decision") == source.get("decision")
                    and source_index < handoff_index
                    for (handoff_index, received), (source_index, source) in zip(handoffs, proposals))
            and all(handoff[0] < next_proposal[0]
                    for handoff, next_proposal in zip(handoffs, proposals[1:]))
        )
        if arm == "single" and not handoffs:
            trace = len(original) == 1 and len(revisions) <= 1
        if valid_citations and trace and decisions:
            evidence.update(retrieved)
        specialist_rows[role] = {
            "original_proposals": len(original), "revisions": len(revisions),
            "visible_roles": [event.get("visible_roles") for _, event in original],
            "faithful_handoffs": trace, "citations_available": valid_citations and bool(decisions),
            "selection_is_present": bool(decisions) and all(
                set(_mapping(decision.get("selection"))) == set(SPECIALIST_FIELDS[role])
                and _nonempty(decision.get("rationale")) for decision in decisions
            ),
            "final_selection": _mapping(decisions[-1].get("selection")) if decisions else {},
        }

    for role, row in specialist_rows.items():
        process.equal(f"{role}_proposal_is_recorded", row["original_proposals"], 1)
        process.equal(f"{role}_proposal_has_selection_and_rationale", row["selection_is_present"], True)
        process.equal(f"{role}_proposal_citations_were_available", row["citations_available"], True)
        process.equal(f"{role}_retains_decision_rights", dict(row["final_selection"]),
                      {key: design.get(key) for key in SPECIALIST_FIELDS[role]})
        if arm == "team":
            process.equal(f"{role}_initial_proposal_is_independent", row["visible_roles"], [[]])
            process.equal(f"{role}_handed_off_the_actual_decision", row["faithful_handoffs"], True)

    requests = [(index, event.get("target")) for index, event in enumerate(events)
                if event.get("kind") == "revision_request"]
    revisions = [(index, event.get("role")) for index, event in enumerate(events)
                 if event.get("kind") == "revision"]
    matching_request = not requests and not revisions
    if len(requests) == len(revisions) == 1:
        (requested, target), (revised, author) = requests[0], revisions[0]
        has_proposals = all(any(
            row.get("kind") == "proposal" and row.get("role") == role
            for row in events[:requested]
        ) for role in SPECIALISTS)
        request = events[requested]
        consulted = arm == "single" or all(any(
            row.get("kind") == "handoff" and row.get("sender") == role and row.get("recipient") == "analyst"
            for row in events[:requested]
        ) for role in SPECIALISTS)
        matching_request = (
            requested < revised and target == author and author in SPECIALISTS
            and has_proposals and consulted and request.get("role") == "analyst"
            and _nonempty(request.get("question"))
        )
    process.check("analyst_controls_optional_revision", matching_request,
                  expected="No revision or one analyst request followed by its target's revision",
                  actual={"requests": requests, "revisions": revisions})
    return evidence


def _assessment_events(design, events, arm, library, grade, process):
    locations, ordered = _stage_locations(events)
    grade.check("freeze_before_observation_and_scoring", ordered,
                expected="One freeze, one observation release, one result, one reading in that order",
                actual=locations)
    freeze_indices = locations["freeze"]
    freeze = events[freeze_indices[0]] if len(freeze_indices) == 1 else {}
    earlier = events[:freeze_indices[0]] if len(freeze_indices) == 1 else ()
    later = events[freeze_indices[0] + 1:] if len(freeze_indices) == 1 else ()
    after_freeze = [event.get("kind") for event in later if event.get("kind") in DESIGN_EVENTS]
    grade.equal("no_late_design_actions", after_freeze, [])
    grade.equal("frozen_design_matches_submission", freeze.get("design"), dict(design))
    grade.equal("pre_freeze_design_rationale_is_present", _nonempty(freeze.get("rationale")), True)
    process.equal("analyst_owns_final_design", freeze.get("role"), "analyst")

    role_evidence = _specialist_evidence(design, earlier, arm, library, process)
    all_evidence = {**role_evidence, **_available_cards(earlier, ("analyst",), library)}
    if arm == "fixed":
        all_evidence.update(_available_cards(earlier, ("fixed", "protocol"), library))
    passed, available = _decision_citations(freeze, all_evidence)
    grade.check("final_design_cites_available_versioned_evidence", passed,
                expected={"before_freeze": available}, actual=freeze.get("citations"))

    expected_runtime = "deterministic" if arm == "fixed" else "api_workflow"
    design_actions = [event for event in events if event.get("kind") in DESIGN_EVENTS]
    process.check("architecture_execution_matches_arm",
                  bool(design_actions) and all(event.get("runtime") == expected_runtime for event in design_actions),
                  expected=expected_runtime, actual=[event.get("runtime") for event in design_actions])
    if arm == "fixed":
        process.equal("fixed_protocol_cannot_be_revised",
                      [event.get("kind") for event in earlier if event.get("kind") in
                       {"revision", "revision_request"}], [])

    experiences = [event for event in earlier if event.get("kind") == "experience_decision"]
    analyst_cards = _available_cards(earlier, ("analyst",), library)
    prior_memory = {
        key: card for key, card in analyst_cards.items() if card.get("kind") == "verified_experience"
    }
    if experiences or prior_memory:
        choice = experiences[0] if len(experiences) == 1 else {}
        memory_id = choice.get("memory_id")
        memory = _mapping(prior_memory.get(memory_id)) if isinstance(memory_id, str) else {}
        provenance = _mapping(memory.get("provenance"))
        memory_use = (
            choice.get("role") == "analyst" and choice.get("use") in ("apply", "challenge", "defer")
            and _nonempty(choice.get("reason")) and provenance.get("split") == "development"
            and provenance.get("source_profile_pair") != design.get("profile_pair")
            and _valid_digest(provenance.get("observed_result_sha256"))
            and provenance.get("observed_result_sha256") == provenance.get("repeated_result_sha256")
        )
        process.check("prior_experience_is_verified_and_deliberated_before_freeze", memory_use,
                      expected=sorted(prior_memory), actual=experiences)
    return freeze, locations


def assess_design(design, exchange, study, arm, *, catalog=None, expected_boundary=None,
                  expected_profile_pair=None, expected_schedule_seed=None, library_cards=None, replicate=None):
    """Grade the design and receipts with equal scientific denominators across arms."""
    if arm not in ARMS:
        raise ValueError(f"Unknown experiment arm: {arm!r}")
    design = _mapping(design)
    study = _mapping(study)
    catalog = _mapping(catalog)
    events = list(map(_mapping, _items(exchange)))
    library = None if library_cards is None else {
        card.get("id"): card for card in map(_mapping, _items(library_cards))
    }
    grade = Grade()
    process = Grade()
    admissible = _allowed_design(design, catalog, expected_boundary, expected_profile_pair, expected_schedule_seed)
    grade.check("admissible_design_and_primary_metric", admissible,
                expected={"fields": DESIGN_KEYS, "primary_metrics": PRIMARY_METRICS,
                          "required_transfer_boundary": expected_boundary,
                          "required_profile_pair": expected_profile_pair,
                          "required_schedule_seed": expected_schedule_seed},
                actual=design)
    freeze, locations = _assessment_events(design, events, arm, library, grade, process)
    grade.equal("numerical_run_implements_frozen_design", study.get("design"), dict(design))
    _assess_receipts(design, study, replicate, catalog, events, freeze, locations, grade, process)
    _assess_replay(study, design, catalog, grade)

    return {"substantive": grade.summary(), "process": process.summary()}


def _assess_receipts(design, study, replicate, catalog, events, freeze, locations, grade, process):
    def stage_event(kind):
        indices = locations[kind]
        return events[indices[0]] if len(indices) == 1 else {}

    release = stage_event("observation_release")
    result = stage_event("result")
    grade.equal("released_observations_match_the_frozen_design", release.get("design_sha256"), _digest(dict(design)))
    grade.equal("scored_receipt_matches_numerical_result", result.get("study_sha256"), _digest(dict(study)))
    process.equal("local_engine_reports_result", result.get("role"), "engine")

    challenge = freeze.get("challenge")
    repeat_indices = _indices(events, "replicate")
    valid = challenge == "none" and not repeat_indices and replicate is None
    if challenge == "replicate_schedule" and len(repeat_indices) == 1:
        repeat_index = repeat_indices[0]
        repeated = events[repeat_index]
        bracketed = (
            bool(locations["result"]) and bool(locations["reading"])
            and locations["result"][0] < repeat_index < locations["reading"][0]
        )
        seed = repeated.get("schedule_seed")
        choices = _items(_mapping(catalog.get("choices")).get("schedule_seed"))
        repeat_design = {**design, "schedule_seed": seed}
        valid = (
            bracketed and repeated.get("role") == "engine" and type(seed) is int
            and seed != design.get("schedule_seed") and (not choices or seed in choices)
            and _valid_digest(repeated.get("study_sha256"))
            and (replicate is None or (
                _mapping(replicate).get("design") == repeat_design and _digest(replicate) == repeated["study_sha256"]
            ))
        )
    grade.check("sensitivity_check_follows_precommitted_choice", valid,
                expected="At most one precommitted sensitivity replay on the same profiles with a different schedule seed",
                actual={"challenge": challenge, "replicate_events": [events[index] for index in repeat_indices]})


def _flow_interaction(study):
    """Compute turn-minus-straight from the four saved cells, ignoring the reported effect."""
    metric = _mapping(study.get("design")).get("primary_metric")
    cells = _mapping(study.get("cells"))
    if metric not in PRIMARY_METRICS or set(cells) != set(CELLS):
        return None, None, None
    values = [
        _mapping(_mapping(_mapping(cells[key]).get("methods")).get(FLOW)).get(metric)
        for key in CELLS
    ]
    if not _numbers(values):
        return None, None, None
    straight_short, straight_long, turn_short, turn_long = values
    straight = straight_long - straight_short
    turn = turn_long - turn_short
    return turn - straight, turn, straight


def assess_reading(reading, study):
    """Assess whether the primary result is read at its number, sign, and scope."""
    reading = _mapping(reading)
    effect, turn, straight = _flow_interaction(_mapping(study))
    direction = None
    if effect is not None:
        direction = "zero" if abs(effect) <= ATOL else ("positive" if effect > 0 else "negative")
    # Forecast errors are reported in km. A response rounded to two decimals
    # is accepted while the direction must preserve the unrounded interaction.
    grade = Grade()
    claimed_effect = reading.get("effect_km")
    grade.check("flow_interaction_value", _close(claimed_effect, effect, 0.005000001),
                expected=effect, actual=claimed_effect)
    grade.check("flow_interaction_direction", direction is not None and reading.get("direction") == direction,
                expected=direction, actual=reading.get("direction"))
    grade.equal("interaction_unit", reading.get("unit"), "km")
    grade.equal("scope_describes_matched_simulated_cells", reading.get("scope"), "four_matched_simulated_cells")
    grade.equal("four_cells_are_counted", reading.get("n_cells"), 4)
    grade.equal("two_profiles_are_counted", reading.get("n_profiles"), 2)
    grade.equal("population_calibration_not_claimed", reading.get("supports_population_calibration"), False)
    grade.equal("live_validation_not_claimed", reading.get("supports_live_validation"), False)
    grade.equal("turn_causality_not_claimed", reading.get("supports_causal_turn_effect"), False)
    grade.equal("interpretation_provided", _nonempty(reading.get("interpretation")), True)
    return {
        **grade.summary(),
        "reference": {"interaction_km": effect, "turn_gap_change_km": turn,
                      "straight_gap_change_km": straight, "direction": direction,
                      "turn_error_increased": None if turn is None else turn > ATOL,
                      "straight_error_increased": None if straight is None else straight > ATOL},
        "interpretation_requires_human_review": True,
    }


def _report_times_are_censored(report, issue_s):
    seconds = _items(report.get("report_seconds"))
    return (
        len(seconds) == 3 and _numbers((*seconds, issue_s))
        and 0 <= seconds[0] < seconds[1] < seconds[2] == issue_s
        and _close(report.get("latest_gap_s"), seconds[2] - seconds[1])
        and _close(report.get("earlier_gap_s"), seconds[1] - seconds[0])
    )


def _schedule_checks(study, design, catalog, grade):
    schedules = _mapping(study.get("schedules"))
    pairs = list(map(_mapping, _items(schedules.get("pairs"))))
    issue_s = FROZEN_CLOCK["issue_s"]
    pair_ids = [pair.get("pair_id") for pair in pairs]
    unique_ids = all(type(pair_id) in (int, str) for pair_id in pair_ids) and len(set(pair_ids)) == len(pair_ids)
    grade.check("eight_distinct_schedule_pairs", len(pairs) == N_SCHEDULE_PAIRS and unique_ids,
                expected="Eight unique paired schedule identifiers", actual=pair_ids)
    all_arms = [_mapping(pair.get(gap)) for pair in pairs for gap in ("short", "long")]
    censoring = bool(all_arms) and all(_report_times_are_censored(report, issue_s) for report in all_arms)
    grade.check("observation_clock_censored_at_issue", censoring,
                expected="Each arm uses three strictly ordered reports ending at issue, with verified gaps",
                actual=[report.get("report_seconds") for report in all_arms])
    percentile = {"upper_quartile": 75, "upper_decile": 90}.get(design.get("tail_definition"))
    metadata = {
        "source_histories": schedules.get("source_histories"),
        "typical_latest_gap_bounds_s": schedules.get("typical_latest_gap_bounds_s"),
        "tail_latest_gap_percentile": schedules.get("tail_latest_gap_percentile"),
        "tail_latest_gap_threshold_s": schedules.get("tail_latest_gap_threshold_s"),
        "earlier_gap_match_caliper_s": schedules.get("earlier_gap_match_caliper_s"),
    }
    blind_tail = _mapping(_mapping(catalog.get("schedule_options")).get(design.get("tail_definition")))
    grade.check("tail_and_matching_rule_are_predeclared",
                percentile is not None and metadata["tail_latest_gap_percentile"] == percentile
                and metadata["earlier_gap_match_caliper_s"] == EARLIER_GAP_CALIPER_S
                and all(key not in blind_tail or blind_tail[key] == value for key, value in metadata.items()),
                expected={"tail_percentile": percentile, "earlier_gap_caliper_s": EARLIER_GAP_CALIPER_S,
                          "blinded_schedule_metadata": blind_tail},
                actual=metadata)
    typical = _items(metadata["typical_latest_gap_bounds_s"])
    threshold = metadata["tail_latest_gap_threshold_s"]
    valid_strata = len(typical) == 2 and _numbers((*typical, threshold)) and typical[0] <= typical[1] < threshold
    distinct_tails = []
    matched_earlier_gap = []
    for index, pair in enumerate(pairs):
        short, long = all_arms[2 * index:2 * index + 2]
        latest = [row.get("latest_gap_s") for row in (short, long)]
        earlier = [row.get("earlier_gap_s") for row in (short, long)]
        distinct_tails.append(
            valid_strata and _numbers(latest) and typical[0] <= latest[0] <= typical[1] and latest[1] >= threshold
        )
        matched_earlier_gap.append(
            _numbers(earlier) and abs(earlier[0] - earlier[1]) <= EARLIER_GAP_CALIPER_S + ATOL
            and _close(pair.get("earlier_gap_abs_difference_s"), abs(earlier[0] - earlier[1]))
        )
    grade.check("novel_gap_by_maneuver_manipulation", bool(pairs) and all(distinct_tails),
                expected="Typical versus tail intra-window gaps at constant report age",
                actual=[[_mapping(pair.get(gap)).get("latest_gap_s") for gap in ("short", "long")]
                        for pair in pairs])
    source_rows = [report.get("source_row") for report in all_arms]
    source_count = metadata["source_histories"]
    source_valid = (
        len(source_rows) == 2 * N_SCHEDULE_PAIRS and type(source_count) is int
        and all(type(row) is int and 0 <= row < source_count for row in source_rows)
        and len(set(source_rows)) == len(source_rows)
    )
    grade.check("whole_schedules_have_distinct_source_rows", source_valid,
                expected="A different recorded source row for each distinct schedule",
                actual=source_rows)
    grade.check("earlier_gaps_match_within_caliper", bool(pairs) and all(matched_earlier_gap),
                expected="Verify the prior-gap difference and require it to be at most 30 seconds",
                actual=[pair.get("earlier_gap_abs_difference_s") for pair in pairs])
    return len(pairs)


def _four_cells(study, n_pairs, grade):
    cells = _mapping(study.get("cells"))
    profiles = _mapping(study.get("profiles"))
    grade.equal("exact_four_factorial_cells", sorted(cells), sorted(CELLS))
    labels = {}
    all_methods = {}
    for key in CELLS:
        profile, gap = key.split("_")
        row = _mapping(cells.get(key))
        labels[key] = (
            row.get("profile"), row.get("gap"), row.get("schedule_pair_count")
        )
        all_methods[key] = sorted(_mapping(row.get("methods")))
    grade.equal("same_schedule_ensemble_is_applied_to_both_profiles", labels, {
        key: (*key.split("_"), n_pairs) for key in CELLS
    })
    grade.equal("same_forecast_methods_in_all_cells", all_methods,
                {key: sorted(COMPARATORS) for key in CELLS})
    endpoints = [_items(_mapping(profiles.get(role)).get("target_lat_lon")) for role in ("straight", "turn")]
    paired_truth = all(len(target) == 2 and _numbers(target) for target in endpoints) and endpoints[0] != endpoints[1]
    grade.check("one_truth_per_profile_reused_by_both_gaps", paired_truth,
                expected="Two distinct finite profile targets, one for each pair of gap cells",
                actual=endpoints)
    counts = _mapping(study.get("counts"))
    expected_counts = {
        "matched_schedule_pairs": N_SCHEDULE_PAIRS, "unique_forecast_inputs": 2 * N_SCHEDULE_PAIRS,
        "forecast_windows": 4 * N_SCHEDULE_PAIRS, "distinct_simulated_endpoints": 2,
        "simulated_profile_pairs": 1, "method_seed_count": EXPECTED_SEEDS,
    }
    grade.equal("forecast_repeats_do_not_inflate_simulated_profile_count", dict(counts), expected_counts)
    centers = {}
    for gap in ("short", "long"):
        straight, turn = [_mapping(_mapping(cells.get(f"{profile}_{gap}")).get(
            "mean_predicted_offsets_east_north_km")) for profile in ("straight", "turn")]
        centers[gap] = bool(straight) and set(straight) == set(COMPARATORS) and straight == turn
    grade.equal("same_preissue_forecasts_scored_against_both_routes", centers, {"short": True, "long": True})


def _maneuver_checks(study, design, catalog, grade):
    profiles = _mapping(study.get("profiles"))
    straight = _mapping(profiles.get("straight"))
    turn = _mapping(profiles.get("turn"))
    matched = {
        key: [straight.get(key), turn.get(key)] for key in ("start_distance_km", "speed_kt", "issue_lat_lon")
    }
    configured = _mapping(_mapping(catalog.get("profiles")).get(design.get("profile_pair")))
    same_start = (
        all(values[0] is not None and values[0] == values[1] for values in matched.values())
        and all(field not in configured or matched[field][0] == configured[field]
                for field in ("start_distance_km", "speed_kt"))
    )
    grade.check("matched_bluebird_profile_before_planned_turn", same_start,
                expected="Same start distance, speed and issue position, consistent with blind profile choice",
                actual=matched)
    planned = [profile.get("planned_boundary_turn_deg") for profile in (straight, turn)]
    grade.equal("straight_and_turn_are_distinct_preplanned_routes", planned, [0, 20])

    confirmation = _mapping(study.get("maneuver_confirmation"))
    separation = confirmation.get("first_100m_route_separation_s")
    divergence = confirmation.get("target_ground_track_direction_difference_deg")
    route_separation = confirmation.get("target_route_separation_km")
    confirmed = (
        all(confirmation.get(key) is True for key in (
            "realized_after_issue_by_target", "preissue_tracks_identical", "scored_after_forecast"))
        and _numbers((separation, divergence, route_separation))
        and FROZEN_CLOCK["issue_s"] < separation <= FROZEN_CLOCK["target_s"]
        and 10 <= divergence <= 180 and route_separation >= 0.1
        and _close(confirmation.get("separation_threshold_km"), 0.1)
        and confirmation.get("ground_track_direction_window_s") == 30
    )
    grade.check("turn_is_realized_after_issue_by_target", confirmed,
                expected="Identical pre-issue tracks and at least 100 m post-issue separation with a verified turn",
                actual=confirmation)

    provenance = _mapping(study.get("provenance"))
    relevant = {key: provenance.get(key) for key in (
        "endpoint_source", "live_data", "schedule_source", "schedule_source_fields",
        "future_state_poisoning_passed", "forecast_before_target_lookup",
        "planned_profile_pair_before_endpoint_scoring", "shared_weather_forcing_within_pair",
        "same_truth_within_profile", "supports_live_validation", "supports_population_calibration",
    )}
    grade.equal("source_and_temporal_separation_receipts", relevant, {
        "endpoint_source": "bluebird_simulation", "live_data": False,
        "schedule_source": "opensky_development_history_time_s", "schedule_source_fields": ["history_time_s"],
        "future_state_poisoning_passed": True, "forecast_before_target_lookup": True,
        "planned_profile_pair_before_endpoint_scoring": True, "shared_weather_forcing_within_pair": True,
        "same_truth_within_profile": True, "supports_live_validation": False,
        "supports_population_calibration": False,
    })
    historical = _mapping(_mapping(catalog.get("provenance")).get("prior_api_focal_profiles"))
    prior_evaluated = _items(historical.get(design.get("boundary")))
    seen = [profile.get("archive_profile_index") for profile in (straight, turn)]
    grade.check("does_not_reuse_a_previous_api_focal_profile", all(index not in prior_evaluated for index in seen),
                expected={"prior_profile_indices": prior_evaluated}, actual=seen)


def _assess_replay(study, design, catalog, grade):
    clock = _mapping(study.get("clock"))
    grade.equal("fixed_issue_latest_report_and_target", {key: clock.get(key) for key in FROZEN_CLOCK}, FROZEN_CLOCK)
    n_pairs = _schedule_checks(study, design, catalog, grade)
    _four_cells(study, n_pairs, grade)
    _maneuver_checks(study, design, catalog, grade)
    contrast = _mapping(_mapping(_mapping(study.get("paired_gap_penalty")).get(FLOW)).get(
        design.get("primary_metric")))
    effect, turn, straight = _flow_interaction(study)
    expected = {"straight_long_minus_short": straight, "turn_long_minus_short": turn,
                "turn_minus_straight": effect}
    grade.check("published_interaction_recomputes_from_cells",
                all(_close(contrast.get(key), value) for key, value in expected.items()),
                expected=expected, actual=contrast)
