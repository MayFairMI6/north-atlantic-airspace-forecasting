"""PROCEDURAL. Run or inspect the matched Atlantic agent benchmark locally.

From the repository root: python -m forecast_agents.run  (offline)
Add --live to dispatch the two architectures under the shared study ceiling.
"""

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import time

from .evaluation import FINAL_OUTPUT_FORMAT, compare_runs, evaluate_output, reference_for
from .experiment import Experiment, text_evidence, tool_schema
from .roles import COMMON, ROLES, question
from .transport import Transport


REPORT_AGE_MINUTES = frozenset((0, 10))
MAX_MODEL_OUTPUT_TOKENS = 2048
MAX_ORCHESTRATION_TURNS = 12
ERROR_PREVIEW_CHARS = 450

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/forecast_pilot/atlantic_agent_comparison_v1"
ARCHIVE = ROOT / "outputs/forecast_pilot/boundary_age_v1"
CASES = ("new_york_santa_maria","gander_shanwick")
ARMS = ("team","single")
LABEL = {"team":"three_agent","single":"single_agent"}
ARM_CAP = 0.06
STUDY_CAP = 1.00
MODEL = "gpt-6-luna"


def write(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n")
    tmp.replace(path)


def body_for(exp, events):
    names = exp.available()
    role_instruction = ROLES[exp.role]
    prompt = question(exp.case)
    if names and set(names) <= {"observe","forecast","score"}:
        name = names[0]
        used = {"observe":exp.observed,"forecast":exp.forecasted,"score":exp.scored}[name]
        prompt += f" Call {name} for remaining ages {sorted(REPORT_AGE_MINUTES-used)}. Send both calls together when both are pending."
    if not names:
        prompt += (" Return the final structured answer. For each view report all three baseline metrics from "
                   "the verified tool results. Use fractional coverage. Calculate change as age 10 minus age 0. "
                   "source_type is the simulated scenario described in the schema. Keep at least four decimal places.")
    body = {"model":MODEL, "store":False, "reasoning":{"effort":"low"},
            "max_output_tokens":MAX_MODEL_OUTPUT_TOKENS, "instructions":COMMON+"\n"+role_instruction,
            "input":prompt+"\nExperiment transcript so far:\n"+text_evidence(events)}
    if names:
        body.update(tools=[tool_schema(n) for n in names],tool_choice="required",
                    parallel_tool_calls=(names[0] in ("observe","forecast","score")))
    else:
        body["text"] = {"format":FINAL_OUTPUT_FORMAT}
    return body


def content(response):
    return "".join(item["text"] for out in response["output"]
                   for item in out.get("content",[]) if item.get("type")=="output_text")


def run_arm(case, arm, dest):
    dest.mkdir(parents=True,exist_ok=True)
    if (dest/"result.json").exists():
        return json.loads((dest/"result.json").read_text())
    if (dest/"started.json").exists():
        raise RuntimeError(f"Unfinished prior attempt at {dest}. Inspect receipts before starting another benchmark.")
    exp = Experiment(case,arm)
    transport = Transport(dest, cap_usd=ARM_CAP)
    events = []
    write(dest/"started.json", {"case":case,"architecture":LABEL[arm],"max_usd":ARM_CAP,"model":MODEL,
                                "started_utc":datetime.now(timezone.utc).isoformat()})
    started = time.monotonic()
    final = None
    failure = None
    try:
        for _ in range(MAX_ORCHESTRATION_TURNS):
            role = exp.role
            names = exp.available()
            response = transport.request(role,body_for(exp,events))
            if response.get("status") != "completed":
                raise ValueError("Model response did not complete")
            if not names:
                final = json.loads(content(response))
                break
            calls = [x for x in response["output"] if x["type"]=="function_call"]
            if not calls:
                raise ValueError("Expected a tool call from the agent")
            for call in calls:
                if call["name"] not in names:
                    raise ValueError("Tool outside original dispatch phase")
                args=json.loads(call["arguments"])
                result=exp.call(call["name"],args)
                events.append({"role":role,"tool":call["name"],"arguments":args,"result":result})
                write(dest/"exchange.json",events)
        if final is None:
            raise RuntimeError("Final answer missing")
        write(dest/"final.json",final)
    except (RuntimeError,ValueError,OSError,KeyError) as error:
        failure = f"{type(error).__name__}: {str(error)[:ERROR_PREVIEW_CHARS]}"
    evaluation = evaluate_output(final or {}, reference_for(case))
    receipt = {"case":case, "architecture":LABEL[arm], "model":MODEL,
               "latency_s":round(time.monotonic()-started,3),"handoffs":exp.transfers,
               "tool_count":len(events),"evaluation":evaluation, "failure":failure}
    write(dest/"result.json",receipt)
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="Issue billable requests for missing runs once")
    parser.add_argument("--holdout",action="store_true", help="Use the two separate, preselected holdout flight profiles")
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    cases = ("gander_shanwick_p1","new_york_santa_maria_p2") if args.holdout else CASES
    args.out = args.out or (OUT.parent/"atlantic_agent_holdout_v1"/"agents" if args.holdout else OUT)
    if not args.live:
        if not (args.out/"comparison.json").is_file():
            parser.exit(1,"No completed comparison in this folder. Use --live to run it.\n")
        print((args.out/"comparison.json").read_text())
        return
    if not all(os.environ.get(k) for k in ("OPENAI_API_KEY","OPENAI_ORG_ID")):
        parser.exit(1,"Configure the authorized project credential and organization before live use.\n")
    args.out.mkdir(parents=True,exist_ok=True)
    with (OUT.parent/".atlantic_agent_study.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # Reserve a maximum for each run once, across alternative output folders.
        ledger_path=OUT.parent/".atlantic_agent_study_budget.json"
        ledger=json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
        key=str(args.out.resolve())
        prior=json.loads((ARCHIVE/"dispatch_ledger.json").read_text())
        used=prior["cumulative_estimated_known_usd"]+prior["unknown_cost_ceiling_usd"]
        if key not in ledger:
            reserve=len(CASES)*len(ARMS)*ARM_CAP
            if used+sum(ledger.values())+reserve>STUDY_CAP:
                raise RuntimeError("Cumulative experiment budget exhausted")
            ledger[key]=reserve
            write(ledger_path,ledger)
        rows=[]
        # Counterbalance execution order across the two archived profiles.
        for idx,case in enumerate(cases):
            for arm in ARMS[::1 if idx==0 else -1]:
                dest=args.out/case/arm
                receipt=run_arm(case,arm,dest)
                usage_path=dest/"usage.json"
                usage=json.loads(usage_path.read_text()) if usage_path.exists() else {}
                rows.append({**receipt,"cost_usd":usage.get("estimated_cost_usd")})
                print(case,arm,receipt["failure"] or "completed",flush=True)
                if receipt["failure"]:
                    write(args.out/"partial.json",rows)
                    raise RuntimeError("Incomplete run; inspect the recorded exchange before continuing")
        report=compare_runs(rows)
        write(args.out/"comparison.json",{"prior_project_estimated_usd":used,"max_per_run_usd":ARM_CAP,
            "cumulative_project_ceiling_usd":STUDY_CAP,"results":rows,"comparison":report})
        print("Completed paired archive comparison.",flush=True)


if __name__=="__main__":
    main()
