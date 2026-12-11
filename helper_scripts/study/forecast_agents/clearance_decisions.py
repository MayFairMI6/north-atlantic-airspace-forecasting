"""SUBSTANTIVE. Run the blinded four-arm signed-clearance decision study."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from decimal import Decimal
import fcntl
from functools import lru_cache
from pathlib import Path
from threading import Event
from typing import Literal

from pydantic import BaseModel, ConfigDict, create_model

from . import clearance_decisions_profiles as profiles
from . import geometry_fresh_profiles as previous
from . import map_reading as records
from . import visual_decisions as stage_two
from . import visual_frames_render as renderer
from . import visual_sdk


OUT = stage_two.lab.lab.ROOT / "outputs/forecast_pilot/astra_clearance_decisions_v1"
ARMS = {
    "luna_map": ("gpt-6-luna", "low", False),
    "luna_clearance": ("gpt-6-luna", "low", True),
    "astra_map": ("gpt-6.2-astra", "medium", False),
    "astra_clearance": ("gpt-6.2-astra", "medium", True),
}
OUTPUT_CAP = 4096
INPUT_PLANNING_TOKENS = 32768
CALLS_PER_PROFILE = 14
QUESTION = (
    "Which two distinct candidates would best represent the eight-scenario mean signed interaction? "
    "Classify all eight candidate forecast regions for intersection with the displayed meridian "
    "at issue. Complete every named candidate field and cite its issue frame. Explain how the issue-time "
    "evidence informs the recommendation and where it leaves uncertainty."
)
ADVISOR_INSTRUCTIONS = (
    "Advise a research analyst using the supplied evidence. Classify each candidate in the required "
    "candidate-named field. A closed forecast outline that touches or spans the meridian intersects it. "
    "Compare each region with the meridian in the matching wind's issue frame. When signed clearance "
    "is supplied, a positive value means separate, a zero value means tangency, and a negative value "
    "means it spans the line. This describes issue-time forecast geometry. The realized future "
    "positions, maneuver realization, interaction values and representativeness are sealed. "
    "Return two distinct exact candidate IDs and a short rationale."
)


class Intersection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    value: Literal["intersects", "separate"]


@lru_cache(maxsize=1)
def roster():
    return tuple(aircraft["id"] for aircraft in stage_two.lab.lab._protocol()["aircraft"])


@lru_cache(maxsize=1)
def advice_schema():
    # A fixed property per candidate prevents missing, repeated, substituted
    # or extra candidate IDs in provider-validated structured responses.
    fields = {}
    for wind in stage_two.lab.lab.WEATHERS:
        label = wind.title() + "IssueIntersection"
        issue_frame = f"{wind}_{stage_two.lab.lab.ISSUE_S}"
        claim = create_model(label, __base__=Intersection, frame_id=(Literal[issue_frame], ...))
        fields.update({f"{plane}_{wind}": (claim, ...) for plane in roster()})
    classifications = create_model("RegionIntersectionClassifications",
                                   __config__=ConfigDict(extra="forbid", strict=True), **fields)
    return create_model("ClearanceRecommendation", __base__=stage_two.Proposal,
                        intersections=(classifications, ...))


def arm_order(profile_index):
    names = tuple(ARMS)
    return [names[(offset + profile_index) % len(names)] for offset in (0, 1, 3, 2)]


def protocol():
    source = [
        Path(__file__), Path(profiles.__file__), Path(stage_two.__file__), Path(stage_two.lab.__file__),
        Path(stage_two.lab.lab.__file__), Path(stage_two.lab.benchmark.__file__),
        Path(stage_two.replay.__file__), Path(stage_two.scoring.__file__), Path(renderer.__file__),
        Path(visual_sdk.__file__),
    ]
    usage = {}
    for model, call_count in ((stage_two.GENERAL_MODEL, 144), ("gpt-6.2-astra", 24)):
        _, _, _, highest_standard_input_rate, output_rate = visual_sdk._PRICES[model]
        usage[model] = {
            "planned_calls": call_count,
            "planning_allowance_usd_per_call": (
                INPUT_PLANNING_TOKENS * highest_standard_input_rate + OUTPUT_CAP * output_rate
            ) / 1_000_000_000,
        }
    return {
        "profiles": profiles.registered_profiles(),
        "profile_order": list(profiles.TRIALS),
        "arms": {arm: {"advisor_model": model, "reasoning_effort": effort, "signed_clearance": treatment}
                 for arm, (model, effort, treatment) in ARMS.items()},
        "condition_order": {case: arm_order(i) for i, case in enumerate(profiles.TRIALS)},
        "lead_model": stage_two.GENERAL_MODEL,
        "lead_reasoning_effort": stage_two.GENERAL_EFFORT,
        "rounds_per_profile": 1,
        "consultations_per_decision": 1,
        "proposals": "Two independent roles with a common frozen menu. Both proposals shared by all four leads and advisors.",
        "question": QUESTION, "goal": stage_two.GOAL, "advisor_instructions": ADVISOR_INSTRUCTIONS,
        "clock": stage_two.lab.lab.CLOCK,
        "map_report_clocks_s": list(stage_two.lab.EVIDENCE_TIMES_S),
        "blinding": "Seal all 48 final choices and verify all receipts offline before opening any outcome panel.",
        "scope": "Twelve fixed-clock synthetic Bluebird profiles, six per boundary, fresh from the original operating range, with no class balancing.",
        "treatment": "Exactly the signed issue-region clearance per candidate in kilometres, supplied only to the advisor, with identical image bytes and order.",
        "primary_loss": "Absolute selected-pair minus full-panel mean signed gap-by-turn interaction in kilometres.",
        "comparators": "All 16 equally likely cross-wind pairs, all 28 equally likely distinct pairs, and best attainable pair as oracle reference.",
        "inference": "Within-profile factorial contrasts. Exploratory sign tests and profile-stratified bootstrap intervals.",
        "provider_call_budget": {
            "rounds_per_profile": 1, "per_proposal": 1, "per_decision_excluding_proposals": 3,
            "per_profile": CALLS_PER_PROFILE, "total": 168, "max_parallel_workflows": 6,
            "max_output_tokens_per_provider_call": OUTPUT_CAP,
            "input_tokens_per_call_planning_basis": INPUT_PLANNING_TOKENS,
            "pricing_verified_on": visual_sdk._PRICING_DATE,
            "pricing_source": visual_sdk._PRICING_URL,
            "provider_pricing_allowance_by_model": usage,
            "total_planning_allowance_usd": sum(r["planned_calls"] * r["planning_allowance_usd_per_call"]
                                                for r in usage.values()),
            "accounting": "Fixed provider-call and output-token limits. Dollar planning allowance uses the highest short-context standard input rate plus the full output cap. Actual charge estimates use returned counts.",
        },
        "source_sha256": {path.name: records.digest(path) for path in source},
        "schemas": {"proposal": stage_two.Proposal.model_json_schema(), "decision": stage_two.Decision.model_json_schema(),
                    "advice": advice_schema().model_json_schema()},
    }


def signed_clearance(cases):
    result = []
    for wind in stage_two.lab.lab.WEATHERS:
        case = cases[wind]
        issue = case["frames"][-1]
        if issue["clock_s"] != case["issue_s"]:
            raise ValueError("A region requires its issue-time frame")
        for region in case["regions"]:
            # The approved canonical geometry stores projected kilometres at
            # six decimals. Decimal arithmetic preserves its exact tangencies.
            distance = abs(Decimal(str(region["center_east_km"])) - Decimal(str(case["boundary_east_km"])))
            clearance = distance - Decimal(str(region["east_radius_km"]))
            result.append({"candidate_id": region["region_id"], "frame_id": issue["frame_id"],
                           "signed_clearance_km": float(clearance)})
    return sorted(result, key=lambda item: item["candidate_id"])


def _input_assets(out, case_id, render_missing):
    folder = out / "inputs" / case_id
    if render_missing:
        lab = profiles.stage_two()
        cases = {wind: lab.public_geometry(case_id, wind) for wind in stage_two.lab.lab.WEATHERS}
        menu = lab.menu(case_id)
        records.commit(folder / "geometry.json", cases)
        records.commit(folder / "menu.json", menu)
        records.commit(folder / "clearance.json", signed_clearance(cases))
    else:
        cases = records.read(folder / "geometry.json")
        menu = records.read(folder / "menu.json")
    exact = records.read(folder / "clearance.json")
    expected = set(advice_schema().model_json_schema()["$defs"]["RegionIntersectionClassifications"]["required"])
    if (expected != {item["candidate_id"] for item in menu["candidates"]} or len(menu["candidates"]) != 8
            or exact != signed_clearance(cases) or len(exact) != 8
            or expected != {item["candidate_id"] for item in exact}):
        raise ValueError(f"Invalid candidate or clearance data in {case_id}")
    paths = []
    for wind in stage_two.lab.lab.WEATHERS:
        for frame in cases[wind]["frames"]:
            path = folder / f"{frame['frame_id']}.png"
            if render_missing and not path.is_file():
                renderer.render_frame(cases[wind], frame["frame_id"], path)
            paths.append(path)
    return {
        "image_files": [str(path.relative_to(out)) for path in paths],
        "hashes": {str(path.relative_to(out)): records.digest(path)
                   for path in [*paths, *(folder / name for name in ("geometry.json", "menu.json", "clearance.json"))]},
    }


def prepare(out):
    if records.digest(Path(renderer.__file__)) != previous.APPROVED_RENDERER_SHA256:
        raise ValueError("The approved Stage 2 renderer changed")
    records.commit(out / "protocol.json", protocol())
    inputs = out / "input_manifest.json"
    if not inputs.exists():
        assets = {}
        for case_id in profiles.TRIALS:
            assets[case_id] = _input_assets(out, case_id, render_missing=True)
            print(case_id, "issue evidence prepared", flush=True)
        records.commit(inputs, assets)
    return verify_inputs(out)


def verify_inputs(out):
    saved = records.read(out / "protocol.json")
    if saved != protocol():
        raise ValueError("The registered protocol or source code changed")
    inputs = records.read(out / "input_manifest.json")
    check = {case_id: _input_assets(out, case_id, render_missing=False) for case_id in profiles.TRIALS}
    if inputs != check:
        raise ValueError("The frozen issue evidence changed")
    return saved, inputs


def consultation_turn(out, case_id, arm, assets, menu, cases, exact, proposals):
    model, effort, use_clearance = ARMS[arm]
    turn = stage_two._condition_turn(
        out, case_id, 1, "mandatory", "ordered_maps",
        {"specialist_model": model, "specialist_reasoning_effort": effort, "public_inputs": {case_id: assets}},
        menu, proposals, cases,
    )
    common_advice = turn.advisor.prompt + f"\n\nIndependent proposals:\n{stage_two._json(proposals)}"
    evidence = ("\n\nExact projected signed clearances to the displayed meridian at issue, in kilometres:\n"
                + stage_two._json(exact)) if use_clearance else ""
    advisor = replace(turn.advisor, instructions=ADVISOR_INSTRUCTIONS, output_type=advice_schema(),
                      max_output_tokens=OUTPUT_CAP, fixed_question=QUESTION, prompt=common_advice + evidence)
    return replace(turn, request_id=f"clearance-decisions-v1:{case_id}:{arm}", advisor=advisor,
                   prompt=turn.prompt.replace(stage_two.QUESTION, QUESTION), max_output_tokens=OUTPUT_CAP)


def _load_turn(folder, turn, dispatch, stop):
    path = stage_two._receipt_path(folder, turn.request_id)
    if dispatch:
        if stop.is_set():
            raise InterruptedError("Another profile stopped dispatch")
        receipt = visual_sdk.VisualAgentsSDK(receipt_dir=folder / "api").run(turn)
    else:
        receipt = records.read(path)
    # The common verification uses the equivalent original fixed question.
    # Verify this study's fixed-question hash before giving it that adapter.
    request = receipt["request"]
    if turn.advisor:
        if request["advisor"]["fixed_question_sha256"] != stage_two._hash_text(QUESTION):
            raise ValueError("Receipt does not match the study's consultation question")
        request = {**request, "advisor": {**request["advisor"],
                   "fixed_question_sha256": stage_two._hash_text(stage_two.QUESTION)}}
    specifications = [(request, turn)]
    if turn.advisor:
        specifications.append((request["advisor"], turn.advisor))
    for metadata, spec in specifications:
        if metadata["output_schema_sha256"] != stage_two._hash_text(
                stage_two._json(visual_sdk._output_schema(spec).json_schema())):
            raise ValueError("Receipt does not match the registered response schema")
    if receipt["estimated_cost_usd"] is None:
        raise ValueError(f"Receipt lacks complete provider usage and pricing: {turn.request_id}")
    answer = stage_two._verify_turn({**receipt, "request": request}, turn)
    return receipt, answer, records.digest(path)


def _shared_proposals(out, case_id, menu, dispatch, stop):
    folder = out / "runs" / case_id / "proposals"
    choices, receipts = {}, []
    for role in stage_two.ROLE_INSTRUCTIONS:
        turn = replace(stage_two._proposal_turn(case_id, 1, role, menu), max_output_tokens=OUTPUT_CAP,
                       request_id=f"clearance-decisions-v1:{case_id}:proposal:{role}")
        receipt, answer, digest = _load_turn(folder, turn, dispatch, stop)
        stage_two._pair(answer["first"], answer["second"], menu)
        choices[role] = answer
        receipts.append({"request_id": turn.request_id, "receipt_sha256": digest,
                         "elapsed_s": receipt["elapsed_s"], "estimated_cost_usd": receipt["estimated_cost_usd"],
                         "provider_calls": receipt["provider_calls"]})
    saved = {"case_id": case_id, "round": 1, "proposals": choices, "receipts": receipts}
    records.commit(folder / "proposals.json", saved)
    return saved


def _decision(out, case_id, arm, turn, menu, proposals, dispatch, stop):
    folder = out / "runs" / case_id / arm
    receipt, answer, digest = _load_turn(folder, turn, dispatch, stop)
    final = stage_two._pair(answer["final_first"], answer["final_second"], menu)
    provisional = stage_two._pair(answer["provisional_first"], answer["provisional_second"], menu)
    advisor, = receipt["advisor_calls"]
    if advisor["status"] != "completed" or advisor["tool_name"] != turn.advisor.tool_name or advisor["question_sent"] != QUESTION:
        raise ValueError("Expected one completed consultation with the fixed question")
    reply = advice_schema().model_validate(advisor["output"]).model_dump()
    stage_two._pair(reply["first"], reply["second"], menu)
    args = advisor["arguments"]
    if set(provisional) != {args["provisional_first"], args["provisional_second"]}:
        raise ValueError("The provisional pair differs from the consultation arguments")
    record = {
        "case_id": case_id, "arm": arm, "round": 1, "request_id": turn.request_id,
        "receipt_sha256": digest, "proposals_sha256": stage_two._hash_text(stage_two._json(proposals["proposals"])),
        "provisional_pair": provisional, "final_pair": final, "rationale": answer["rationale"],
        "changed_mind": set(final) != set(provisional),
        "consultation": {"arguments": args, "question_sent": advisor["question_sent"],
                         "tool_call_id": advisor["tool_call_id"], "reply": reply},
        "provider_calls": len(receipt["provider_calls"]),
        "elapsed_s": receipt["elapsed_s"], "estimated_cost_usd": receipt["estimated_cost_usd"],
        "attributed_elapsed_s": stage_two._attributed(receipt, proposals, "elapsed_s"),
        "attributed_estimated_cost_usd": stage_two._attributed(receipt, proposals, "estimated_cost_usd"),
    }
    records.commit(folder / "decision.json", record)
    return record


def freeze(out, dispatch, workers=4):
    if workers not in range(1, 7):
        raise ValueError("Use between one and six workers")
    saved, assets = verify_inputs(out)
    frozen_path = out / "frozen_choices.json"
    if dispatch and (out / "panels").exists() and not frozen_path.is_file():
        raise ValueError("Outcome files already exist before a complete recorded freeze")
    stop = Event()

    def run_profile(case_id):
        try:
            folder = out / "inputs" / case_id
            menu = records.read(folder / "menu.json")
            cases = records.read(folder / "geometry.json")
            exact = records.read(folder / "clearance.json")
            shared = _shared_proposals(out, case_id, menu, dispatch, stop)
            decisions = {}
            for arm in saved["condition_order"][case_id]:
                turn = consultation_turn(out, case_id, arm, assets[case_id], menu, cases, exact, shared["proposals"])
                decisions[arm] = _decision(out, case_id, arm, turn, menu, shared, dispatch, stop)
                if dispatch:
                    print(case_id, arm, "choice recorded", flush=True)
            return {"proposals": shared, "decisions": decisions}
        except Exception:
            stop.set()
            raise

    completed = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        work = {pool.submit(run_profile, case_id): case_id for case_id in profiles.TRIALS}
        for job in as_completed(work):
            if job.exception() is not None and isinstance(job.exception(), InterruptedError):
                continue
            completed[work[job]] = job.result()
    if set(completed) != set(profiles.TRIALS) or any(set(item["decisions"]) != set(ARMS) for item in completed.values()):
        raise ValueError("The comparison is incomplete. Outcome panels remain sealed.")
    if any(sum(choice["provider_calls"] for choice in item["decisions"].values()) +
           sum(len(proposal["provider_calls"]) for proposal in item["proposals"]["receipts"]) != CALLS_PER_PROFILE
           for item in completed.values()):
        raise ValueError("Provider call count differs from the study budget")
    selections = {
        "protocol_sha256": records.digest(out / "protocol.json"),
        "input_manifest_sha256": records.digest(out / "input_manifest.json"),
        "profiles": {case_id: completed[case_id] for case_id in profiles.TRIALS},
    }
    records.commit(frozen_path, selections)
    return selections


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "verify", "score"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / ".study.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == "prepare":
            prepare(args.out)
        elif args.action == "run":
            freeze(args.out, dispatch=True, workers=args.workers)
        elif args.action == "verify":
            if not (args.out / "frozen_choices.json").is_file():
                raise ValueError("Complete choice freeze required for offline verification")
            freeze(args.out, dispatch=False, workers=args.workers)
        else:
            from .clearance_decisions_score import score

            score(args.out, args.workers)


if __name__ == "__main__":
    main()
