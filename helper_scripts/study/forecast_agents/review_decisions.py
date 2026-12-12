"""SUBSTANTIVE. Compare a solo analyst and a specialist team under identical review budgets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
from itertools import combinations
import json
from pathlib import Path
from threading import Event, Lock
from typing import Literal

from pydantic import BaseModel, ConfigDict

from . import mixed_panel_routing as receipts
from . import visual_sdk as sdk
from .budget_decisions import ceiling
from .review_panels import OUT, digest, read, save

MODEL = "gpt-6-luna"
EFFORT = "low"
OUTPUT_TOKENS = 1024
MAX_CONCURRENT_CALLS = 3
NANODOLLARS_PER_DOLLAR = 1_000_000_000
CAP_USD = 5

Pair = Literal["12","13","14","15","16","17","18","23","24","25","26","27","28","34",
               "35","36","37","38","45","46","47","48","56","57","58","67","68","78"]


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pair: Pair
    rationale: str


ROLES = {
    "single": "Choose independently as the lead analyst.",
    "airspace": "Look for geometric route choices or storm-bypass branches whose ambiguity is consequential.",
    "surveillance": "Look for cases where recent reports leave important route choices unresolved.",
    "team": "You are the lead analyst. Consider both independent proposals, then make your own selection.",
}
GOAL = (
    "A researcher can inspect exactly two of eight simulated clearance logs at issue. "
    "Each log reveals which of that flight's listed route continuations is assigned. "
    "Before an inspection the listed possibilities have equal prior mass. The other six cases "
    "use the mean of their possible predicted endpoints. Choose two reviews to minimize the "
    "mean horizontal error over all eight at ten minutes. All advice uses issue-time evidence. "
    "You do not know the assigned branches or actual future positions. Report the two ascending "
    "case numbers as a two-digit string and give one short reason."
)


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",",":"))


def make_turn(panel, role, menu, advice=None, replacement=False):
    index = dict(enumerate(sorted(menu["cases"]),1))
    prompt = canonical({"domain":menu["domain"],"region":menu["site"],"budget":menu["review_budget"],
                        "cases":{i:menu["cases"][k] for i,k in index.items()}})
    if advice:
        prompt += "\nIndependent proposals: " + canonical(advice)
    request = f"clearance-review-v1:{panel}:{role}" + (":retry" if replacement else "")
    return sdk.VisualTurn(request, role, GOAL+" "+ROLES[role], prompt, Review, MODEL, EFFORT, OUTPUT_TOKENS)


class Study:
    def __init__(self, dispatch):
        self.dispatch=dispatch
        self.lock=Lock()
        self.stop=Event()
        self.ledger=OUT/"billing.json"
        self.book=read(self.ledger) if self.ledger.exists() else {}

    def record(self):
        # In-flight reservations and returned usage share one locked ledger.
        tmp=self.ledger.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.book,indent=2)+"\n")
        tmp.replace(self.ledger)

    def call(self, panel, role, menu, advice=None):
        for replacement in (False,True):
            turn=make_turn(panel,role,menu,advice,replacement)
            rid=turn.request_id
            path=receipts.stage_two._receipt_path(OUT/"runs"/panel,rid)
            bound=ceiling(turn)
            with self.lock:
                if self.stop.is_set():
                    raise RuntimeError("Another worker stopped this batch")
                if path.exists():
                    record=read(path)
                    if record["status"]!="completed":
                        calls=record["provider_calls"]
                        if (not replacement and len(calls)==1 and calls[0]["http_status"]==400
                                and calls[0]["error_code"]=="invalid_response"
                                and calls[0]["response_id"] is None):
                            continue
                        raise RuntimeError(f"Unresolved request {rid}: {record['status']}, "
                                           f"provider codes {[c.get('error_code') for c in calls]}")
                else:
                    if not self.dispatch or rid in self.book:
                        raise RuntimeError(f"Missing or interrupted request {rid}")
                    held=sum(x["held"] for x in self.book.values())
                    if held+bound>CAP_USD*NANODOLLARS_PER_DOLLAR:
                        raise RuntimeError("The study cannot reserve its next request within $5")
                    self.book[rid]=dict(held=bound,reserve=bound)
                    self.record()
            try:
                answer,receipt=receipts._one(OUT,panel,turn,self.dispatch,self.stop)
            except RuntimeError:
                if not path.exists():
                    raise
                record=read(path)
                calls=record["provider_calls"]
                if (not replacement and len(calls)==1 and calls[0]["http_status"]==400
                        and calls[0]["error_code"]=="invalid_response" and calls[0]["response_id"] is None):
                    continue
                raise RuntimeError(f"Request {rid} failed: {[c.get('error_code') for c in calls]}") from None
            charge=round(receipt["estimated_cost_usd"]*NANODOLLARS_PER_DOLLAR)
            with self.lock:
                if self.book[rid]["reserve"]!=bound or charge>bound:
                    raise ValueError(f"Unexpected charge bound for {rid}")
                if self.dispatch:
                    self.book[rid]["held"]=charge
                    self.record()
                elif self.book[rid]["held"]!=charge:
                    raise ValueError(f"Receipt and ledger disagree for {rid}")
            return answer,receipt
        raise RuntimeError(f"Both attempts failed for {panel}/{role}")

    def decide(self, key, menu):
        replies={}
        order=["single","airspace","surveillance"]
        if int(key[-2:]) % 2:
            order=["airspace","surveillance","single"]
        for role in order:
            replies[role]=self.call(key,role,menu)
        advice={r:replies[r][0] for r in ("airspace","surveillance")}
        replies["team"]=self.call(key,"team",menu,advice)
        identifiers=sorted(menu["cases"])
        controls=sorted(identifiers,key=lambda i:(-menu["cases"][i]["endpoint_spread_m"],i))[:2]
        result={"endpoint_spread":controls}
        for role,(answer,receipt) in replies.items():
            result[role]={"choices":[identifiers[int(i)-1] for i in answer["pair"]],
                          "rationale":answer["rationale"],"receipt":receipt}
        print(key,"review pairs sealed",flush=True)
        return result


def run(action):
    dispatch=action=="dispatch"
    if dispatch and (OUT/"targets.json").exists():
        raise ValueError("Target release closes live dispatch")
    inputs={name:digest(OUT/name) for name in ("registry.json","issue.json","menus.json","forecasts.json",
                                             "assigned_log.json","protocol.json")}
    panels=read(OUT/"menus.json")["panels"]
    # Estimate the entire batch in advance. The live ledger enforces the cap
    # again on each actual prompt, including the specialists' replies.
    max_advice={"airspace":{"pair":"12","rationale":"x"*6144},
                "surveillance":{"pair":"12","rationale":"x"*6144}}
    reservation=sum(ceiling(make_turn(key,role,menu,max_advice if role=="team" else None))
                    for key,menu in panels.items() for role in ROLES)
    if reservation>CAP_USD*NANODOLLARS_PER_DOLLAR:
        raise ValueError("The matched batch exceeds the $5 advance reservation")
    if action=="preflight":
        print(f"{len(panels)} panels, {len(panels)*len(ROLES)} planned requests, "
              f"advance ceiling ${reservation/NANODOLLARS_PER_DOLLAR:.3f}")
        return
    study=Study(dispatch)
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_CALLS) as pool:
        pending={key:pool.submit(study.decide,key,menu) for key,menu in panels.items()}
        try:
            decisions={key:job.result() for key,job in pending.items()}
        except BaseException:
            study.stop.set()
            for job in pending.values():
                job.cancel()
            raise
    used={result[role]["receipt"]["provider_response_id"] for result in decisions.values() for role in ROLES}
    assert len(used)==len(decisions)*len(ROLES)
    seal=dict(inputs=inputs,scorer_source_sha256=digest(Path(__file__)),decisions=decisions,
              completed_calls=len(used),total_known_cost_usd=sum(
                  result[role]["receipt"]["estimated_cost_usd"] for result in decisions.values() for role in ROLES),
              maximum_accounted_usd=sum(x["held"] for x in study.book.values())/NANODOLLARS_PER_DOLLAR)
    save(OUT/"decision_seal.json",seal)
    print(f"Committed {len(used)} requests; at most ${seal['maximum_accounted_usd']:.4f} accounted",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["preflight","dispatch","replay"])
    args=parser.parse_args()
    with (OUT/"dispatch.lock").open("a") as handle:
        fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(args.action)
