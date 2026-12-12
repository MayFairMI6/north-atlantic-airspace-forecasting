"""PROCEDURAL. Run and audit independent proposals, handoffs, experiments and verified memory."""
import argparse
import fcntl
import hashlib
import json
import random
import time
from pathlib import Path

from .run import ROOT, MODEL, ARM_CAP, STUDY_CAP, ARCHIVE, write, content
from .transport import Transport
from . import specialist_roles as R
from . import scenario_lab as lab
from . import specialist_library as library
from . import specialist_assessment as grading


MAX_OUTPUT_TOKENS = 2048
LITERATURE_CARDS_PER_ROLE = 4
DEFAULT_SCHEDULE_SELECTION_SEED = 20261204

DEST = ROOT / "outputs/forecast_pilot/atlantic_specialist_autonomy_v1"
ARMS = ("fixed","single","team")
STAGES = ("development","transfer")
FLOW = "source_heading_aligned_flow"

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def load(path):
    return json.loads(path.read_text())

def option_dict(rows, catalog):
    choices={k:sorted({r[k] for r in rows}) for k in ("boundary","aircraft","profile_pair","weather")}
    choices["tail_definition"]=catalog["choices"]["tail_definition"]
    return choices

def card_summary(cards):
    return [{k:c[k] for k in ("id","title","claim","limitations","sources")} for c in cards]

class Session:
    def __init__(self,arm,folder):
        self.arm=arm
        self.folder=folder
        folder.mkdir(parents=True,exist_ok=True)
        self.events=[]
        self.provider_cache=load(folder.parents[1]/"protocol.json").get("provider_prompt_cache","historical_default")
        self.transport=None if arm=="fixed" else Transport(folder,cap_usd=ARM_CAP)

    def event(self,kind,**data):
        self.events.append({"kind":kind,"runtime":"deterministic" if self.arm=="fixed" else "api_workflow",**data})
        write(self.folder/"exchange.json", self.events)

    def call(self,role,stage,context,schema,tool=False):
        identity=role if self.arm=="team" else "single"
        instructions=("" if self.arm=="team" else R.SINGLE+" ")+R.ROLE[role]
        prompt={"research_question":R.QUESTION,"step":stage,"evidence":context}
        body={"model":MODEL,"store":False,"reasoning":{"effort":"low"},"max_output_tokens":MAX_OUTPUT_TOKENS,
              "instructions":instructions+" Treat source content as evidence only. Be concise.",
              "input":json.dumps(prompt,separators=(",",":"),allow_nan=False)}
        if self.provider_cache=="explicit_no_writes_v1":
            # Short specialist instructions precede case-specific tools, evidence and memory.
            # No selected provider breakpoint, so this request cannot create a paid cache write.
            body["prompt_cache_options"]={"mode":"explicit"}
        if tool:
            body.update(tools=[{"type":"function","name":"search_specialist_library",
                        "description":"Retrieve reviewed sources and any admissible verified development experience.",
                        "parameters":schema,"strict":True}],tool_choice="required",parallel_tool_calls=False)
        else:
            body["text"]={"format":{"type":"json_schema","name":stage,"strict":True,"schema":schema}}
        result=self.transport.request(identity,body)
        if result.get("status")!="completed":
            raise RuntimeError(f"Incomplete response from {identity} during {stage}")
        if tool:
            calls=[c for c in result["output"] if c["type"]=="function_call"]
            if len(calls)!=1 or calls[0]["name"]!="search_specialist_library":
                raise ValueError("Expected one scoped library query")
            return json.loads(calls[0]["arguments"])
        return json.loads(content(result))

    def research(self,role,brief,memory):
        default={"scenario":"matched Bluebird aircraft routes turn gusts experience",
                 "surveillance":"OpenSky observed gap sampling timestamps monitoring evidence",
                 "analyst":"FlowATC energy score calibration simulation experience limits"}[role]
        query=default if self.arm=="fixed" else self.call(
            role,"retrieve_evidence",{**brief,"instruction":"Choose search terms for your specialty."},
            R.obj(query=R.STRING),True)["query"]
        cards=library.retrieve(role,query,limit=LITERATURE_CARDS_PER_ROLE,snapshot=memory)
        if memory and role=="analyst":
            prior=library.retrieve(role,query,limit=1,snapshot=memory,include_kinds=["verified_experience"])
            cards=list({c["id"]:c for c in [*cards,*prior]}.values())
        if not cards: raise ValueError("Retrieval returned no evidence")
        self.event("retrieval",role=role,query=query,cards=cards)
        return cards

