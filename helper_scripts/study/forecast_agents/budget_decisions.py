"""SUBSTANTIVE. Seal fresh scenario choices before any Bluebird panel outcomes exist.

Run with the pinned visual environment. Only the dispatch command can spend money.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from threading import Event, Lock
from typing import Literal
import argparse
import fcntl
import json
import time

from PIL import Image
from pydantic import ConfigDict, create_model

from . import geometry_router as router
from . import map_reading as records
from . import mixed_panel_routing as original
from . import visual_sdk as sdk

ROOT = records.ROOT / 'outputs/forecast_pilot/atlantic_weighting_v1'
ARMS = ('single','team','selective')
BUDGETS = (2,3,4)
CAP = 10_000_000_000  # nanodollars
MODEL = original.LUNA
REVIEWER = original.ASTRA
QUESTION = (
    "Which scenarios represent the eight-case mean effect of a longer reporting gap on a turn? "
    "For each case the effect is (turn error with long gap minus turn error with typical gap) minus "
    "the same contrast on a straight route. The target is the equally weighted mean signed effect "
    "over the entire panel. Minimize the absolute discrepancy from that target. Actual outcomes are "
    "hidden. Any distinct subset of the requested size is allowed. Use issue-time evidence only."
)
ROLES = {
    'airspace': 'Independently propose a subset from airspace geometry, flight directions, altitudes and winds.',
    'surveillance': 'Independently propose a subset considering observation timing, coverage and uncertainty.',
    'analyst': 'You are the lead analyst. Choose your own subset. You may accept or replace any suggestions.',
}
READER = (
    'Independently interpret these ordered Bluebird maps. For each candidate, does its closed forecast '
    'region touch or span the meridian in the last frame of its wind condition? True includes tangency. '
    'Give one short observation citing issue time and visible evidence about where scenario diversity '
    'matters. Do not infer a realized flight maneuver. No outcomes are available.'
)
MAX_TOKENS = 2048


def compact(value):
    return json.dumps(value, sort_keys=True, separators=(',',':'))


def selection_schema(k):
    # An enum prevents duplicates and impossible subsets even when IDs change by profile.
    codes = tuple(''.join(group) for group in combinations('12345678', k))
    return create_model(f'Choose{k}', __config__=ConfigDict(extra='forbid'),
                        indices=(Literal[codes],...), rationale=(str,...))


def reader_schema(menu):
    fields = {c['candidate_id']:(bool,...) for c in menu['candidates']}
    return create_model('MapReading', __config__=ConfigDict(extra='forbid'), evidence=(str,...), **fields)


def configuration(manifest):
    return dict(study='Direction weighting and advisory value in eight-scenario Bluebird panels',
                budgets=list(BUDGETS), arms=list(ARMS), maximum_rounds=2, profile_order=manifest['profile_order'],
                primary='Round 1 paired absolute loss, selective three-case direction weighting minus equal weighting',
                secondary='Profile averages over both rounds, fixed development comparator and routed advice effect',
                sampling='10000 paired profile bootstrap replicates by boundary and composition; seed 1211',
                masks='Independent recommendations per budget and round. Hold visual readings fixed across budgets and rounds.',
                routing='Any Luna classification disagreement or ambiguous outline. Reuse the team response if no trigger.',
                instructions=ROLES, goal=QUESTION, reader_prompt=READER, luna=list(MODEL), astra=list(REVIEWER),
                limit_usd=10, max_concurrency=3, max_output_tokens=MAX_TOKENS,
                pricing='Standard, 2026-12-11, input/cached/write30m/output USD per million',
                rates={'luna':[0.1,0.01,0.125,0.5], 'astra':[8,0.4,10,40]},
                inputs={n:records.digest(ROOT/n) for n in ('input_manifest.json','estimator_protocol.json','grid_registration.json')},
                code={p.name:records.digest(p) for p in (Path(__file__),Path(router.__file__),Path(sdk.__file__),
                      Path(__file__).with_name('budget_estimators.py'))})


def ceiling(turn):
    # One token per UTF-8 byte, serialized response schema plus envelope margin.
    # Reserve up to 4096 image tokens per approved 1716 x 1162 high-detail map.
    size = len((turn.prompt+turn.instructions+compact(sdk._output_schema(turn).json_schema())).encode()) + 2048
    for path in turn.image_paths:
        with Image.open(path) as im:
            if max(im.size)>2048:
                raise ValueError('Recheck map token ceiling')
        size += 4096
    if size > 272000:
        raise ValueError('Long-context pricing outside protocol')
    prices=sdk._PRICES[turn.model]
    return size*max(prices[:3]) + turn.max_output_tokens*prices[4]


class Study:
    def __init__(self, dispatch):
        self.dispatch=dispatch
        self.lock=Lock()
        self.stop=Event()
        self.ledger=ROOT/'billing.json'
        self.book=records.read(self.ledger) if self.ledger.exists() else {}
        self.calls={}

    def call(self,cid,turn):
        rid=turn.request_id
        bound=ceiling(turn)
        folder=ROOT/'runs'/cid
        path=original.stage_two._receipt_path(folder,rid)
        with self.lock:
            if not path.exists():
                if not self.dispatch or rid in self.book or self.stop.is_set():
                    raise RuntimeError(f'Cannot replay or duplicate {rid}')
                held=sum(r['held'] for r in self.book.values())
                bucket = 'review' if turn.model == REVIEWER[0] else ('repeat' if rid.split(':')[-2]=='2' else 'base')
                allocated = {'base':3, 'review':5, 'repeat':2}[bucket] * 1_000_000_000
                used = sum(r['held'] for r in self.book.values() if r['bucket']==bucket)
                if held+bound > CAP or used+bound > allocated:
                    raise RuntimeError('Spending limit reached before request')
                self.book[rid]=dict(held=bound,reserve=bound,model=turn.model,bucket=bucket)
                records.write(self.ledger,self.book)
        answer,receipt=original._one(ROOT,cid,turn,self.dispatch,self.stop)
        charged=round(receipt['estimated_cost_usd']*1e9)
        with self.lock:
            if charged>bound or self.book[rid]['reserve']!=bound:
                self.stop.set()
                raise ValueError('Usage outside registered bounds')
            if self.dispatch:
                self.book[rid]['held']=charged
                records.write(self.ledger,self.book)
            elif self.book[rid]['held']!=charged:
                raise ValueError('Receipt does not match spending ledger')
            self.calls[rid]=receipt
        return answer,rid

    def view(self,cid,manifest):
        folder=ROOT/'inputs'/cid
        meta=manifest['profiles'][cid]
        for name,expected in meta['hashes'].items():
            if records.digest(ROOT/name)!=expected:
                raise ValueError('Issue evidence changed')
        menu=records.read(folder/'menu.json')
        images=tuple(ROOT/path for path in meta['image_files'])
        exact=records.read(folder/'clearance.json')
        names=[row['candidate_id'] for row in menu['candidates']]
        assert len(images)==6 and len(set(names))==8 and set(names)=={r['candidate_id'] for r in exact}
        prompt=compact(menu)+'\nOrdered frames: '+compact([p.stem for p in images])
        def read_map(which,model):
            return self.call(cid,sdk.VisualTurn(f'weight-v1:{cid}:{which}',which,READER,prompt,reader_schema(menu),
                            *model,MAX_TOKENS,images))
        reading,first=read_map('first',MODEL)
        routes=[router.route_decision(signed_clearance_km=v['signed_clearance_km'],
                      pixels_per_km=v['pixels_per_km'],luna_intersects=reading[v['candidate_id']]) for v in exact]
        routed=any(v['escalate'] for v in routes)
        review,second=read_map('second',REVIEWER) if routed else (None,None)
        clearance={r['candidate_id']:r['signed_clearance_km'] for r in exact}
        return dict(names=names,images=images,reading=reading,review=review,routed=routed,
                    reader_ids=[first,second] if routed else [first],
                    prompt=prompt+'\nAuthoritative signed clearance (km, nonpositive intersects): '+compact(clearance))

    def choose(self,task):
        cid,k,round_id,view=task
        instructions=(QUESTION+f' Select exactly {k} scenarios. Use the 1-based indices in candidates array order, '
                      'concatenated in ascending order. Give one concise sentence explaining the tradeoff.')
        common=view['prompt']+'\nIndex key: '+compact(dict(enumerate(view['names'],1)))
        def ask(role,arm,prompt,images=()):
            turn=sdk.VisualTurn(f'weight-v1:{cid}:{k}:{round_id}:{arm}',arm,ROLES[role]+' '+instructions,
                                prompt,selection_schema(k),*MODEL,MAX_TOKENS,images)
            return self.call(cid,turn)
        proposals={}
        ids=[]
        for role in ('airspace','surveillance'):
            proposals[role],rid=ask(role,role,common)
            ids.append(rid)
        advice='\nIndependent recommendations: '+compact(proposals)+'\nMap reading: '+compact(view['reading'])
        responses={}
        order=['single','team']+(['selective'] if view['routed'] else [])
        if (round_id+k+int(cid[-2:]))%2:
            order.reverse()
        for arm in order:
            prompt=common if arm=='single' else common+advice
            if arm=='selective':
                prompt+='\nAdditional independent map reading: '+compact(view['review'])
            responses[arm]=ask('analyst',arm,prompt,view['images'])
        if not view['routed']:
            responses['selective']=responses['team']
        choices=[]
        for arm in ARMS:
            result,rid=responses[arm]
            selection=[view['names'][int(i)-1] for i in result['indices']]
            choices.append(dict(case_id=cid,budget=k,round=round_id,arm=arm,selection=selection,
                                rationale=result['rationale'],routed=view['routed'],request_id=rid,
                                proposals=ids if arm!='single' else [],
                                readers=view['reader_ids'][:{'single':0,'team':1,'selective':2}[arm]]))
        print(cid,k,round_id,len(self.calls),flush=True)
        return choices


def run(action):
    manifest=records.read(ROOT/'input_manifest.json')
    ids=manifest['profile_order']
    assert len(ids)==len(set(ids))==24
    protocol=configuration(manifest)
    dispatch=action=='dispatch'
    if dispatch and (ROOT/'unblinded_panels').exists():
        raise ValueError('No new decisions after outcome release')
    if dispatch:
        records.commit(ROOT/'protocol.json',protocol)
    elif records.read(ROOT/'protocol.json')!=protocol:
        raise ValueError('Frozen procedure changed')
    runner=Study(dispatch)
    decisions=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        views=dict(zip(ids,pool.map(lambda cid:runner.view(cid,manifest),ids),strict=True))
        print('Readings complete. Routed profiles:',sum(v['routed'] for v in views.values()),flush=True)
        for rnd in (1,2):
            # Charge the same complete factorial block to each round or stop before it.
            tasks=[(cid,k,rnd,views[cid]) for cid in ids for k in BUDGETS]
            if rnd==2:
                held=sum(row['held'] for row in runner.book.values())
                round_cap=sum(row['reserve'] for rid,row in runner.book.items() if rid.endswith((':airspace',':surveillance',':single',':team',':selective')) and rid.split(':')[-2]=='1')
                if dispatch and not any(rid.split(':')[-2]=='2' for rid in runner.book) and (held+round_cap>CAP or round_cap>2_000_000_000):
                    break
                if not dispatch and records.read(ROOT/'frozen_choices.json')['rounds']==1:
                    break
            for block in pool.map(runner.choose,tasks):
                decisions.extend(block)
    rounds=len(decisions)//216
    assert len(decisions)==rounds*216 and rounds in (1,2)
    assert len(runner.calls)==len(runner.book)==len({r['provider_response_id'] for r in runner.calls.values()})
    sealed=dict(profile_order=ids,rounds=rounds,decisions=decisions,calls=len(runner.calls),
                total_cost_usd=sum(r['held'] for r in runner.book.values())/1e9,
                protocol_sha256=records.digest(ROOT/'protocol.json'),receipts=dict(sorted(runner.calls.items())))
    records.commit(ROOT/'frozen_choices.json',sealed)
    print('Seal:',records.digest(ROOT/'frozen_choices.json'),sealed['calls'],sealed['total_cost_usd'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['dispatch','replay'])
    with (ROOT/'decision.lock').open('a') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(parser.parse_args().action)
