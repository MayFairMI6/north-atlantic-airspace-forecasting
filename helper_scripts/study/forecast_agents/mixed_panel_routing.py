"""SUBSTANTIVE. Run and seal the paired selective-Astra scenario-selection study."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
import fcntl
from inspect import getsource
from pathlib import Path
from threading import Event

from . import clearance_challenge as rendering
from . import clearance_decisions as clearance
from . import geometry_router as router
from . import map_reading as records
from . import mixed_panel_inputs as inputs
from . import mixed_panel_profiles as profiles
from . import visual_decisions as stage_two
from . import visual_sdk as sdk


OUT = inputs.OUT
ARMS = ("luna_only", "selective_astra")
LUNA = ("gpt-6-luna", "low")
ASTRA = ("gpt-6.2-astra", "medium")
MAX_PROFILES = 8
MAX_CALLS = MAX_PROFILES * 6
MAX_TOKENS = 4096
MAP_QUESTION = (
    "Classify all eight closed forecast regions as intersects or separate for the displayed meridian "
    "at issue. Use the issue frame for the candidate's matching wind. Tangency counts as intersection. "
    "Use the ordered maps and shared proposals to recommend two distinct exact candidate IDs. "
    "Explain why this pair might represent the panel, including what the issue evidence leaves uncertain."
)
MAP_INSTRUCTIONS = (
    "Act as an independent aviation map reader. Distinguish flight positions and forecast region outlines. "
    "Complete every required candidate-named field with its matching issue frame. Treat unknown future "
    "positions and score values as sealed. Return one brief reasoned pair recommendation."
)
FINAL_INSTRUCTIONS = (
    "You own the final pair in this simulated study. Use the exact signed-clearance check as authoritative "
    "for classifying every region, including if a map reader differs. A negative value spans the meridian, "
    "zero touches it, and a positive value is separate. A region intersection neither confirms "
    "a realized crossing nor determines the signed report-gap-by-turn interaction. Integrate the independent "
    "proposals and any map-reading recommendations. Pick two different exact candidate IDs and explain why "
    "they might approximate the panel interaction, keeping your rationale brief. Complete all eight "
    "classifications using their issue-frame IDs."
)


def arm_order(index):
    return ARMS if index % 2 == 0 else tuple(reversed(ARMS))


def protocol(out, manifest):
    sources = (
        Path(__file__), Path(inputs.__file__), Path(profiles.__file__),
        Path(clearance.__file__), Path(rendering.__file__), Path(stage_two.__file__),
        Path(stage_two.lab.__file__), Path(stage_two.lab.lab.__file__), Path(stage_two.replay.__file__),
        Path(stage_two.scoring.__file__), Path(sdk.__file__),
        stage_two.lab.lab.ROOT / "scripts/simulate_oceanic_twin_cadence.py",
        stage_two.lab.lab.ROOT / "scripts/run_jfk_weather_scenarios.py",
        Path(inputs.renderer.__file__), Path(records.__file__),
    )
    return {
        "study": "paired mixed-panel scenario selection with selective Astra review",
        "manifest_sha256": records.digest(out / "input_manifest.json"),
        "grid_registration_sha256": records.digest(out / "grid_registration.json"),
        "profile_order": manifest["profile_order"],
        "profile_conditions": {case_id: profiles.specification()[case_id] for case_id in manifest["profile_order"]},
        "arm_order": {case_id: list(arm_order(index)) for index, case_id in enumerate(manifest["profile_order"])},
        "clock": stage_two.lab.lab.CLOCK,
        "map_report_clocks_s": list(stage_two.lab.EVIDENCE_TIMES_S),
        "forecast_method": stage_two.lab.FLOW,
        "selection": inputs.SELECTION,
        "scoring": {
            "primary": "Absolute gap between a selected pair's mean signed report-gap by turn interaction and the full eight-candidate panel mean, km.",
            "contrast": "Selective Astra minus Luna only, paired within profile. Negative favors selective Astra.",
            "secondary": "Per-reader and final geometry confusion counts and routed-profile outcomes are descriptive.",
            "baselines": "Exact expected loss over all 16 cross-wind or all 28 distinct pairs, and the best attainable pair after unblinding.",
            "uncertainty": "Exact enumeration of 4^4 paired resamples per boundary, exact two-sided sign test excluding ties. Exploratory.",
            "blinding": "All 16 final choices and request receipts are verified and frozen before the first hidden panel is generated.",
        },
        "common_evidence": "Identical image bytes and order, profile menu, two independent proposals and first Luna map-only read. Both final Luna analysts receive the identical exact signed clearance for each candidate.",
        "routing": "One independent Astra map-only reply if any Luna map classification disagrees with signed geometry or any region is within the native archived ambiguity band. The selective final Luna analyst receives the Astra reply. When there is no trigger the same Luna answer serves both arms.",
        "reading_model": list(LUNA), "review_model": list(ASTRA), "analyst_model": list(LUNA),
        "pricing": {"url": sdk._PRICING_URL, "rate_date": sdk._PRICING_DATE},
        "maximum_calls": MAX_CALLS, "maximum_calls_per_case": 6, "maximum_output_tokens_per_call": MAX_TOKENS,
        "map_question": MAP_QUESTION, "map_instructions": MAP_INSTRUCTIONS,
        "final_instructions": FINAL_INSTRUCTIONS, "selection_goal": stage_two.GOAL,
        "schemas": {"proposal": stage_two.Proposal.model_json_schema(),
                    "map_reader_and_final_analyst": clearance.advice_schema().model_json_schema()},
        "source_sha256": {source.name: records.digest(source) for source in sources},
        "route_function_sha256": stage_two._hash_text(getsource(router.route_decision)),
    }


def _one(out, case_id, turn, dispatch, stop):
    folder = out / "runs" / case_id
    receipt, answer, digest = stage_two._read_or_run(folder, turn, dispatch, stop)
    request = receipt["request"]
    if request["output_schema_sha256"] != stage_two._hash_text(stage_two._json(sdk._output_schema(turn).json_schema())):
        raise ValueError("Response schema differs from the frozen turn")
    call, = receipt["provider_calls"]
    if receipt["estimated_cost_usd"] is None or call["estimated_cost_usd"] != receipt["estimated_cost_usd"]:
        raise ValueError("A completed request lacks auditable token-priced usage")
    path = stage_two._receipt_path(folder, turn.request_id)
    return answer, {
        "request_id": turn.request_id, "receipt_path": str(path.relative_to(out)),
        "receipt_sha256": digest, "model": call["model"], "usage": call["token_counts"],
        "provider_request_id": call["openai_request_id"], "provider_response_id": call["response_id"],
        "estimated_cost_usd": receipt["estimated_cost_usd"], "elapsed_s": receipt["elapsed_s"],
    }


def _turn(case_id, label, prompt, instructions, model, images):
    return sdk.VisualTurn(request_id=f"mixed-panel-v1:{case_id}:{label}", agent_name=label,
                          instructions=instructions, prompt=prompt, output_type=clearance.advice_schema(),
                          model=model[0], reasoning_effort=model[1], max_output_tokens=MAX_TOKENS,
                          image_paths=images)


def _decision(out, case_id, turn, menu, dispatch, stop):
    answer, receipt = _one(out, case_id, turn, dispatch, stop)
    pair = stage_two._pair(answer["first"], answer["second"], menu)
    return {"pair": pair, "answer": answer, "receipt": receipt}


def _verify_claim(reply, geometry):
    key = geometry["candidate_id"]
    claim = reply["answer"]["intersections"][key]
    if claim["frame_id"] != geometry["frame_id"]:
        raise ValueError(f"Mismatched issue frame for {key}")
    return claim["value"] == "intersects"


def _eligible_routes(exact, luna, astra=None):
    rows = []
    for evidence in exact:
        luna_label = _verify_claim(luna, evidence)
        args = {"signed_clearance_km": evidence["signed_clearance_km"],
                "pixels_per_km": evidence["pixels_per_km"], "luna_intersects": luna_label}
        initial = router.route_decision(**args)
        astra_label = _verify_claim(astra, evidence) if astra else None
        route = router.route_decision(**args, astra_intersects=astra_label) if initial["escalate"] else initial
        if route["geometry_intersects"] != evidence["geometry_intersects"] or route["verified_intersects"] != evidence["geometry_intersects"]:
            raise ValueError("The routing and numeric clearance disagree")
        rows.append({**evidence, **route, "luna_intersects": luna_label, "astra_intersects": astra_label})
    return rows


def run_profile(out, case_id, index, manifest, dispatch, stop):
    folder = out / "inputs" / case_id
    menu = records.read(folder / "menu.json")
    geometry = records.read(folder / "geometry.json")
    exact = records.read(folder / "clearance.json")
    images = tuple(out / name for name in manifest["profiles"][case_id]["image_files"])
    frames = [frame["frame_id"] for wind in inputs.WINDS for frame in geometry[wind]["frames"]]
    proposals = {}
    for role in stage_two.ROLE_INSTRUCTIONS:
        turn = replace(stage_two._proposal_turn(case_id, 1, role, menu),
                       request_id=f"mixed-panel-v1:{case_id}:proposal:{role}")
        proposals[role] = _decision(out, case_id, turn, menu, dispatch, stop)
    shared = stage_two._json({role: row["answer"] for role, row in proposals.items()})
    common_prompt = (
        f"{stage_two.GOAL}\n\nProfile menu:\n{stage_two._json(menu)}\n\n"
        f"Ordered map frames grouped by wind:\n{stage_two._json(frames)}\n\nIndependent proposals:\n{shared}"
    )
    reader_prompt = f"{common_prompt}\n\n{MAP_QUESTION}"
    luna = _decision(out, case_id, _turn(case_id, "luna_map_reader", reader_prompt, MAP_INSTRUCTIONS, LUNA, images),
                     menu, dispatch, stop)
    initial = _eligible_routes(exact, luna)
    needs_review = any(item["escalate"] for item in initial)
    astra = None
    if needs_review:
        astra = _decision(out, case_id, _turn(case_id, "astra_map_reader", reader_prompt, MAP_INSTRUCTIONS, ASTRA, images),
                          menu, dispatch, stop)
    routes = _eligible_routes(exact, luna, astra)
    final_check = [{key: row[key] for key in ("candidate_id", "frame_id", "signed_clearance_km", "geometry_intersects")}
                   for row in exact]
    core_prompt = (f"{common_prompt}\n\nFirst independent map-reader recommendation:\n{stage_two._json(luna['answer'])}"
                   f"\n\nExact issue-time signed clearances, in kilometres, with verified intersections:\n"
                   f"{stage_two._json(final_check)}")
    final = {}
    order = arm_order(index) if needs_review else (ARMS[0],)
    for arm in order:
        prompt = core_prompt
        if arm == ARMS[1]:
            prompt += f"\n\nSecond independent map-reader recommendation:\n{stage_two._json(astra['answer'])}"
        final[arm] = _decision(out, case_id, _turn(case_id, arm, prompt, FINAL_INSTRUCTIONS, LUNA, images),
                               menu, dispatch, stop)
        final[arm]["shared_without_escalation"] = False
    if not needs_review:
        final[ARMS[1]] = {**final[ARMS[0]], "shared_without_escalation": True}
    return {
        "case_id": case_id, "boundary_id": menu["boundary_id"], "proposals": proposals,
        "luna": luna, "astra": astra, "routed": needs_review, "routes": routes, "final": final,
        "actual_final_call_order": list(order), "common_final_prompt_sha256": stage_two._hash_text(core_prompt),
        "common_clearance_check_sha256": stage_two._hash_text(stage_two._json(final_check)),
    }


def _all_receipts(profile):
    runs = [*profile["proposals"].values(), profile["luna"]]
    if profile["astra"]:
        runs.append(profile["astra"])
    runs.extend(row for row in profile["final"].values() if not row["shared_without_escalation"])
    return [row["receipt"] for row in runs]


def freeze(out, *, dispatch, workers):
    manifest = inputs.verify_inputs(out)
    registered = protocol(out, manifest)
    if records.read(out / "protocol.json") != registered:
        raise ValueError("The declared protocol or source bytes changed")
    freeze_path = out / "frozen_choices.json"
    if not dispatch and not freeze_path.is_file():
        raise ValueError("The paired study has no complete choice freeze")
    ids = manifest["profile_order"]
    if len(ids) != MAX_PROFILES or len(set(ids)) != MAX_PROFILES:
        raise ValueError("Eight distinct panel profiles are required")
    stop = Event()
    rows = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(run_profile, out, case_id, index, manifest, dispatch, stop): case_id
                for index, case_id in enumerate(ids)}
        try:
            for job in as_completed(jobs):
                case_id = jobs[job]
                rows[case_id] = job.result()
                if dispatch:
                    row = rows[case_id]
                    print(f"{case_id}: paired choices recorded, Astra review {row['routed']}", flush=True)
        except BaseException:
            stop.set()
            for job in jobs:
                job.cancel()
            raise
    receipts = [item for case_id in ids for item in _all_receipts(rows[case_id])]
    if len(receipts) > MAX_CALLS or len({row["request_id"] for row in receipts}) != len(receipts):
        raise ValueError("Study receipt count exceeds its fixed request set or contains repeated requests")
    unexpected = {str(path.relative_to(out)) for path in (out / "runs").glob("*/api/*.json")} - {
        row["receipt_path"] for row in receipts
    }
    if unexpected:
        raise ValueError("Unexpected provider receipts exist in the study directory")
    result = {"profile_order": ids, "protocol_sha256": records.digest(out / "protocol.json"),
              "profiles": {case_id: rows[case_id] for case_id in ids}, "calls": len(receipts),
              "estimated_cost_usd": sum(row["estimated_cost_usd"] for row in receipts)}
    records.commit(freeze_path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "dispatch", "verify"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "prepare":
            manifest = inputs.prepare_inputs(args.out, args.workers)
            records.commit(args.out / "protocol.json", protocol(args.out, manifest))
        else:
            result = freeze(args.out, dispatch=args.action == "dispatch", workers=args.workers)
            print(f"Verified paired choices for {len(result['profiles'])} profiles and {result['calls']} calls", flush=True)


if __name__ == "__main__":
    main()
