"""SUBSTANTIVE. Freeze triplets from wind/track evidence, then compare on matched panels."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from math import comb, fsum, isclose
from pathlib import Path
from statistics import fmean

import numpy as np
from .prevailing_airspace import airspace_score
from .prevailing_surveillance import surveillance_score

OUT = Path(__file__).resolve().parents[1]/'outputs/forecast_pilot/atlantic_prevailing_winds_v1'
REGIMES = ('original','reversed','crosswind')
BUDGET = 3
BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 1211


def read(p):
    return json.loads(p.read_text())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def freeze_file(p, value):
    text = json.dumps(value,indent=2,allow_nan=False)+'\n'
    if p.exists() and p.read_text()!=text:
        raise ValueError(f'Frozen file differs: {p.name}')
    if not p.exists():
        p.write_text(text)


def categories(menu):
    heading = {i:r['heading_deg'] for i,r in menu.items()}
    exposure, signed = {}, {}
    for i,r in menu.items():
        along,cross = r['alongwind_mps'],r['crosswind_mps']
        if abs(cross)>abs(along):
            exposure[i]='cross'
            signed[i]='cross_right' if cross>0 else 'cross_left'
        else:
            signed[i]=exposure[i]='tail' if along>=0 else 'head'
    return {'direction':heading,'exposure':exposure,'signed_exposure':signed}


def balanced(menu,triplets,groups):
    # Compare integer discrepancies to avoid unequal ties from float arithmetic.
    total=Counter(groups.values());size=len(menu)
    def discrepancy(ids):
        counts=Counter(groups[i] for i in ids)
        return sum((size*counts[g]-len(ids)*n)**2 for g,n in total.items())
    ds=[discrepancy(t) for t in triplets]
    return [t for t,d in zip(triplets,ds) if d==min(ds)]


def ranks(scores):
    # Average tied ranks before combining roles. Ties in the combined ranking
    # are broken only by a profile/ID digest, fixed across wind regimes.
    return {k:sum(v<s for v in scores.values())+(sum(v==s for v in scores.values())-1)/2
            for k,s in scores.items()}


def prepare():
    panels=read(OUT/'issue.json')
    assert len(panels)==24
    decisions={}
    for cid,regimes in panels.items():
        decisions[cid]={}
        assert set(regimes)==set(REGIMES)
        for regime,menu in regimes.items():
            assert len(menu)==8
            keys=sorted(menu)
            triplets=list(combinations(keys,BUDGET))
            cats=categories(menu)
            controls={key:balanced(menu,triplets,labels) for key,labels in cats.items()}
            choices={'uniform':triplets,**controls}
            ar=ranks({t:airspace_score(menu,t)[:2] for t in triplets})
            sr=ranks({t:round(surveillance_score(menu,t),12) for t in triplets})
            tie=lambda t:sha256((cid+'|'+','.join(t)).encode()).hexdigest()
            for label,rank in [('airspace',ar),('surveillance',sr),('team',{t:ar[t]+sr[t] for t in triplets})]:
                choices[label]=[min(triplets,key=lambda t:(rank[t],tie(t)))]
            assert choices['direction']==choices['signed_exposure']
            assert choices['exposure']==(triplets if regime=='crosswind' else choices['direction'])
            decisions[cid][regime]=choices
    frozen=dict(issue_sha256=digest(OUT/'issue.json'),protocol_sha256=digest(OUT/'protocol.json'),
                sources={p.name:digest(p) for p in [Path(__file__),Path(__file__).with_name('prevailing_airspace.py'),
                                                     Path(__file__).with_name('prevailing_surveillance.py')]},
                choices=decisions)
    freeze_file(OUT/'selections.json',frozen)
    return frozen


def estimate(ids,groups,values):
    population=Counter(groups.values())
    selected=defaultdict(list)
    for i in ids:
        selected[groups[i]].append(values[i])
    if set(selected)!=set(population):
        return fmean(values[k] for k in ids),True
    return fsum(n*fmean(selected[g])/len(values) for g,n in population.items()),False


def contrast(rows, left, right):
    # First reduce the three paired regimes to one difference per profile.
    grouped=defaultdict(list)
    for r in rows:
        grouped[(r['site'],r['balanced'],r['profile'])].append(r['scores'][left]['direction']-r['scores'][right]['direction'])
    by_stratum=defaultdict(list)
    for (site,mix,_),values in grouped.items():
        assert len(values)==3
        by_stratum[(site,mix)].append(fmean(values))
    rng=np.random.default_rng(BOOTSTRAP_SEED)
    draws=np.zeros(BOOTSTRAP_DRAWS)
    for key,values in sorted(by_stratum.items()):
        draws+=rng.choice(values,(BOOTSTRAP_DRAWS,len(values)),replace=True).sum(axis=1)
    return dict(mean_difference_m=fmean(fmean(v) for v in grouped.values()),
                profile_bootstrap_95_m=np.quantile(draws/len(grouped),[.025,.975]).tolist())


def score():
    decisions=prepare()['choices']
    evidence=read(OUT/'issue.json');truth=read(OUT/'outcomes.json')
    if set(truth)-set(decisions):raise ValueError('Unknown profile')
    rows=[]
    for cid in sorted(truth):
        assert set(truth[cid])==set(REGIMES)
        for regime in REGIMES:
            menu=evidence[cid][regime]
            outcomes=truth[cid][regime]
            assert set(menu)==set(outcomes)
            cats=categories(menu)
            effect={i:r['interaction_m'] for i,r in outcomes.items()};mu=fmean(effect.values())
            scores={};fallback={}
            for policy,groups in decisions[cid][regime].items():
                losses=defaultdict(list);missing=Counter()
                for subset in groups:
                    losses['equal'].append(abs(fmean(effect[i] for i in subset)-mu))
                    for k,labels in cats.items():
                        v,failed=estimate(subset,labels,effect)
                        losses[k].append(abs(v-mu));missing[k]+=failed
                scores[policy]={k:fmean(v) for k,v in losses.items()}
                fallback[policy]=dict(missing)
            err={h:fmean(outcomes[i]['mean_endpoint_error_m'] for i in outcomes if cats['direction'][i]==h) for h in (90,270)}
            highest=sorted(outcomes,key=lambda i:outcomes[i]['mean_endpoint_error_m'],reverse=True)[:2]
            rows.append(dict(profile=cid,site='gander_shanwick' if 'gander' in cid else 'new_york_santa_maria',
                             balanced=sum(h==90 for h in cats['direction'].values())==4,
                             regime=regime,scores=scores,fallback_counts=fallback,
                             east_error_m=err[90],west_error_m=err[270],east_minus_west_m=err[90]-err[270],
                             eastbound_among_top_two=sum(cats['direction'][i]==90 for i in highest),
                             panel_mean_effect_m=mu))
    if not rows:raise ValueError('No usable profiles')
    summary={}
    for regime in REGIMES:
        take=[r for r in rows if r['regime']==regime]
        summary[regime]=dict(profiles=len(take),
             eastbound_higher=sum(r['east_minus_west_m']>0 for r in take),
             eastbound_among_top_two=sum(r['eastbound_among_top_two'] for r in take),
             east_minus_west_m=fmean(r['east_minus_west_m'] for r in take),
             loss_m={a:{w:fmean(r['scores'][a][w] for r in take) for w in rows[0]['scores'][a]} for a in rows[0]['scores']})
    high={mode:{r['profile']:r['east_minus_west_m'] for r in rows if r['regime']==mode} for mode in REGIMES}
    result=dict(summary=summary,matched_profiles=len(truth),excluded_profiles=sorted(set(evidence)-set(truth)),
                heading_ranking_flips=sum(high['original'][ci]*high['reversed'][ci]<0 for ci in truth),
                team_minus_direction=contrast(rows,'team','direction'),
                team_minus_exposure=contrast(rows,'team','exposure'),
                seal_sha256=digest(OUT/'selections.json'),outcomes_sha256=digest(OUT/'outcomes.json'),rows=rows)
    freeze_file(OUT/'results.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','score'])
    action=parser.parse_args().action
    if action=='prepare': prepare()
    else: score()
