"""SUBSTANTIVE. Control challenge evidence, trial ordering, and receipt verification."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
from threading import Event

from pydantic import BaseModel, ConfigDict, StrictBool, create_model

from . import clearance_challenge as challenge
from . import map_reading as records
from .visual_decisions import _read_or_run
from .visual_sdk import VisualTurn


IMAGE_DETAIL = "high"
MAX_OUTPUT_TOKENS = 4096
INSTRUCTIONS = (
    "You assess geometry on issue-time North Atlantic forecast maps. Classify each displayed forecast region. "
    "Use true when the closed forecast region touches or straddles the vertical boundary meridian. "
    "Use false when it is wholly to either side with a gap. The displayed aircraft symbol is an observed report. "
    "Identify the boundary by the labeled sectors and the region by its ellipse and legend. "
    "A geometric intersection does not establish that an aircraft will cross. Reply only with the required output."
)
CLEARANCE = (
    "\n\nAn issue-time calculator gives signed clearance in kilometres for each displayed region. "
    "This is the horizontal distance from region center to the meridian minus the projected east semi-axis. "
    "Positive clearance leaves a gap, zero touches, and negative clearance overlaps. Use the supplied values.\n"
)
# Every arm occupies each sequential position once. One group keeps all four
# conditions in the same worker. A downstream failure stops new dispatches.
ORDER = (
    (0, 1, 3, 2),
    (1, 2, 0, 3),
    (2, 3, 1, 0),
    (3, 0, 2, 1),
)


def _sha_text(value):
    return sha256(value.encode()).hexdigest()


def response_type(group, frame_ids):
    # One mandatory boolean field per image. The key cites its issue frame.
    return create_model(f"RegionJudgments{group}", __config__=ConfigDict(extra="forbid", strict=True),
                        **{frame: (StrictBool, ...) for frame in frame_ids}, __base__=BaseModel)


def _turn(out, group, arm, frame_ids, keys):
    model, effort = challenge.MODELS[arm.split("_")[0]]
    prompt = (
        f"The {len(frame_ids)} images below are in this exact frame order: {', '.join(frame_ids)}. "
        "Each issue frame shows only one forecast region, labeled Heading-aligned flow. "
        "Return one required boolean for each frame ID, classifying the forecast region in that frame. "
        "Give your best binary judgment even if the marks are visually close."
    )
    if arm.endswith("_clearance"):
        prompt += CLEARANCE + "\n".join(f"{frame}: {keys[frame]['reported_clearance_km']:+.6f} km" for frame in frame_ids)
    return VisualTurn(request_id=f"astra-clearance-challenge-v1:{group}:{arm}", agent_name="Forecast boundary assessor",
                      instructions=INSTRUCTIONS, prompt=prompt, output_type=response_type(group, frame_ids),
                      model=model, reasoning_effort=effort, max_output_tokens=MAX_OUTPUT_TOKENS,
                      image_paths=tuple(out / "frames" / f"{frame}.png" for frame in frame_ids), image_detail=IMAGE_DETAIL)


def _turn_manifest(turn, base):
    return {
        "request_id": turn.request_id,
        "model": turn.model,
        "reasoning_effort": turn.reasoning_effort,
        "max_output_tokens": turn.max_output_tokens,
        "prompt": turn.prompt,
        "prompt_sha256": _sha_text(turn.prompt),
        "instructions_sha256": _sha_text(turn.instructions),
        "image_detail": turn.image_detail,
        "image_files": [str(path.relative_to(base)) for path in turn.image_paths],
        "schema": turn.output_type.model_json_schema(),
    }


def prepare(out):
    bank_path = out / "bank_preparation.json"
    bank = records.read(bank_path) if bank_path.exists() else challenge.prepare(out)
    records.commit(bank_path, bank)
    keys = records.read(out / "keys.json")
    request_specs = {group: {arm: _turn_manifest(_turn(out, group, arm, frame_ids, keys), out)
                            for arm in challenge.ARMS} for group, frame_ids in bank["groups"].items()}
    protocol = {
        **bank,
        "bank_preparation_sha256": records.digest(bank_path),
        "conditions": {arm: {"model": challenge.MODELS[arm.split("_")[0]][0],
                            "reasoning_effort": challenge.MODELS[arm.split("_")[0]][1],
                            "signed_clearance_supplied": arm.endswith("_clearance")} for arm in challenge.ARMS},
        "request_order": {group: [challenge.ARMS[index] for index in order]
                          for group, order in zip(bank["groups"], ORDER, strict=True)},
        "requests": request_specs,
        "instructions": INSTRUCTIONS,
        "request_count_ceiling": len(request_specs) * len(challenge.ARMS),
        "scoring": {
            "primary": "At each tested model/effort, paired difference in balanced accuracy with versus without signed clearance.",
            "secondary": ["Sensitivity, specificity, accuracy and errors by site, center side, and clearance band.",
                          "Paired Astra medium minus Luna low (+/- signed clearance), and difference of evidence gains.",
                          "Descriptive Wilson intervals for exact counts and exact within-site group-bootstrap intervals for paired gains.",
                          "Always-separate, fair-coin balanced baseline, and deterministic geometry rule."],
            "uncertainty_unit": "Six-frame request group, retaining both truth classes and paired conditions. Stratify by site.",
            "eligibility": "One strict binary judgment per region and exactly one complete Responses call per condition and group. "
                           "Seal all responses before scoring. No replacement of an unresolved request.",
        },
    }
    records.commit(out / "protocol.json", protocol)
    load_protocol(out)
    return protocol


def load_protocol(out):
    protocol = records.read(out / "protocol.json")
    hashes = {"cases.json": protocol["case_sha256"], "keys.json": protocol["key_sha256"],
              "bank_preparation.json": protocol["bank_preparation_sha256"], **protocol["image_sha256"]}
    if any(records.digest(out / path) != digest for path, digest in hashes.items()):
        raise ValueError("The frozen challenge bank differs from the protocol")
    keys = records.read(out / "keys.json")
    specs = {group: {arm: _turn_manifest(_turn(out, group, arm, frame_ids, keys), out)
                     for arm in challenge.ARMS} for group, frame_ids in protocol["groups"].items()}
    if specs != protocol["requests"]:
        raise ValueError("A reconstructed turn differs from the frozen API request")
    return protocol, keys


def _one_group(out, group, frame_ids, arms, keys, dispatch, stop):
    result = {}
    for arm in arms:
        turn = _turn(out, group, arm, frame_ids, keys)
        receipt, labels, digest = _read_or_run(out / "runs" / group / arm, turn, dispatch, stop)
        call, = receipt["provider_calls"]
        if (set(labels) != set(frame_ids) or len(call["input_images"]) != len(frame_ids)
                or any(image["detail"] != IMAGE_DETAIL for image in call["input_images"])):
            raise ValueError("Receipt lacks all planned region labels and image controls")
        result[arm] = {"labels": labels, "receipt_sha256": digest,
                       "model": call["model"], "reasoning_effort": call["reasoning_effort"],
                       "response_id": call["response_id"], "elapsed_s": receipt.get("elapsed_s"),
                       "usage": receipt["usage"], "estimated_cost_usd": receipt["estimated_cost_usd"]}
        print(f"{group} {arm} verified ({'replay' if receipt['cache_hit'] or not dispatch else 'live'})", flush=True)
    return result


def freeze(out, dispatch=False, workers=1):
    protocol, keys = load_protocol(out)
    stop = Event()
    completed = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(_one_group, out, group, frames, protocol["request_order"][group], keys,
                               dispatch, stop): group for group, frames in protocol["groups"].items()}
        for future in as_completed(pending):
            try:
                completed[pending[future]] = future.result()
            except BaseException:
                stop.set()
                raise
    frozen = {group: completed[group] for group in protocol["groups"]}
    records.commit(out / "frozen_responses.json", frozen)
    return frozen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "replay", "score"))
    parser.add_argument("--out", type=Path, default=challenge.OUT)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    if args.action == "prepare":
        protocol = prepare(args.out)
        print(json.dumps({"bank": protocol["class_counts"], "groups": protocol["groups"],
                          "request_ceiling": protocol["request_count_ceiling"]}, indent=2))
    elif args.action in {"run", "replay"}:
        freeze(args.out, dispatch=args.action == "run", workers=args.workers)
    else:
        from .clearance_challenge_score import score

        score(args.out)


if __name__ == "__main__":
    main()
