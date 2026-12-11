"""PROCEDURAL. Replay saved tool calls and check API usage receipts offline."""

import argparse
import json
from pathlib import Path
from .experiment import Experiment
from .evaluation import reference_for, evaluate_output
from .run import OUT


def read(path):
    return json.loads(path.read_text())


def audit(directory):
    evidence = []
    for result_path in sorted(directory.glob("*/*/result.json")):
        path = result_path.parent
        case, arm = path.parent.name, path.name
        record = read(result_path)
        if record["failure"]:
            raise ValueError(f"Incomplete original run at {path}")
        exp = Experiment(case,arm)
        events = read(path/"exchange.json")
        for event in events:
            if event["role"] != exp.role:
                raise ValueError(f"Misattributed tool call in {case} / {arm}")
            actual = exp.call(event["tool"],event["arguments"])
            if actual != event["result"]:
                raise ValueError(f"Tool replay differs for {case} / {arm} / {event['tool']}")
        if exp.available() or exp.transfers != record["handoffs"]:
            raise ValueError(f"Incomplete workflow for {case} / {arm}")
        checks = evaluate_output(read(path/"final.json"),reference_for(case))
        if checks != record["evaluation"]:
            raise ValueError(f"Graded results differ for {case} / {arm}")
        evidence.append((case,arm,len(events),checks["passed_checks"],checks["total_checks"]))
    if len(evidence)!=4 or len({r[0] for r in evidence})!=2:
        raise ValueError("Expected two paired architectures on each of two profiles")
    return evidence


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path,nargs="?",default=OUT)
    for row in audit(cli.parse_args().directory):
        print(*row)
