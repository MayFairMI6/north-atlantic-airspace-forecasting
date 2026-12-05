"""SUBSTANTIVE. Run the gated Stage 2 crossed study and freeze its decisions."""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import re
from threading import Event
from typing import Literal

from pydantic import BaseModel, ConfigDict

from . import map_reading as stage_one
from . import visual_decisions_lab as lab
from . import visual_decisions_score as scoring
from . import visual_frames as replay


OUT = lab.lab.ROOT / "outputs/forecast_pilot/atlantic_visual_decisions_v1"
ROUNDS = (1, 2)
GENERAL_MODEL = "gpt-6-luna"
GENERAL_EFFORT = "low"
OUTPUT_CAP = 2048
ROLE_INSTRUCTIONS = {
    "scenario": "Independently propose a representative pair from the scenario-design perspective. Consider geometry and wind coverage.",
    "surveillance": "Independently propose a representative pair from the observation-design perspective. Consider matched clock coverage and uncertainty.",
}
GOAL = (
    "Select two different candidate IDs whose mean signed forecast interaction will best represent the equally "
    "weighted mean of all eight candidates in this simulated profile. The primary loss is the absolute difference "
    "between these means in kilometres. You may choose two from the same wind, or one from each. The signed "
    "interaction is the long-minus-short report-gap horizontal-error penalty for a planned 20-degree turn after "
    "issue, minus the matching penalty for the straight route. The eight candidate interactions are sealed. "
    "A large absolute interaction is not the goal. Distinguish issue-time evidence and predictions from observations at the target."
)
QUESTION = (
    "Which two distinct candidates would you choose to represent the eight-scenario mean signed interaction? "
    "Identify at least one relevant geometric observation from the issue-time evidence with its frame ID and "
    "candidate ID. Explain how it bears on your recommendation and what the frames leave uncertain."
)
SPECIALIST_INSTRUCTIONS = (
    "You advise a research analyst on scenario selection. Use the candidate IDs exactly as provided. Provide a "
    "short recommendation and one to three structured claims grounded in the supplied frames. For boundary_side, "
    "use west, east or on_boundary from the candidate aircraft's marker in the cited frame. For distance_trend, "
    "use toward, away, unchanged or indeterminate over the same wind's ordered reports through the cited "
    "frame. For forecast_intersection, use intersects or separate and cite the issue frame. An outline is a "
    "forecast region and a tangency counts as an intersection. Use the same wind group when looking up a "
    "candidate. The three samples per wind stop at issue. The issue forecast regions use the first timing "
    "pair's short-gap clock and a fixed source seed. Future geometry, maneuver realization, interaction "
    "values and representativeness are not observed. Cite what you can check and describe limits."
)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    first: str
    second: str
    rationale: str


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    feature: Literal["boundary_side", "distance_trend", "forecast_intersection"]
    candidate_id: str
    frame_id: str
    value: Literal["west", "east", "on_boundary", "toward", "away", "unchanged", "indeterminate", "intersects", "separate"]


class Recommendation(Proposal):
    claims: list[Claim]


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provisional_first: str
    provisional_second: str
    final_first: str
    final_second: str
    rationale: str


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash_text(value):
    return sha256(value.encode()).hexdigest()


def _receipt_path(folder, request_id):
    return folder / "api" / f"{_hash_text(request_id)}.json"


def _stage_one_gate(path):
    """Reverify Stage 1 inputs and receipt-backed gate before every gated action."""
    if not (path / "gate.json").is_file():
        raise RuntimeError("Stage 2 remains sealed until Stage 1 produces a reviewed, passing gate")
    stored = stage_one.read(path / "gate.json")
    if stage_one.read(path / "protocol.json") != stage_one.protocol(path):
        raise ValueError("Stage 1 inputs differ from their frozen protocol")
    gate = stage_one.apply_gate(path)
    if gate != stored:
        raise ValueError("The saved Stage 1 gate differs from its independent verification")
    winner = gate.get("selected_model")
    winner_result = gate.get("models", {}).get(winner, {})
    if (winner not in stage_one.MODELS or gate.get("n_cases") != 12 or gate.get("threshold") != 10
            or winner_result.get("passed") is not True or winner_result.get("correct_sequence_cases", 0) < 10
            or winner_result.get("future_leak_claims") != 0):
        raise RuntimeError("Stage 2 requires a passing Stage 1 ordered-map reader")
    return {"specialist_model": winner, "specialist_reasoning_effort": stage_one.MODELS[winner],
            "stage_one_gate_sha256": stage_one.digest(path / "gate.json")}