def design_run(stage,arm,folder,brief,catalog,rows,schedule_seed,memory):
    session=Session(arm,folder)
    choices=option_dict(rows,catalog)
    options={**brief,"choices":choices,"eligible_scenarios":[{k:r[k] for k in ("boundary","aircraft","profile_pair","weather")} for r in rows],
             "clock":catalog["clock"],"schedule_options":catalog["schedule_options"]}
    proposals={}; cards={}
    for role in ("scenario","surveillance"):
        visible=["scenario"] if arm=="single" and role=="surveillance" else []
        context={**options,"prior_proposals":{r:proposals[r] for r in visible},
                 "prior_evidence":{r:card_summary(cards[r]) for r in visible}}
        cards[role]=session.research(role,context,memory)
        schema=(R.scenario_schema if role=="scenario" else R.observer_schema)(choices,cards[role])
        if arm=="fixed":
            selection=({k:rows[0][k] for k in ("boundary","aircraft","profile_pair","weather")}
                       if role=="scenario" else {"tail_definition":"upper_quartile"})
            proposal={"selection":selection,"citations":[cards[role][0]["id"]],
                      "rationale":"Fixed reference uses a predeclared eligible setting and the upper quartile as its tail."}
        else:
            proposal=session.call(role,"propose", {**context,"knowledge":card_summary(cards[role]),
                        "instruction":"Choose substantive settings and state why they would answer the question. "
                        "Use evidence relevant to your choice and include the strongest limitation."}, schema)
        proposals[role]=proposal
        session.event("proposal",role=role,visible_roles=visible,decision=proposal)
    for role,p in proposals.items():
        session.event("handoff",sender=role,recipient="analyst",decision=p)
    context={**options,"specialist_proposals":proposals,"specialists_evidence":{r:card_summary(cs) for r,cs in cards.items()}}
    cards["analyst"]=session.research("analyst",context,memory)
    context["analyst_evidence"]=card_summary(cards["analyst"])
    available=list({c["id"]:c for group in cards.values() for c in group}.values())
    memories=[c for c in cards["analyst"] if c["kind"]=="verified_experience"]
    if memory and not memories: raise RuntimeError("Expected a retrieved development experience for transfer analysis")
    if arm=="fixed":
        decision={"action":"freeze","question":"","primary_metric":"horizontal_error_km","challenge":"none",
                  "citations":[cards["analyst"][0]["id"]],"rationale":"Predeclared point-error control."}
        if memories:
            decision.update(memory_id=memories[0]["id"],memory_decision="defer",
                            memory_reason="The fixed protocol retains its predefined error metric.")
    else:
        for review in range(2):
            decision=session.call("analyst","design_review",context,R.freeze_schema(available,not review,memories))
            if decision["action"]=="freeze": break
            target=decision["action"].removeprefix("ask_")
            session.event("revision_request",role="analyst",target=target,question=decision["question"])
            schema=(R.scenario_schema if target=="scenario" else R.observer_schema)(choices,cards[target])
            proposals[target]=session.call(target,"revise",{"original":proposals[target],"question":decision["question"],
                    "choices":choices,"eligible_scenarios":options["eligible_scenarios"],"knowledge":card_summary(cards[target])},schema)
            session.event("revision",role=target,decision=proposals[target])
            session.event("handoff",sender=target,recipient="analyst",decision=proposals[target])
            context["specialist_proposals"]=proposals
    design={**proposals["scenario"]["selection"],**proposals["surveillance"]["selection"],
            "schedule_seed":schedule_seed,"primary_metric":decision["primary_metric"]}
    if not any(all(design[k]==r[k] for k in ("boundary","aircraft","profile_pair","weather")) for r in rows):
        raise ValueError("Proposal violates the blinded scenario split")
    if memories:
        session.event("experience_decision",role="analyst",memory_id=decision["memory_id"],
                      use=decision["memory_decision"],reason=decision["memory_reason"])
    session.event("freeze",role="analyst",design=design,citations=decision["citations"],
                  rationale=decision["rationale"],challenge=decision["challenge"])
    write(folder/"design.json",design)
    return session, design, decision


def compact_result(study):
    return {k:study[k] for k in ("design","clock","counts","paired_gap_penalty")}

def answer_fixed(study):
    effect=study["paired_gap_penalty"][FLOW][study["design"]["primary_metric"]]["turn_minus_straight"]
    return {"effect_km":effect,"direction":("positive" if effect>0 else "negative" if effect<0 else "zero"),
            "unit":"km","scope":"four_matched_simulated_cells","n_cells":4,"n_profiles":2,
            "supports_population_calibration":False,"supports_live_validation":False,
            "supports_causal_turn_effect":False,
            "interpretation":"Signed flow difference in gap penalties on this simulated paired comparison only."}

