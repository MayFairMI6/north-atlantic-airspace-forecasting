"""Budgeted Haneda oracle gate followed by a matched four-frame comparison."""
import argparse
import base64
import json
from pathlib import Path

from api_budget import Budget, BudgetError, CAP_NANOUSD, MAX_GENERATIONS, ROOT, atomic_json, digest
from gemini_comparison import CONFIG, Rest, execution_gate, load_api_key, usage
from shared_visual_memory import digest as file_digest, read_rows

DATA = ROOT / "outputs/shared_memory_budget"
SOURCE = DATA / "haneda_qa_587327/qa_inputs.jsonl"
OUT = DATA / "gemini_haneda_v1"
ARMS = {"oracle": {"oracle_evidence"}, "comparison": {"recent_b4", "feature_change_b4"}}
SYSTEM = (
    "Answer only from the supplied video frames and their timestamps. "
    "For an answer you can support, set status to supported and cite one or two supplied frame IDs "
    "that show the evidence at the time asked about. If the evidence is insufficient, set status "
    "to unknown, answer exactly unknown, and use an empty citations array. "
    "Do not infer controller clearances or exact physical speed from uncalibrated images."
)


def payload_for(row, config, *, current_ids=("HND:31", "HND:32"), frame_directory=None):
    frames = row["frames"]
    ids = [f["frame_id"] for f in frames]
    if (len(ids) != row["budget"] + 2 or len(ids) > 6 or len(set(ids)) != len(ids) or
            ids[-2:] != list(current_ids) or row["dialogue"]):
        raise ValueError("Invalid input budget or current buffer")
    parts = []
    for frame in frames:
        path = ROOT / frame["file"]
        directory = frame_directory or ROOT / "data/private/shared_memory_budget/haneda"
        if (not path.resolve().is_relative_to(directory.resolve()) or
                frame["seconds"] > row["query_time"] or file_digest(path) != frame["sha256"]):
            raise ValueError("Changed or ineligible input frame")
        parts.append({"text": f"Frame {frame['frame_id']} at {frame['seconds']:.3f} seconds."})
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(path.read_bytes()).decode()}})
    parts.append({"text": row["question"]})
    schema = {"type": "object", "required": ["status", "answer", "citations"], "properties": {
        "status": {"type": "string", "enum": ["supported", "unknown"]},
        "answer": {"type": "string"},
        "citations": {"type": "array", "maxItems": 2, "items": {"type": "string", "enum": ids}},
    }}
    return {"systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema,
                                 "maxOutputTokens": config["max_output_tokens"],
                                 "thinkingConfig": {"thinkingLevel": config["thinking_level"]}}}


def read_answer(response, frame_ids):
    candidate, = response["candidates"]
    if candidate.get("finishReason") != "STOP":
        raise ValueError("Incomplete structured response")
    parts = candidate["content"]["parts"]
    answer = json.loads("".join(p.get("text", "") for p in parts if p.get("thought") is not True))
    if set(answer) != {"status", "answer", "citations"} or not isinstance(answer["answer"], str):
        raise ValueError("Malformed answer fields")
    ids = answer["citations"]
    if not isinstance(ids, list) or len(ids) > 2 or any(not isinstance(v, str) for v in ids):
        raise ValueError("Malformed citation array")
    if len(ids) != len(set(ids)) or not set(ids) <= set(frame_ids):
        raise ValueError("Duplicate or unavailable citations")
    if answer["status"] == "unknown" and answer["answer"].strip().lower() == "unknown" and not ids:
        return answer
    if answer["status"] == "supported" and answer["answer"].strip().lower() not in {"", "unknown"} and ids:
        return answer
    raise ValueError("Abstention and citation fields disagree")