def _condition_order(profile_index, round_id):
    # Balanced Latin square: every condition appears equally at each position
    # across all 12 profiles in either round. Reverse the within-row order in R2.
    order = (0, 1, 3, 2)
    cells = [scoring.ARMS[(index + profile_index) % len(scoring.ARMS)] for index in order]
    return cells if round_id == 1 else list(reversed(cells))


def preregistration():
    sources = (Path(__file__), Path(lab.__file__), Path(scoring.__file__), Path(replay.__file__),
               Path(lab.benchmark.__file__), Path(lab.lab.__file__))
    return {
        "profiles": lab.preregistered_profiles(), "profile_order": list(lab.TRIALS), "rounds": list(ROUNDS),
        "cells": [list(arm) for arm in scoring.ARMS],
        "condition_order": {case_id: {str(round_id): [list(arm) for arm in _condition_order(index, round_id)]
                                     for round_id in ROUNDS}
                            for index, case_id in enumerate(lab.TRIALS)},
        "question": QUESTION, "goal": GOAL,
        "clock": lab.lab.CLOCK, "map_report_clocks_s": list(lab.EVIDENCE_TIMES_S),
        "candidate_panel": "Four aircraft under steady and gust forcing. Same clocks and turn intervention per candidate.",
        "primary_score": "Absolute difference in km between selected pair and full panel mean signed interactions.",
        "random_reference": "Enumerate the 16 equally likely choices of one steady and one gust scenario per profile.",
        "inference": "Profiles are paired blocks, averaging both proposal rounds before paired contrasts and exact sign tests.",
        "general_model": GENERAL_MODEL, "general_reasoning_effort": GENERAL_EFFORT,
        "specialist_model_rule": "Use the recorded passing Stage 1 winner in all four cells.",
        "max_output_tokens_each_provider_call": OUTPUT_CAP,
        "consultation_allowance_each_cell": 1,
        "consultation_rules": {"mandatory": "exactly one", "adaptive": "zero or one at analyst's discretion"},
        "provider_calls": {"minimum_per_decision_excluding_shared_proposals": 1,
                           "maximum_per_decision_excluding_shared_proposals": 3,
                           "shared_proposals_per_round_per_profile": len(ROLE_INSTRUCTIONS),
                           "planned_total_minimum": 240, "planned_total_maximum": 336},
        "proposal_control": "Two independent roles, with frozen proposals reused by all four cells of one profile-round.",
        "study_scope": "12 fixed-seed synthetic Bluebird profiles. Six per boundary. No live performance inference.",
        "information_order": "All 96 final selections are sealed before any hidden-panel scoring.",
        "candidate_menu_seed_rule": "stage2-menu-v1 plus case ID; one order shared within profile",
        "source_sha256": {file.name: stage_one.digest(file) for file in sources},
        "schemas": {"proposal": Proposal.model_json_schema(), "decision": Decision.model_json_schema(),
                    "recommendation": Recommendation.model_json_schema()},
    }


def _prepared_assets(directory, render_missing):
    """Make the same canonical marks available as ordered maps and numeric records."""
    manifest = {}
    for case_id in lab.TRIALS:
        case_folder = directory / "inputs" / case_id
        case_path = case_folder / "geometry.json"
        cases = None
        if render_missing:
            from .visual_frames_render import render_frame

            cases = {wind: lab.public_geometry(case_id, wind) for wind in lab.lab.WEATHERS}
            stage_one.commit(case_path, cases)
        else:
            cases = stage_one.read(case_path)
        paths = []
        for wind in lab.lab.WEATHERS:
            case = cases[wind]
            for frame in case["frames"]:
                path = case_folder / f"{frame['frame_id']}.png"
                if render_missing:
                    render_frame(case, frame["frame_id"], path)
                paths.append(str(path.relative_to(directory)))
        menu_path = case_folder / "menu.json"
        if render_missing:
            stage_one.commit(menu_path, lab.menu(case_id))
        manifest[case_id] = {"geometry_sha256": stage_one.digest(case_path), "menu_sha256": stage_one.digest(menu_path),
                             "image_files": paths, "image_sha256": [stage_one.digest(directory / path) for path in paths]}
    return manifest


