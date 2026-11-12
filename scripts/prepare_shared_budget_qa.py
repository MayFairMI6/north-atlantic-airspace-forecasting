"""Export independently approved questions without exposing scoring references."""
import argparse
import json
from pathlib import Path

from shared_visual_memory import qa_input, read_rows, write_rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    rows = read_rows(args.data / "inference_manifest.jsonl")
    annotations = read_rows(args.data / "qa_review_queue.jsonl")
    by_case = {}
    for row in rows:
        by_case.setdefault(row["case_id"], []).append(row)
    inputs, references, pending = [], [], []
    for annotation in annotations:
        if not annotation.get("human_approved") or not annotation.get("question"):
            pending.append(annotation["case_id"])
            continue
        cases = by_case[annotation["case_id"]]
        if cases[0]["split"] == "train":
            continue
        available = {f["frame_id"] for row in cases for f in row["history"] + row["current"]}
        historical = {f["frame_id"] for row in cases for f in row["history"]}
        support = set(annotation["evidence_frame_ids"])
        if not support or not support <= available or not support & historical:
            raise ValueError("Delayed event needs reviewed historical source-frame evidence")
        if annotation.get("needs_history_review", True):
            raise ValueError("Current-only solvability review is still pending")
        if not annotation.get("acceptable_answers") or not annotation.get("event_intervals"):
            raise ValueError("Reviewed answer/event interval is required")
        for interval in annotation["event_intervals"]:
            if len(interval) != 2 or not cases[0]["observed_start"] <= interval[0] <= interval[1] <= cases[0]["query_time"]:
                raise ValueError("Event interval falls outside causal observed prefix")
        inputs.extend(qa_input(row, annotation) for row in cases)
        references.append(annotation)
    args.out.mkdir(parents=True, exist_ok=True)
    write_rows(args.out / "qa_inputs.jsonl", inputs)
    write_rows(args.out / "qa_references.jsonl", references)
    status = dict(approved_questions=len(references), inference_requests=len(inputs),
                  pending_cases=len(pending), ready=bool(inputs),
                  outcome="Ready for frozen-Qwen inference" if inputs else "Blocked on event/evidence review; no QA model run",
                  paid_calls=0)
    (args.out / "qa_status.json").write_text(json.dumps(status, indent=2) + "\n")
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
