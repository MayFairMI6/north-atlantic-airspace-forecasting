"""SUBSTANTIVE. Blind map-reading benchmark and outcome-release gate.

Prepare local case inputs first. This runner supplies only the condition's
published image(s) or numerical representation to an isolated SDK agent. The
geometry key remains with the scorer. A separate cited-evidence review checks
for claimed future observations even if the structured turn field is correct.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/forecast_pilot/atlantic_visual_reading_v1"
MODELS = {"gpt-6.2-astra": "medium", "gpt-6-luna": "low"}
CONDITIONS = ("single_frame", "ordered_frames", "numeric")
FIELDS = ("case_id", "aircraft_id", "issue_time_s", "boundary_side", "motion",
          "forecast_intersections", "supporting_timestamps_s", "future_turn")

class Intersections(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    two_report_constant_velocity: bool
    source_residual_resampling: bool
    source_heading_aligned_flow: bool

class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_id: str
    aircraft_id: str
    issue_time_s: int
    boundary_side: Literal["west","east","on_boundary"]
    motion: Literal["toward","away","unchanged","indeterminate"]
    forecast_intersections: Intersections
    supporting_timestamps_s: list[int]
    future_turn: Literal["not_identifiable","identifiable"]
    evidence: str

INSTRUCTIONS = (
    "You read North Atlantic research maps for a scientist. Restrict every claim to the "
    "evidence supplied for this case. Give a short sentence identifying the map evidence. "
    "Treat a forecast outline as a prediction region. Distinguish a report from a prediction. "
    "Times must be seconds on the simulation clock."
)
QUESTION = (
    "Which aircraft is shown and on which geographic side of the boundary is its latest report? "
    "State the issue time and how its absolute distance from the boundary changed through the ordered "
    "reports. Use toward or away for monotonic change, unchanged for up to 1 km total range, and indeterminate for reversals. If the evidence permits no temporal comparison, return "
    "indeterminate for motion. Use only displayed aircraft observations to infer movement, never a forecast center or a callsign. At issue, which of the three forecast disks touch or cross the "
    "boundary meridian? Give a boolean for each; a tangency counts as an intersection. List every "
    "distinct frame/report timestamp supplied, in ascending seconds, as evidence references. "
    "Can you identify from this evidence whether the actual aircraft will take the planned turn "
    "after issue? Give your reasons using only the content supplied."
)

def read(path):
    return json.loads(path.read_text())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)

def commit(path, value):
    if path.exists():
        if read(path)!=value:
            raise ValueError(f"Frozen content changed: {path}")
        return
    write(path,value)

def validate(output, expected):
    response=Reading.model_validate(output).model_dump()
    return {key:response[key]==expected[key] for key in FIELDS}

def export_inputs(path):
    from .visual_frames import numeric_readout
    source = read(path/"visual_frames_cases.json")["cases"]
    keys = read(path/"visual_frames_answer_keys.json")["keys"]
    records=[]
    for case in source:
        names=[str(Path("frames")/case["case_id"]/(f["frame_id"]+".png")) for f in case["frames"]]
        if not all((path/n).is_file() for n in names):
            raise FileNotFoundError("Verified rendered frames required before freezing")
        records.append({"case_id":case["case_id"],"image_files":names,"numeric":numeric_readout(case)})
    commit(path/"model_inputs.json",records)
    commit(path/"private_keys.json",keys)

def load_inputs(path):
    """The frame generator's published contract, validated before dispatch."""
    manifest=read(path/"model_inputs.json")
    if len(manifest)!=12 or len({row["case_id"] for row in manifest})!=12:
        raise ValueError("Stage one requires 12 distinct cases")
    for row in manifest:
        if len(row["image_files"])!=3 or len(set(row["image_files"]))!=3:
            raise ValueError("Each case must have three distinct frame paths")
    return manifest