def prepare(directory, gate):
    stage_one.commit(directory / "preregistration.json", preregistration())
    protocol_path = directory / "protocol.json"
    if not protocol_path.exists():
        from . import visual_frames_render, visual_sdk

        protocol = {**gate, "preregistration_sha256": stage_one.digest(directory / "preregistration.json"),
                    "public_inputs": _prepared_assets(directory, render_missing=True),
                    "render_code_sha256": stage_one.digest(Path(visual_frames_render.__file__)),
                    "sdk_code_sha256": stage_one.digest(Path(visual_sdk.__file__))}
        stage_one.commit(protocol_path, protocol)
    return _protocol(directory, gate)


def _protocol(directory, gate):
    from . import visual_frames_render, visual_sdk

    protocol = stage_one.read(directory / "protocol.json")
    sources = {"render_code_sha256": stage_one.digest(Path(visual_frames_render.__file__)),
               "sdk_code_sha256": stage_one.digest(Path(visual_sdk.__file__))}
    if (any(protocol.get(key) != value for key, value in {**gate, **sources}.items())
            or protocol["public_inputs"] != _prepared_assets(directory, render_missing=False)
            or stage_one.read(directory / "preregistration.json") != preregistration()
            or protocol["preregistration_sha256"] != stage_one.digest(directory / "preregistration.json")):
        raise ValueError("Stage 2's frozen protocol, asset files, Stage 1 gate, or source differs")
    return protocol


def _proposal_turn(case_id, round_id, role, menu):
    from .visual_sdk import VisualTurn

    return VisualTurn(
        request_id=f"visual-decision-v1:{case_id}:{round_id}:proposal:{role}", agent_name=f"{role} proposer",
        instructions=f"{ROLE_INSTRUCTIONS[role]} Use the exact candidate IDs. No peer proposals or outcomes are available.",
        prompt=f"{GOAL}\n\nProfile menu:\n{_json(menu)}", output_type=Proposal, model=GENERAL_MODEL,
        reasoning_effort=GENERAL_EFFORT, max_output_tokens=OUTPUT_CAP,
    )


def _condition_turn(directory, case_id, round_id, policy, mode, protocol, menu, proposals, cases):
    from .visual_sdk import VisualAdvisor, VisualTurn

    tool_name = "consult_atlantic_specialist"
    policy_instruction = ("Call the specialist exactly once before the final pair." if policy == "mandatory" else
                          "Call the specialist only if the proposals or their evidence leave consequential uncertainty. "
                          "If you skip consultation, retain the provisional pair as the final pair.")
    case_input = protocol["public_inputs"][case_id]
    frame_ids = [frame["frame_id"] for wind in lab.lab.WEATHERS for frame in cases[wind]["frames"]]
    advisor_prompt = (
        f"{GOAL}\n\nProfile menu:\n{_json(menu)}\n\n"
        f"The evidence is grouped by wind with ordered frame IDs {_json(frame_ids)}."
    )
    image_paths = ()
    if mode == "ordered_maps":
        image_paths = tuple(directory / path for path in case_input["image_files"])
    else:
        numeric = [
            {"frame_id": frame_id, **frame} for frame_id, frame in zip(
                frame_ids, (row for wind in lab.lab.WEATHERS for row in replay.numeric_readout(cases[wind])), strict=True,
            )
        ]
        advisor_prompt += f"\n\nTimestamped frame values in the fixed boundary projection:\n{_json(numeric)}"
    advisor = VisualAdvisor(
        agent_name="Atlantic evidence specialist", tool_name=tool_name,
        tool_description="Review the ordered issue-time evidence and recommend two representative candidates.",
        instructions=SPECIALIST_INSTRUCTIONS, output_type=Recommendation,
        model=protocol["specialist_model"], reasoning_effort=protocol["specialist_reasoning_effort"],
        max_output_tokens=OUTPUT_CAP, prompt=advisor_prompt, image_paths=image_paths, fixed_question=QUESTION,
    )
    return VisualTurn(
        request_id=f"visual-decision-v1:{case_id}:{round_id}:{policy}:{mode}", agent_name="Forecast analyst",
        instructions=("You own the final decision. Derive a provisional pair using the shared independent proposals. "
                      f"{policy_instruction} Use exact candidate IDs. If consulting, enter your two provisional "
                      "candidate IDs in the tool arguments and copy the fixed consultation question verbatim. "
                      "Keep those provisional IDs in the final record. Decide whether to retain or change the "
                      "pair using the specialist reply. A pair is unordered. Explain your decision briefly."),
        prompt=(f"{GOAL}\n\nProfile menu:\n{_json(menu)}\n\n"
                f"Independent proposals:\n{_json(proposals)}\n\nFixed consultation question:\n{QUESTION}"),
        output_type=Decision, model=GENERAL_MODEL, reasoning_effort=GENERAL_EFFORT, max_output_tokens=OUTPUT_CAP,
        advisor=advisor, advisor_choice="required" if policy == "mandatory" else "auto",
    )


