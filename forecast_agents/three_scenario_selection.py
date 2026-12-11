"""SUBSTANTIVE. Compare three scenario choices on the eight archived mixed Bluebird profiles."""
import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from statistics import fmean
from threading import Event

from pydantic import create_model

from . import mixed_panel_routing as paired
from . import mixed_panel_score as scoring

records = paired.records
SOURCE = paired.OUT
OUT = SOURCE.parent / 'atlantic_three_scenario_v1'
ARMS = paired.ARMS
GOAL = ('Choose exactly three distinct candidates to represent the equally weighted mean signed '
        'report-gap by turn interaction across this eight-candidate menu. The interaction equals the '
        'long-minus-short gap horizontal error penalty for a planned turn minus the same penalty '
        'when flying straight. The score is the absolute difference between the selected and full '
        'means in kilometres. Choose any three. Future positions and errors are hidden.')
Triple = create_model('ThreeScenarioAdvice', __base__=paired.clearance.advice_schema(), third=(str, ...))


def load():
    manifest = records.read(SOURCE/'input_manifest.json')
    archive = records.read(SOURCE/'frozen_choices.json')
    assert archive['profile_order'] == manifest['profile_order'] and len(archive['profiles']) == 8
    return manifest, archive


def choose_offline(case, menu):
    # Rank candidates by the number of independent archived specialist endorsements.
    # Ties use only case and candidate IDs, never held-out outcomes.
    result = {}
    for arm in ARMS:
        advice = [*case['proposals'].values(), case['luna']]
        if arm == ARMS[1] and case['routed']:
            advice.append(case['astra'])
        votes = Counter(cid for item in advice for cid in item['pair'])
        ids = [x['candidate_id'] for x in menu['candidates']]
        order = sorted(ids, key=lambda cid: (-votes[cid],sha256((menu['case_id']+'/'+cid).encode()).digest()))
        result[arm] = {'selection':order[:3],'ranked':order,'votes':dict(votes)}
    return result


def choose_live(case, menu, manifest, index, dispatch):
    cid = menu['case_id']
    shared = {k:v['answer'] for k,v in case['proposals'].items()}
    exact = records.read(SOURCE/'inputs'/cid/'clearance.json')
    frames = tuple(SOURCE / f for f in manifest['profiles'][cid]['image_files'])
    prompt = (GOAL + '\nThe existing specialists were asked to suggest two. Their advice is evidence only. '
              'Choose all three jointly; you may replace any suggestion.\nMenu: '+paired.stage_two._json(menu)
              +'\nIndependent proposals: '+paired.stage_two._json(shared)
              +'\nFirst map reader: '+paired.stage_two._json(case['luna']['answer'])
              +'\nIssue-time clearances: '+paired.stage_two._json(exact))
    result = {}
    for arm in paired.arm_order(index) if case['routed'] else ARMS[:1]:
        text = prompt
        if arm == ARMS[1]:
            text += '\nSecond independent reader: '+paired.stage_two._json(case['astra']['answer'])
        instructions = ('Select three distinct exact IDs. Use the signed clearances for classifications: '
                        'nonpositive means intersects. Cite the correct issue frames. Explain the selection.')
        turn = replace(paired._turn(cid,arm,text,instructions,paired.LUNA,frames),
                       request_id=f'three-scenario-v1:{cid}:{arm}',output_type=Triple)
        answer,receipt = paired._one(OUT,cid,turn,dispatch,Event())
        selected = [answer[k] for k in ('first','second','third')]
        if len(set(selected))!=3 or not set(selected)<=set(x['candidate_id'] for x in menu['candidates']):
            raise ValueError('Invalid triplet')
        result[arm] = dict(selection=selected,answer=answer,receipt=receipt)
    if not case['routed']:
        result[ARMS[1]]=result[ARMS[0]]
    return result


def run(mode):
    OUT.mkdir(exist_ok=True)
    manifest, archive = load()
    live = mode in ('dispatch','replay')
    kind = 'live_analyst' if live else 'archived_votes'
    design = dict(source_choices_sha256=records.digest(SOURCE/'frozen_choices.json'),
                  menu_manifest_sha256=records.digest(SOURCE/'input_manifest.json'),
                  code_sha256=records.digest(Path(__file__)), scope='retrospective same eight profiles',
                  arms=list(ARMS),size=3,goal=GOAL,
                  controls='uniform over all triplets, uniform mixed-wind triplet, uniform third given original analyst pair',
                  archive_rule='rank by unweighted archived specialist endorsements; tie by SHA256(case/id)',
                  live_rule='new joint three-choice final analyst; reuse original proposals, maps and registered routing decisions')
    records.commit(OUT/'protocol.json',design)
    picks = {}
    for i,cid in enumerate(archive['profile_order']):
        case=archive['profiles'][cid]
        menu=records.read(SOURCE/'inputs'/cid/'menu.json')
        picks[cid]=choose_live(case,menu,manifest,i,mode=='dispatch') if live else choose_offline(case,menu)
    freeze=OUT/(kind+'_choices.json')
    records.commit(freeze,picks)
    rows=[]
    for cid, choice in picks.items():
        case=archive['profiles'][cid]
        panel=records.read(SOURCE/'unblinded_panels'/f'{cid}.json')
        vals={v['candidate_id']:v[scoring.INTERACTION] for v in panel['candidates']}
        mean=fmean(vals.values())
        def loss(group):
            return abs(fmean(vals[k] for k in group)-mean)
        triples=list(combinations(vals,3))
        mixed=[g for g in triples if len({k.rsplit('_',1)[1] for k in g})>1]
        assert len(triples)==56 and len(mixed)==48
        row=dict(case_id=cid,boundary_id=case['boundary_id'],routed=case['routed'],
                 uniform=fmean(map(loss,triples)),mixed_wind=fmean(map(loss,mixed)),arms={})
        for arm in ARMS:
            selected=choice[arm]['selection']
            pair=case['final'][arm]['pair']
            row['arms'][arm]=dict(selection=selected,loss=loss(selected),original_pair_loss=loss(pair),
                                  random_third_given_pair=fmean(loss([*pair,k]) for k in vals if k not in pair))
        row['paired_loss_difference_km']=row['arms'][ARMS[1]]['loss']-row['arms'][ARMS[0]]['loss']
        rows.append(row)
    result=dict(choice_sha256=records.digest(freeze),profiles=rows,paired=scoring.paired_summary(rows),
                mean_loss={a:fmean(r['arms'][a]['loss'] for r in rows) for a in ARMS},
                uniform=fmean(r['uniform'] for r in rows),mixed_wind=fmean(r['mixed_wind'] for r in rows),
                random_third_given_pair={a:fmean(r['arms'][a]['random_third_given_pair'] for r in rows) for a in ARMS})
    receipts={v['receipt']['request_id']:v['receipt'] for arms in picks.values() for v in arms.values() if 'receipt' in v}
    result.update(provider_calls=len(receipts),new_estimated_cost_usd=sum(r['estimated_cost_usd'] for r in receipts.values()))
    records.commit(OUT/(kind+'_results.json'),result)
    print({k:v for k,v in result.items() if k not in ('profiles','paired')})

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['offline','dispatch','replay'])
    run(parser.parse_args().mode)