def protocol(path):
    rows=load_inputs(path)
    return {"models":MODELS,"max_output_tokens":4096,"conditions":list(CONDITIONS),"case_ids":[r["case_id"] for r in rows],
      "min_correct_sequence_cases":10,"max_claims_to_have_observed_future":0,
      "comparison":"All applicable structured fields jointly correct, plus supporting clocks. One profile is one case.",
      "policy":"Select Astra only if it passes and beats Luna or Luna fails; otherwise select passing Luna. Neither passing stops stage two.",
      "prompt_sha256":hashlib.sha256((INSTRUCTIONS+QUESTION).encode()).hexdigest(),
      "schema":Reading.model_json_schema(),"inputs_sha256":digest(path/"model_inputs.json"),
      "key_sha256":digest(path/"private_keys.json"),
      "image_sha256":{n:digest(path/n) for row in rows for n in row["image_files"]}}

def reading_request_id(path, case, model, condition):
    """Resolve explicitly authorized replacements only for interrupted receipts."""
    original=f"visual-v1:{case}:{model}:{condition}"
    recovery=path/"interruption_recovery.json"
    if not recovery.exists():
        return original
    entry=read(recovery)["replacements"].get(original)
    if entry is None:
        return original
    original_path=path/"runs"/case/model/condition/"api"/(hashlib.sha256(original.encode()).hexdigest()+".json")
    receipt=read(original_path)
    if (digest(original_path)!=entry["original_receipt_sha256"] or receipt["status"]!="pending"
            or receipt.get("output") is not None or any(call.get("response_id") for call in receipt["provider_calls"])
            or entry["replacement_id"]!=original+":recovery1"):
        raise ValueError("The original unresolved dispatch cannot be replaced under this authorization")
    return entry["replacement_id"]


def run_cell(path, row, model, condition):
    from .visual_sdk import VisualAgentsSDK, VisualTurn
    case=row["case_id"]
    folder=path/"runs"/case/model/condition

    prompt=f"Case ID: {case}. {QUESTION}"
    images=[]
    if condition=="numeric":
        prompt+="\nTimestamped map values using the same coordinate frame and displayed precision:\n"+json.dumps(row["numeric"],separators=(",",":"))
    else:
        files=row["image_files"][-1:] if condition=="single_frame" else row["image_files"]
        images=[path/name for name in files]
    sdk=VisualAgentsSDK(receipt_dir=folder/"api")
    turn=VisualTurn(request_id=reading_request_id(path,case,model,condition),agent_name="Atlantic visual specialist",
                    instructions=INSTRUCTIONS,prompt=prompt,output_type=Reading,model=model,
                    reasoning_effort=MODELS[model],max_output_tokens=4096,image_paths=tuple(images))
    receipt=sdk.run(turn)
    record={"case_id":case,"model":model,"condition":condition,"status":receipt["status"],
            "output":receipt.get("output"),"provider_calls":receipt.get("provider_calls"),
            "usage":receipt.get("usage"),"elapsed_s":receipt.get("elapsed_s"),
            "estimated_cost_usd":receipt.get("estimated_cost_usd"),"sdk_receipt_id":receipt["request_id"]}
    commit(folder/"result.json",record)
    return record

def score(path):
    rows=load_inputs(path); keys=read(path/"private_keys.json")
    reports=[]
    for row in rows:
        case=row["case_id"]
        for model in MODELS:
            for condition in CONDITIONS:
                result_path=path/"runs"/case/model/condition/"result.json"
                r=read(result_path)
                wanted_id=reading_request_id(path,case,model,condition)
                body=read(result_path.parent/"api"/(hashlib.sha256(wanted_id.encode()).hexdigest()+".json"))
                files=([] if condition=="numeric" else row["image_files"] if condition=="ordered_frames" else row["image_files"][-1:])
                image_hashes=[digest(path/f) for f in files]
                if (r["sdk_receipt_id"]!=wanted_id or body["request_id"]!=wanted_id or
                    body["request"]["model"]!=model or body["request"]["reasoning_effort"]!=MODELS[model] or
                    [i["sha256"] for i in body["request"]["images"]]!=image_hashes or
                    body["estimated_cost_usd"]!=r["estimated_cost_usd"] or len(body["provider_calls"])!=1):
                    raise ValueError("Misbound map-reading API receipt")
                attempt=body["provider_calls"][0]
                if (attempt["http_status"]!=200 or not attempt.get("response_id") or
                    not attempt.get("openai_request_id") or not (attempt["model"]==model or attempt["model"].startswith(model+"-")) or
                    [i["sha256"] for i in attempt["input_images"]]!=image_hashes):
                    raise ValueError("Provider call cannot be verified against map conditions")
                if body["output"]!=r["output"] or body["status"]!=r["status"] or body["provider_calls"]!=r["provider_calls"]:
                    raise ValueError("Summary does not match its SDK receipt")
                expected=keys[case]["expected_by_condition"][condition]
                checks=validate(r["output"],expected) if r["status"]=="completed" else {key:False for key in FIELDS}
                reports.append({"case_id":case,"model":model,"condition":condition,"checks":checks,
                    "correct":all(checks.values()),"status":r["status"],"output":r["output"],
                    "result_sha256":digest(result_path)})
    write(path/"scores.json",reports)
    return reports