def _pair(first, second, menu):
    available = {item["candidate_id"] for item in menu["candidates"]}
    if first == second or {first, second} - available:
        raise ValueError("A model returned duplicate or unknown candidate IDs")
    return [first, second]


def _verify_turn(receipt, turn):
    """Validate output eligibility and receipt roles before using a model turn."""
    if receipt["status"] != "completed" or receipt["request_id"] != turn.request_id:
        raise RuntimeError(f"Decision turn lacks a completed matching receipt: {turn.request_id}")
    request = receipt["request"]
    specs = [(request, turn, turn.image_paths)]
    if turn.advisor is not None:
        advisor_request = request["advisor"]
        if (advisor_request["choice"] != turn.advisor_choice
                or advisor_request["fixed_question_sha256"] != _hash_text(QUESTION)):
            raise ValueError("The consultation policy or fixed question differs from the plan")
        specs.append((advisor_request, turn.advisor, turn.advisor.image_paths))
    elif "advisor" in request or receipt["advisor_calls"]:
        raise ValueError("An independent proposer received an unplanned specialist")
    for metadata, spec, paths in specs:
        if (metadata["prompt_sha256"] != _hash_text(spec.prompt)
                or metadata["instructions_sha256"] != _hash_text(spec.instructions)
                or [item["sha256"] for item in metadata["images"]] != [stage_one.digest(path) for path in paths]):
            raise ValueError("A receipt does not match the frozen prompt, instructions, or ordered frame bytes")
    expected_roles = ["executor", "advisor", "executor"] if receipt["advisor_calls"] else ["executor"]
    calls = receipt["provider_calls"]
    if [call["role"] for call in calls] != expected_roles:
        raise ValueError("The SDK turn's provider call order does not match the allowed consultation")
    role_specs = dict(zip(("executor", "advisor"), specs))
    for call in calls:
        metadata, spec, _ = role_specs[call["role"]]
        actual = call.get("model") or ""
        expected_model = actual == spec.model or re.fullmatch(rf"{re.escape(spec.model)}-\d{{4}}-\d{{2}}-\d{{2}}", actual)
        if (call["status"] != "completed" or call["requested_model"] != spec.model or not expected_model
                or call["reasoning_effort"] != spec.reasoning_effort or call["max_output_tokens"] != spec.max_output_tokens
                or call.get("http_status") != 200 or not call.get("response_id") or not call.get("openai_request_id")
                or call["input_images"] != metadata["images"]):
            raise ValueError("The requested model controls lack a matching completed provider record")
    return turn.output_type.model_validate(receipt["output"]).model_dump()


