"""SUBSTANTIVE. Score sealed review decisions on identical realized Bluebird targets."""
from collections import defaultdict
from itertools import combinations
import json
from statistics import fmean

import numpy as np

from .intent_forecasts import GEOD, METHODS
from .review_panels import OUT, digest, read, save

BOOTSTRAP_DRAWS = 4000
BOOTSTRAP_SEED = 924
METRICS = ("horizontal_m","energy_m")
POLICIES = ("none","uniform","endpoint_spread","single","team","hindsight")
BUDGET = 2


def geodetic_error(pos,target):
    lat,lon=pos
    target_lat,target_lon=target
    return GEOD.inv(lon,lat,target_lon,target_lat)[2]


def score_case(spec,target,branch,method):
    lat,lon=spec["origin"]
    scale=np.asarray(spec["scale_m_per_degree"])
    target_en=(np.asarray(target)[::-1]-[lon,lat])*scale
    conditional=np.asarray(spec["points"][method][branch])
    points=np.array(list(spec["points"][method].values()))
    unconditional=points.mean(axis=0)
    raw=spec["bare_velocity_en_m"] if method==METHODS[0] else spec["bare_flow_en_m"]
    bare=np.asarray(raw).reshape(-1,2)
    mixtures={name:bare+off for name,off in spec["branches"].items()}
    before=np.concatenate(list(mixtures.values()))
    after=mixtures[branch]

    def energy(ensemble):
        target_distances=np.linalg.norm(ensemble-target_en,axis=-1)
        pairwise=np.linalg.norm(ensemble[:,None,:]-ensemble[None,:,:],axis=-1)
        return float(target_distances.mean()-pairwise.mean()/2)

    return {"unreviewed":dict(horizontal_m=geodetic_error(unconditional,target),energy_m=energy(before)),
            "reviewed":dict(horizontal_m=geodetic_error(conditional,target),energy_m=energy(after)),
            "unreviewed_position":unconditional.tolist(),"reviewed_position":conditional.tolist()}


def panel_scores(outcomes,selection):
    ids=tuple(sorted(outcomes))
    sets=list(combinations(ids,BUDGET))
    for label, selected in selection.items():
        if len(selected)!=BUDGET or not set(selected)<=set(ids) or len(set(selected))!=BUDGET:
            raise ValueError(f"Invalid review budget or selection: {label}")

    def loss(selected, metric):
        return fmean(row["reviewed" if key in selected else "unreviewed"][metric] for key,row in outcomes.items())

    result={m:{} for m in METRICS}
    for metric in METRICS:
        random_losses=[loss(pair,metric) for pair in sets]
        z=result[metric]
        z["none"]=loss((),metric)
        z["uniform"]=fmean(random_losses)
        z["hindsight"]=min(random_losses)
        for label, selected in selection.items():
            z[label]=loss(selected,metric)
        one_case_gains=[row["unreviewed"][metric]-row["reviewed"][metric] for row in outcomes.values()]
        assert abs(z["uniform"]-(z["none"]-sum(one_case_gains)*BUDGET/len(ids)**2)) < 1e-7
    return result


def paired(rows,metric,right):
    groups=defaultdict(list)
    for row in rows:
        scores=row["scores"][metric]
        groups[row["site"]].append(scores["team"]-scores[right])
    rng=np.random.default_rng(BOOTSTRAP_SEED)
    samples=np.zeros(BOOTSTRAP_DRAWS)
    for _,values in sorted(groups.items()):
        samples+=rng.choice(values,size=(BOOTSTRAP_DRAWS,len(values)),replace=True).sum(axis=1)
    diffs=[d for block in groups.values() for d in block]
    return dict(mean_m=fmean(diffs),interval_95_m=np.quantile(samples/len(diffs),[.025,.975]).tolist(),
                lower=sum(d<0 for d in diffs),ties=sum(d==0 for d in diffs),higher=sum(d>0 for d in diffs))


