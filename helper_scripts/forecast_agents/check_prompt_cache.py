"""PROCEDURAL. Check the provider cache policy once, then replay locally at zero extra calls."""
import argparse
import fcntl
import json
from pathlib import Path

from .run import ROOT, ARCHIVE, STUDY_CAP, write
from .transport import Transport

PROBE_CAP=0.008
SOURCE=ROOT/"outputs/forecast_pilot/atlantic_specialist_autonomy_v1/development/team/usage.json"
DEST=ROOT/"outputs/forecast_pilot/atlantic_prompt_cache_check_v1"

def read(path):
    return json.loads(path.read_text())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    args=p.parse_args()
    report=DEST/"result.json"
    if report.exists() or not args.live:
        if report.exists(): print(report.read_text()); return
        p.exit(1,"Use --live once to validate the provider setting.\n")
    DEST.mkdir(exist_ok=True)
    budget=DEST.parent/".atlantic_agent_study_budget.json"
    with (DEST.parent/".atlantic_agent_study.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        ledger=read(budget);prior=read(ARCHIVE/"dispatch_ledger.json")
        if str(DEST) not in ledger:
            if (sum(ledger.values())+prior["cumulative_estimated_known_usd"]+
                prior["unknown_cost_ceiling_usd"]+PROBE_CAP)>STUDY_CAP:
                raise RuntimeError("No available budget for the validation")
            ledger[str(DEST)]=PROBE_CAP;write(budget,ledger)
    original=next(a for a in read(SOURCE)["attempts"] if
                  a["response"]["usage"]["input_tokens_details"].get("cache_write_tokens",0)>0)
    request={**original["request"],"prompt_cache_options":{"mode":"explicit"}}
    t=Transport(DEST,cap_usd=PROBE_CAP)
    response=t.request(original["role"],request)
    u=read(DEST/"usage.json")
    repeated=t.request(original["role"],request)
    after=read(DEST/"usage.json")
    if response["status"]!="completed" or repeated!=response or after!=u:
        raise RuntimeError("Identical local replay failed")
    if u["cached_input_tokens"] or u["cache_write_tokens"]:
        raise RuntimeError("Unexpected provider prefix use with no breakpoints")
    write(report,{"test":"Single new paid response, same prior request with one provider-cache setting changed.",
                  "archived_original_sha256":original["request_sha256"],
                  "prior_input":original["response"]["usage"]["input_tokens_details"],
                  "provider_mode":"explicit without breakpoints", "provider_cache_reads":u["cached_input_tokens"],
                  "provider_cache_writes":u["cache_write_tokens"],"paid_calls":u["calls"],
                  "local_replays_checked":1,"extra_calls_on_identical_replay":after["calls"]-u["calls"],
                  "new_estimated_usd":u["estimated_cost_usd"],"source_ledger":str(SOURCE.relative_to(ROOT))})
    print(report.read_text())

if __name__=="__main__":
    main()