def _read_or_run(folder, turn, dispatch, stop):
    path = _receipt_path(folder, turn.request_id)
    if dispatch:
        from .visual_sdk import VisualAgentsSDK

        if stop.is_set():
            raise InterruptedError("Another Stage 2 worker stopped the dispatch batch")
        receipt = VisualAgentsSDK(receipt_dir=folder / "api").run(turn)
    else:
        receipt = stage_one.read(path)
    return receipt, _verify_turn(receipt, turn), stage_one.digest(path)


def _shared_proposals(directory, case_id, round_id, menu, dispatch, stop):
    folder = directory / "runs" / case_id / f"round_{round_id}" / "proposals"
    proposals, receipts = {}, []
    for role in ROLE_INSTRUCTIONS:
        turn = _proposal_turn(case_id, round_id, role, menu)
        receipt, decision, digest = _read_or_run(folder, turn, dispatch, stop)
        _pair(decision["first"], decision["second"], menu)
        proposals[role] = decision
        receipts.append({"request_id": turn.request_id, "receipt_sha256": digest, "elapsed_s": receipt["elapsed_s"],
                         "estimated_cost_usd": receipt["estimated_cost_usd"], "provider_calls": receipt["provider_calls"]})
    record = {"case_id": case_id, "round": round_id, "proposals": proposals, "receipts": receipts}
    stage_one.commit(folder / "proposals.json", record)
    return record


def _attributed(own, proposals, field):
    shared = [item[field] for item in proposals["receipts"]]
    return None if own[field] is None or any(value is None for value in shared) else own[field] + sum(shared) / len(scoring.ARMS)


def _cell(directory, case_id, round_id, policy, mode, protocol, menu, proposals, cases, dispatch, stop):
    folder = directory / "runs" / case_id / f"round_{round_id}" / policy / mode
    turn = _condition_turn(directory, case_id, round_id, policy, mode, protocol, menu, proposals["proposals"], cases)
    receipt, decision, digest = _read_or_run(folder, turn, dispatch, stop)
    provisional = _pair(decision["provisional_first"], decision["provisional_second"], menu)
    final = _pair(decision["final_first"], decision["final_second"], menu)
    consultations = receipt["advisor_calls"]
    if len(consultations) > 1 or (policy == "mandatory" and len(consultations) != 1):
        raise ValueError("Consultation count violates the assigned treatment")
    changed = set(provisional) != set(final)
    consultation = None
    if consultations:
        advisor = consultations[0]
        if advisor["status"] != "completed" or advisor["tool_name"] != turn.advisor.tool_name:
            raise ValueError("Specialist consultation lacks a completed matched receipt")
        advice = Recommendation.model_validate(advisor["output"]).model_dump()
        _pair(advice["first"], advice["second"], menu)
        arguments = advisor["arguments"]
        tool_pair = _pair(arguments["provisional_first"], arguments["provisional_second"], menu)
        if set(tool_pair) != set(provisional):
            raise ValueError("Analyst's provisional pair after consultation differs from its tool call")
        consultation = {"question": QUESTION, "recorded_tool_question": arguments["question"],
                        "question_verbatim": arguments["question"] == QUESTION,
                        "provisional_pair": tool_pair, "reply": advice, "tool_call_id": advisor["tool_call_id"]}
    elif changed:
        raise ValueError("The analyst reported a changed pair without consultation")
    result = {
        "case_id": case_id, "round": round_id, "policy": policy, "modality": mode,
        "proposals_sha256": _hash_text(_json(proposals)), "request_id": turn.request_id, "receipt_sha256": digest,
        "provisional_pair": provisional, "consultation": consultation, "final_pair": final, "changed_mind": changed,
        "rationale": decision["rationale"], "cell_provider_calls": len(receipt["provider_calls"]),
        "cell_elapsed_s": receipt["elapsed_s"], "cell_estimated_cost_usd": receipt["estimated_cost_usd"],
        "shared_proposal_call_count": sum(len(item["provider_calls"]) for item in proposals["receipts"]),
        "attributed_elapsed_s": _attributed(receipt, proposals, "elapsed_s"),
        "attributed_estimated_cost_usd": _attributed(receipt, proposals, "estimated_cost_usd"),
    }
    stage_one.commit(folder / "decision.json", result)
    return result