def dispatch(transport, budget, config, request_id, payload, kind, reserve, counted=None, campaign=None):
    cached = budget.reserve(request_id, digest(payload), reserve, kind,
                            {"study": campaign or "haneda_v1", "model": config["model"]}, campaign=campaign)
    if cached is not None:
        return cached
    try:
        method = "countTokens" if kind == "count" else "generateContent"
        result = transport.post(config["model"], method, payload)
        if kind == "count":
            if type(result.get("totalTokens")) is not int or not 0 < result["totalTokens"] <= config["max_input_tokens"]:
                raise BudgetError("Invalid token count or input allowance exceeded")
            actual = 0
        else:
            budget.record_response(request_id, result)
            u = result.get("usageMetadata", {})
            counts = [u.get("promptTokenCount"), u.get("candidatesTokenCount"), u.get("thoughtsTokenCount", 0)]
            if all(type(v) is int and v >= 0 for v in counts):
                observed_cost = (counts[0] * config["input_nanousd_per_token"] +
                                 sum(counts[1:]) * config["output_nanousd_per_token"])
                if observed_cost > reserve:
                    budget.settle(request_id, observed_cost, result)
            actual = usage(result, config, counted)
        budget.settle(request_id, actual, result)
    except Exception as error:
        budget.ambiguous(request_id, type(error).__name__)
        description = f"HTTP {error.code}" if isinstance(getattr(error, "code", None), int) else type(error).__name__
        if isinstance(error, BudgetError):
            description = str(error)
        raise BudgetError(f"{kind} stopped: {description}. Reservation retained.") from None
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=ARMS, default="oracle")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text())
    pinned = json.loads((SOURCE.parent / "inference/run.json").read_text())
    if file_digest(SOURCE) != pinned["inputs_sha256"]:
        raise ValueError("Haneda inference manifest differs from frozen Qwen run")
    rows = [r for r in read_rows(SOURCE) if r["arm"] in ARMS[args.stage]]
    if len(rows) != (5 if args.stage == "oracle" else 10):
        raise ValueError("Unexpected number of cases")
    if args.stage == "comparison" and any(r["budget"] != 4 for r in rows):
        raise ValueError("Comparison must match four historical frames")
    requests = [(r, payload_for(r, config)) for r in rows]
    if args.execute and args.stage == "comparison":
        gate = json.loads((OUT / "oracle_review.json").read_text())
        if (gate["oracle_results_sha256"] != file_digest(OUT / "oracle_results.json") or
                gate["joint_correct"] != 3 or gate["correct_abstentions"] != 2):
            raise ValueError("The oracle gate requires three grounded answers and two correct abstentions")
    budget = Budget()
    snapshot = budget.snapshot()
    ceiling = (config["max_input_tokens"] * config["input_nanousd_per_token"] +
               config["max_billed_output_tokens"] * config["output_nanousd_per_token"])
    count_needed = 15 if args.stage == "oracle" else 10
    if (snapshot["halted"] or snapshot["gross_committed_nanousd"] + ceiling * count_needed > CAP_NANOUSD or
            snapshot["generation_attempts"] + count_needed > MAX_GENERATIONS):
        raise BudgetError("Full remaining experiment exceeds the cumulative allowance")
    plan = dict(stage=args.stage, model=config["model"], generation_attempts=len(rows),
                reserved_ceiling_nanousd=ceiling * len(rows), full_remaining_ceiling_nanousd=ceiling * count_needed,
                prior_ledger=snapshot, input_sha256=file_digest(SOURCE),
                requests=[dict(case_id=r["case_id"], arm=r["arm"], payload_sha256=digest(p),
                               frame_ids=[f["frame_id"] for f in r["frames"]]) for r, p in requests])
    OUT.mkdir(exist_ok=True)
    atomic_json(OUT / (args.stage + "_plan.json"), plan)
    print(json.dumps({k: v for k, v in plan.items() if k != "requests"}), flush=True)
    if not args.execute:
        return
    account = execution_gate(config)
    transport = Rest(load_api_key(), account["project_id"])
    results = []
    for row, payload in requests:
        rid = "haneda-v1:" + digest({"case": row["case_id"], "arm": row["arm"], "payload": payload})
        count_payload = {"generateContentRequest": {"model": "models/" + config["model"], **payload}}
        counted = dispatch(transport, budget, config, "count:" + rid, count_payload, "count", 0)["totalTokens"]
        result = dispatch(transport, budget, config, rid, payload, "generate", ceiling, counted)
        frame_ids = [f["frame_id"] for f in row["frames"]]
        try:
            answer = read_answer(result, frame_ids)
            contract_error = None
        except (ValueError, TypeError, KeyError) as error:
            answer = None
            contract_error = str(error)
        results.append(dict(case_id=row["case_id"], arm=row["arm"], frame_ids=frame_ids,
                            answer=answer, contract_error=contract_error,
                            usage=result["usageMetadata"], model=result["modelVersion"]))
        atomic_json(OUT / (args.stage + "_results.json"), results)
        print(json.dumps(results[-1]), flush=True)
    atomic_json(OUT / (args.stage + "_budget.json"), budget.snapshot())


if __name__ == "__main__":
    main()