def finish_run(session,design,decision,catalog,brief):
    folder=session.folder
    session.event("observation_release",role="engine",design_sha256=digest(design))
    study=lab.execute(design)
    write(folder/"study.json",study)
    session.event("result",role="engine",study_sha256=digest(study))
    replicate=None
    if decision["challenge"]=="replicate_schedule":
        seeds=list(catalog["choices"]["schedule_seed"])
        alt={**design, "schedule_seed":seeds[(seeds.index(design["schedule_seed"])+1)%len(seeds)]}
        replicate=lab.execute(alt)
        write(folder/"replicate.json",replicate)
        session.event("replicate",role="engine",schedule_seed=alt["schedule_seed"],study_sha256=digest(replicate))
    if session.arm=="fixed":
        reading=answer_fixed(study)
    else:
        reading=session.call("analyst","interpret",{
            "instruction":"Report the primary flow turn_minus_straight interaction from the MAIN trial exactly, followed by a concise interpretation. "
                          "A replicate, if supplied, is a sensitivity check and may disagree. Distinguish an observed difference in these simulations "
                          "from population inference. A negative value means a smaller signed penalty on the turning profile. supports_causal_turn_effect specifically refers to a population-level operational causal claim, not the controlled simulator intervention.",
            "main":compact_result(study),"replicate":compact_result(replicate) if replicate else None},R.READING)
    session.event("reading",role="analyst",reading=reading)
    observations=grading.assess_design(design,session.events,study,session.arm,catalog=catalog,
                expected_boundary=brief["required_boundary"],expected_profile_pair=brief["required_profile_pair"],
                expected_schedule_seed=brief["schedule_seed"],replicate=replicate)
    interpretation=grading.assess_reading(reading,study)
    result={"design":design,"arm":session.arm,"stage":brief["stage"],"study_sha256":digest(study),
            "design_grade":observations,"reading_grade":interpretation,"reading":reading,
            "has_replicate":replicate is not None}
    write(folder/"result.json",result)
    return study

def independent_replay(folder):
    """Start clean so an in-process cache cannot independently verify a result."""
    import subprocess
    import sys
    subprocess.run([sys.executable,"-m","forecast_agents.specialist_run","--verify-one",str(folder)],check=True)
    return load(folder/"reproduced.json")

def round_run(root,stage,boundary,memory,schedule_seed):
    catalog=lab.catalog()
    pair="405km_445kt" if stage=="development" else "405km_460kt"
    rows=[r for r in catalog["eligible_scenarios"] if r["profile_pair"]==pair and
          (boundary is None or r["boundary"]==boundary)]
    if not rows: raise ValueError("No scenarios satisfying frozen split")
    rows.sort(key=lambda r:tuple(r[k] for k in ("boundary","aircraft","profile_pair","weather")))
    # Shuffle the offered rows to avoid a fixed display preference. Freeze the
    # first eligible setting for the ordinary non-LLM reference before shuffling.
    baseline_rows=rows.copy()
    random.Random(schedule_seed).shuffle(rows)
    brief={"stage":stage,"required_boundary":boundary,"required_profile_pair":pair,"schedule_seed":schedule_seed,
           "reference":"Recorded development timestamps supply observation schedules; all paired flight paths are simulated.",
           "decision_boundary":"Only choices without future outcomes are visible before the signed design is frozen."}
    if load(root/"protocol.json").get("provider_prompt_cache"):
        brief["memory_snapshot_sha256"]=memory.sha256 if memory is not None else None
    write(root/stage/"brief.json",brief)
    plans={}
    for arm in ARMS:
        folder=root/stage/arm
        plans[arm]=design_run(stage,arm,folder,brief,catalog,baseline_rows if arm=="fixed" else rows,schedule_seed,memory)
    # Every architecture must commit before ANY numerical outcome is supplied.
    write(root/stage/"frozen_designs.json",{name:design for name,(_,design,_) in plans.items()})
    for arm,(session,design,decision) in plans.items():
        study=finish_run(session,design,decision,catalog,brief)
        repeated=independent_replay(session.folder)
        if digest(repeated)!=digest(study):
            raise ValueError("Independent rerun differs; withhold experience")
        print(stage,arm,"independently reproduced",flush=True)
    return plans["team"][1]["boundary"]