def audit_options(seal, menus):
    from .review_decisions import ROLES, Review, ceiling, make_turn, NANODOLLARS_PER_DOLLAR
    ledger=read(OUT/"billing.json")
    found=set()
    for panel, options in seal["decisions"].items():
        advice={}
        for role in ROLES:
            item=options[role]
            meta=item["receipt"]
            path=OUT/meta["receipt_path"]
            receipt=read(path)
            answer=Review.model_validate(receipt["output"]).model_dump()
            found.add(meta["provider_response_id"])
            assert digest(path)==meta["receipt_sha256"]
            rid=meta["request_id"]
            turn=make_turn(panel,role,menus[panel],advice if role=="team" else None,rid.endswith(":retry"))
            assert rid==turn.request_id and rid==receipt["request_id"] and receipt["status"]=="completed"
            from hashlib import sha256
            assert receipt["request"]["prompt_sha256"]==sha256(turn.prompt.encode()).hexdigest()
            assert receipt["request"]["instructions_sha256"]==sha256(turn.instructions.encode()).hexdigest()
            assert ledger[rid]["reserve"]==ceiling(turn)
            call,=receipt["provider_calls"]
            assert ledger[rid]["held"]==call["cost_nanodollars"]
            assert [sorted(menus[panel]["cases"])[int(i)-1] for i in answer["pair"]]==item["choices"]
            if role in ("airspace","surveillance"):
                advice[role]=answer
        ranked=sorted(menus[panel]["cases"],key=lambda k:(-menus[panel]["cases"][k]["endpoint_spread_m"],k))
        assert options["endpoint_spread"]==ranked[:BUDGET]
    assert len(found)==len(menus)*len(ROLES)==seal["completed_calls"]
    assert sum(r["held"] for r in ledger.values())/NANODOLLARS_PER_DOLLAR==seal["maximum_accounted_usd"]<=5


def run():
    menus=read(OUT/"menus.json")
    seal=read(OUT/"decision_seal.json")
    for name,checksum in seal["inputs"].items():
        if digest(OUT/name)!=checksum:
            raise ValueError(f"Sealed study artifact changed: {name}")
    assert set(menus["panels"])==set(seal["decisions"])
    audit_options(seal,menus["panels"])
    # Load targets only after sealing and checking every receipt.
    target_file=read(OUT/"targets.json")
    forecasts=read(OUT/"forecasts.json")["panels"]
    assignments=read(OUT/"assigned_log.json")["panels"]
    if set(target_file["panels"]) | set(target_file["failures"]) != set(menus["panels"]):
        raise ValueError("Target release is missing panels")
    detail=[]
    for panel, targets in target_file["panels"].items():
        menu=menus["panels"][panel]
        assert set(targets)==set(menu["cases"])==set(assignments[panel])
        truth={}
        for key,t in targets.items():
            branch=assignments[panel][key]
            if menu["domain"]=="route":
                p=t["branches"][branch]
                truth[key]=[p["lat_deg"],p["lon_deg"]]
            else:
                truth[key]=t[branch]["target"]
        decisions=seal["decisions"][panel]
        selections={role:decisions[role]["choices"] for role in ("single","team")}
        selections["endpoint_spread"]=decisions["endpoint_spread"]
        for method in METHODS:
            cases={k:score_case(forecasts[panel][k],t,assignments[panel][k],method) for k,t in truth.items()}
            detail.append(dict(panel=panel, domain=menu["domain"],site=menu["site"],method=method,
                               selections=selections, scores=panel_scores(cases,selections), cases=cases,
                               actual_endpoints=truth, assigned_continuations=assignments[panel]))
    summary={}
    for domain in ("route","storm"):
        summary[domain]={}
        for method in METHODS:
            rows=[r for r in detail if (r["domain"],r["method"])==(domain,method)]
            if not rows:
                raise ValueError(f"No scored {domain} panels")
            mean = {m:{p:fmean(r["scores"][m][p] for r in rows) for p in POLICIES} for m in METRICS}
            summary[domain][method]=dict(panels=len(rows), mean=mean,
                # Convert a change in eight-case panel mean back to total
                # gain and divide by the number of reviews used.
                horizontal_gain_per_review_m={
                    p:len(rows[0]["cases"])*(mean["horizontal_m"]["none"]-mean["horizontal_m"][p])/BUDGET
                    for p in POLICIES if p!="none"
                },
                team_minus_spread={m:paired(rows,m,"endpoint_spread") for m in METRICS},
                team_minus_single={m:paired(rows,m,"single") for m in METRICS},
                nonpilot_team_minus_spread=paired([r for r in rows if not r["panel"].endswith("_01")],
                                                  "horizontal_m","endpoint_spread"))
    result=dict(summary=summary,issue_failures=menus["failures"],target_failures=target_file["failures"],
                decision_sha256=digest(OUT/"decision_seal.json"),target_sha256=digest(OUT/"targets.json"),
                panels_verified=len(target_file["panels"]),api={k:seal[k] for k in (
                    "completed_calls","total_known_cost_usd","maximum_accounted_usd")}, detail=detail)
    save(OUT/"results.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="detail"},indent=2))


if __name__=="__main__":
    run()