def _profile(directory, profile_index, case_id, protocol, dispatch, stop):
    folder = directory / "inputs" / case_id
    menu = stage_one.read(folder / "menu.json")
    cases = stage_one.read(folder / "geometry.json")
    results = []
    for round_id in ROUNDS:
        proposals = _shared_proposals(directory, case_id, round_id, menu, dispatch, stop)
        for policy, mode in _condition_order(profile_index, round_id):
            results.append(_cell(directory, case_id, round_id, policy, mode, protocol, menu, proposals, cases, dispatch, stop))
    return results


def freeze_decisions(directory, protocol, dispatch=False, workers=2):
    """Resume from immutable receipts and freeze the complete crossed design."""
    stop = Event()
    ordered_cases = tuple(enumerate(lab.TRIALS))
    results = {}

    def study_profile(index, case_id):
        try:
            return _profile(directory, index, case_id, protocol, dispatch, stop)
        except Exception:
            stop.set()
            raise

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for offset in range(0, len(ordered_cases), workers):
            batch = ordered_cases[offset:offset + workers]
            work = {pool.submit(study_profile, index, case_id): case_id for index, case_id in batch}
            stopped = None
            for task in as_completed(work):
                try:
                    results[work[task]] = task.result()
                except InterruptedError as error:
                    stopped = error
            if stopped is not None:
                raise stopped
    profiles = {case_id: results[case_id] for case_id in lab.TRIALS}
    expected = Counter((round_id, *arm) for round_id in ROUNDS for arm in scoring.ARMS)
    for decisions in profiles.values():
        if Counter((item["round"], item["policy"], item["modality"]) for item in decisions) != expected:
            raise ValueError("Incomplete Stage 2 case-round design. Oracle remains sealed.")
    stage_one.commit(directory / "frozen_selections.json", {
        "protocol_sha256": stage_one.digest(directory / "protocol.json"), "selections": profiles,
    })
    return profiles


def score(directory, protocol, workers=2):
    """Verify every decision and receipt offline, then release the paired scores."""
    selection_path = directory / "frozen_selections.json"
    if not selection_path.is_file():
        raise RuntimeError("Finish and freeze every Stage 2 selection before computing the hidden panel")
    decisions = freeze_decisions(directory, protocol, workers=workers)
    profiles = []
    for case_id, records in decisions.items():
        panel = lab.hidden_panel(case_id)
        stage_one.commit(directory / "scoring" / "panels" / f"{case_id}.json", panel)
        cases = stage_one.read(directory / "inputs" / case_id / "geometry.json")
        profiles.append(scoring.score_profile(panel, records, cases))
    result = {"frozen_selections_sha256": stage_one.digest(selection_path), "profiles": profiles,
              "summary": scoring.summarize(profiles)}
    stage_one.commit(directory / "scoring" / "results.json", result)
    report = directory / "scoring" / "REPORT.md"
    pending = report.with_suffix(".tmp")
    pending.write_text(scoring.report_markdown(result, protocol["specialist_model"], GENERAL_MODEL), encoding="utf-8")
    pending.replace(report)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preregister", "prepare", "run", "score"))
    parser.add_argument("--directory", default=OUT, type=Path)
    parser.add_argument("--stage-one-directory", default=stage_one.OUT, type=Path)
    parser.add_argument("--workers", default=2, type=int)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("workers must be positive")
    args.directory.mkdir(parents=True, exist_ok=True)
    with (args.directory / ".study.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == "preregister":
            stage_one.commit(args.directory / "preregistration.json", preregistration())
            return
        gate = _stage_one_gate(args.stage_one_directory)
        protocol = prepare(args.directory, gate) if args.action == "prepare" else _protocol(args.directory, gate)
        if args.action == "run":
            profiles = freeze_decisions(args.directory, protocol, dispatch=True, workers=args.workers)
            print(f"Froze {sum(map(len, profiles.values()))} blinded decisions across {len(profiles)} profiles.")
        elif args.action == "score":
            result = score(args.directory, protocol, args.workers)
            print(json.dumps(result["summary"], indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