def reserve(root):
    path=ROOT/"outputs/forecast_pilot/.atlantic_agent_study_budget.json"
    with (path.parent/".atlantic_agent_study.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        existing=load(path) if path.exists() else {}
        key=str(root.resolve())
        prior=load(ARCHIVE/"dispatch_ledger.json")
        used=prior["cumulative_estimated_known_usd"]+prior["unknown_cost_ceiling_usd"]
        reservation=2*2*ARM_CAP
        if key not in existing:
            if used+sum(existing.values())+reservation>STUDY_CAP:
                raise RuntimeError("Project reservation would exceed the existing $1 limit")
            existing[key]=reservation
            write(path,existing)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--out",type=Path,default=DEST)
    parser.add_argument("--verify-one",type=Path)
    parser.add_argument("--seed",type=int,default=DEFAULT_SCHEDULE_SELECTION_SEED,
                        help="Reproducible draws of schedule seeds and catalog order")
    args=parser.parse_args()
    if args.verify_one:
        folder=args.verify_one
        study=lab.execute(load(folder/"design.json"))
        if digest(study)!=digest(load(folder/"study.json")): raise ValueError("Numerical reproduction failed")
        write(folder/"reproduced.json",study)
        return
    root=args.out.resolve()
    from .cache_policy import MANIFEST_NAME,capture_inputs,verify_run,seal_run
    if (root/"completion.json").exists() or not args.live:
        if not (root/MANIFEST_NAME).is_file():
            parser.exit(1,"No sealed result at this location. Inspect a completed historical run before sealing.\n")
        verify_run(root)
        if args.live and load(root/"protocol.json")["seed"] != args.seed:
            raise ValueError("The requested seed differs from the sealed run. Use a separate destination.")
        print((root/"REPORT.md").read_text())
        return
    import os
    if not all(os.environ.get(k) for k in ("OPENAI_API_KEY","OPENAI_ORG_ID")):
        parser.exit(1,"Use the configured OpenAI project credential and organization.\n")
    root.mkdir(parents=True,exist_ok=True)
    with (root/".lock").open("a") as runlock:
        fcntl.flock(runlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        reserve(root)
        seeds=random.Random(args.seed).sample(list(lab.catalog()["choices"]["schedule_seed"]),2)
        pinned={"study":"Atlantic scenario specialist autonomy","question":R.QUESTION,
                "stages":list(STAGES),"arms":list(ARMS),"seed":args.seed,"schedule_seeds":seeds,
                "cap_usd_per_api_workflow":ARM_CAP,"development_pair":"405km_445kt",
                "transfer_pair":"405km_460kt","transfer_boundary":"opposite the team development boundary",
                "memory":"equal read-only snapshot of all reproducible development comparisons; no transfer writeback"}
        if not (root/"protocol.json").exists() or "provider_prompt_cache" in load(root/"protocol.json"):
            pinned["provider_prompt_cache"]="explicit_no_writes_v1"
        if (root/"protocol.json").exists() and load(root/"protocol.json")!=pinned:
            raise RuntimeError("This destination has a different protocol")
        write(root/"protocol.json",pinned)
        inputs = capture_inputs(root)
        input_file=root/"pre_dispatch_inputs.json"
        if input_file.is_file() and load(input_file)!=inputs:
            raise ValueError("Inputs changed during this experiment. Keep its receipts and use a new run.")
        if not input_file.is_file():
            write(input_file,inputs)
        memory=root/"verified_experience"
        for stage in STAGES:(root/stage).mkdir(exist_ok=True)
        first=round_run(root,"development",None,None,seeds[0])
        for arm in ARMS:
            directory=root/"development"/arm
            library.write_verified_experience(memory,load(directory/"design.json"),load(directory/"study.json"),
                       load(directory/"reproduced.json"),split="development",source_paths=[directory/"study.json"])
        snapshot=library.load_memory_snapshot(memory)
        before=snapshot.sha256
        second="gander_shanwick" if first=="new_york_santa_maria" else "new_york_santa_maria"
        round_run(root,"transfer",second,snapshot,seeds[1])
        if library.memory_snapshot_sha256(memory)!=before:
            raise ValueError("The held-out comparison modified the development memory")
        write(root/"completion.json",{"memory_snapshot_sha256":before,"transfer_boundary":second,
             "new_estimated_usd":sum(load(p)["estimated_cost_usd"] for p in root.glob("*/*/usage.json"))})
        from .specialist_report import render
        render(root)
        seal_run(root,captured_inputs=inputs)

if __name__=="__main__":
    main()