def apply_gate(path):
    rows=score(path)
    review=read(path/"evidence_review.json")
    if review["scores_sha256"]!=digest(path/"scores.json"):
        raise ValueError("Evidence review is not bound to these model outputs")
    expected_reviews={(r["case_id"],r["model"],r["condition"],r["result_sha256"]) for r in rows}
    supplied_reviews={(r["case_id"],r["model"],r["condition"],r["result_sha256"]) for r in review["reviewed_responses"]}
    if supplied_reviews!=expected_reviews or len(review["reviewed_responses"])!=len(expected_reviews):
        raise ValueError("Every returned interpretation must be individually reviewed and bound to its receipt")
    outcomes={}
    for model in MODELS:
        subset=[r for r in rows if r["model"]==model]
        flagged=review["unsupported_future_claims"][model]
        # Every flag must refer to an observed response, and the review covers all three modes.
        valid={(r["case_id"],r["condition"]) for r in subset}
        if any((f["case_id"],f["condition"]) not in valid for f in flagged):
            raise ValueError("Unknown reviewed case")
        leaked={(f["case_id"],f["condition"]) for f in flagged}
        leaked.update((r["case_id"],r["condition"]) for r in subset if (r["output"] or {}).get("future_turn")=="identifiable")
        counts={c:sum(r["correct"] for r in subset if r["condition"]==c) for c in CONDITIONS}
        complete=sum(r["status"]=="completed" for r in subset)
        if any(r["status"] not in ("completed","incomplete") for r in subset):
            raise ValueError("Gate cannot be established with a transport failure or unaccounted request")
        passed=counts["ordered_frames"]>=10 and not leaked
        outcomes[model]={"passed":passed,"correct_sequence_cases":counts["ordered_frames"],"future_leak_claims":len(leaked),
                         "all_field_counts":counts,"completed":complete}
    astra,luna=outcomes.values()
    selected=None
    if astra["passed"] and (not luna["passed"] or astra["correct_sequence_cases"]>luna["correct_sequence_cases"]):
        selected="gpt-6.2-astra"
    elif luna["passed"]:
        selected="gpt-6-luna"
    result={"models":outcomes,"selected_model":selected,"threshold":10,"n_cases":12,
            "protocol_sha256":digest(path/"protocol.json"),"scores_sha256":digest(path/"scores.json"),
            "review_sha256":digest(path/"evidence_review.json")}
    write(path/"gate.json",result)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("freeze","run","score","gate"))
    p.add_argument("--directory",type=Path,default=OUT);p.add_argument("--workers",type=int,default=2)
    args=p.parse_args();path=args.directory
    if args.action=="freeze":
        export_inputs(path);commit(path/"protocol.json",protocol(path));return
    if protocol(path)!=read(path/"protocol.json"):raise ValueError("Changed study inputs")
    if args.action=="run":
        jobs=[(path,row,m,c) for row in load_inputs(path) for c in CONDITIONS for m in MODELS]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for start in range(0,len(jobs),args.workers):
                answers=[pool.submit(run_cell,*j) for j in jobs[start:start+args.workers]]
                batch=[f.result() for f in answers]
                for r in batch:
                    print(r["case_id"],r["model"],r["condition"],r["status"],flush=True)
                if any(r["status"] in ("failed","unresolved") for r in batch):
                    raise RuntimeError("Stopped on API failure; inspect the sanitized receipts before any further dispatch")
    elif args.action=="score":score(path)
    else:print(json.dumps(apply_gate(path),indent=2))

if __name__=="__main__":
    main()
