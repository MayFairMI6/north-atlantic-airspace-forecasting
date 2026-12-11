"""SUBSTANTIVE. Verify issue-only map geometry, agent selections, timing and spend offline."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'outputs/forecast_pilot/atlantic_weighting_v1'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(out=OUT):
    choices = read(out/'frozen_choices.json')
    manifest = read(out/'input_manifest.json')
    protocol = read(out/'protocol.json')
    require(digest(out/'protocol.json') == choices['protocol_sha256'], 'Protocol modified')
    for name, checksum in protocol['inputs'].items():
        require(digest(out/name) == checksum, name)
    for name, checksum in protocol['code'].items():
        require(digest(Path(__file__).with_name(name)) == checksum, name)
    charged = read(out/'billing.json')
    receipts = choices['receipts']
    require(set(receipts) == set(charged), 'Incomplete request ledger')
    require(len(receipts)==choices['calls']==len({r['provider_response_id'] for r in receipts.values()}),
            'Repeated or missing responses')
    rejected = list((out/'rejected').glob('*/reserve.json'))
    margin = 0
    for record_path in rejected:
        rejected_request = read(record_path)
        attempt, = read(record_path.with_name('receipt.json'))['provider_calls']
        require(attempt['http_status']==400 and attempt['error_code']=='invalid_response'
                and attempt['response_id'] is None, 'Check unresolved attempt')
        margin += rejected_request['reserve']
    total, elapsed = defaultdict(int), defaultdict(float)
    responses = {}
    events = []
    for rid, meta in receipts.items():
        path = out/meta['receipt_path']
        require(digest(path) == meta['receipt_sha256'], rid)
        record = read(path)
        call, = record['provider_calls']
        require(record['request_id']==rid and record['status']=='completed' and call['http_status']==200, rid)
        require(call['response_id']==meta['provider_response_id'], rid)
        bill = charged[rid]
        require(call['cost_nanodollars']==bill['held']<=bill['reserve'], 'Cost reservation exceeded')
        total[bill['bucket']] += bill['held']
        elapsed[bill['bucket']] += record['elapsed_s']
        events.extend([(call['started_at'],1),(record['finished_at'],-1)])
        responses[rid] = record['output']
    count = peak = 0
    for stamp, delta in sorted(events):
        count += delta
        peak = max(peak,count)
    require(count==0 and peak<=3, 'Concurrency exceeded')
    require(sum(total.values())/1e9==choices['total_cost_usd']<=10, 'Unexpected spend')
    require(sum(total.values())+margin<=10_000_000_000,'Total spend and unpriced reserves exceed cap')
    for key, amount in {'base':3,'review':5,'repeat':2}.items():
        require(total[key] <= amount*1e9, 'Allocation exceeded')
    # Charge each actual receipt once. Shared readings are amortized equally
    # across all budget/round decisions using that reading in this policy.
    usage_by_role = defaultdict(list)
    for rid, meta in receipts.items():
        usage_by_role[rid.split(':')[-1]].append(meta)
    by_role = {role: dict(calls=len(items), elapsed_s=sum(x['elapsed_s'] for x in items),
                          cost_usd=sum(x['estimated_cost_usd'] for x in items))
               for role, items in usage_by_role.items()}
    names = {}
    routes = {}
    disagreements = defaultdict(int)
    ambiguous_px = read(out/'grid_registration.json')['native_ambiguity_px']
    for cid in manifest['profile_order']:
        folder = out/'inputs'/cid
        names[cid] = [c['candidate_id'] for c in read(folder/'menu.json')['candidates']]
        views = read(folder/'geometry.json')
        rows = read(folder/'clearance.json')
        main = responses[f'weight-v1:{cid}:first']
        second = responses.get(f'weight-v1:{cid}:second')
        trigger = False
        # Compute closed ellipse membership on x=b with exact decimal map coordinates.
        for row in rows:
            key = row['candidate_id']
            view = views[row['frame_id'].split('_')[0]]
            region, = [r for r in view['regions'] if r['region_id']==key]
            distance = Decimal(str(region['center_east_km']))-Decimal(str(view['boundary_east_km']))
            a = Decimal(str(region['east_radius_km']))
            hit = distance**2 <= a**2
            require(hit == row['geometry_intersects'] and abs(distance)-a==Decimal(str(row['signed_clearance_km'])), key)
            trigger |= main[key]!=hit or abs(row['signed_clearance_km']*row['pixels_per_km'])<=ambiguous_px
            disagreements['first'] += int(main[key]!=hit)
            if second:
                disagreements['second'] += int(second[key]!=hit)
                disagreements['first_on_routed'] += int(main[key]!=hit)
        require(trigger==(second is not None), 'Unmatched routing decision')
        routes[cid]=trigger
    expected = set(product(names, (2,3,4), range(1,choices['rounds']+1), ('single','team','selective')))
    used = defaultdict(set)
    for choice in choices['decisions']:
        cid,k,rnd,arm = (choice[field] for field in ('case_id','budget','round','arm'))
        expected.remove((cid,k,rnd,arm))
        effective = 'team' if arm=='selective' and not routes[cid] else arm
        rid = f'weight-v1:{cid}:{k}:{rnd}:{effective}'
        proposals = [] if arm=='single' else [f'weight-v1:{cid}:{k}:{rnd}:{r}' for r in ('airspace','surveillance')]
        readers = [] if arm=='single' else [f'weight-v1:{cid}:first']
        if effective=='selective':
            readers.append(f'weight-v1:{cid}:second')
        require(choice['proposals']==proposals and choice['readers']==readers, 'Evidence or advice mismatch')
        used[arm].update([rid,*proposals,*readers])
        answer = responses[rid]
        selected = [names[cid][int(i)-1] for i in answer['indices']]
        require(choice['request_id']==rid and selected==choice['selection'] and len(set(selected))==k, rid)
        require(choice['routed']==routes[cid] and choice['rationale']==answer['rationale'], rid)
    require(not expected,'Missing study cells')
    require(set.union(*used.values()) == set(receipts), 'Unaccounted request')
    per_decision = {}
    for arm, ids in used.items():
        n = len(choices['decisions'])//3
        per_decision[arm] = dict(standalone_calls=len(ids),
            amortized_usd=sum(charged[r]['held'] for r in sorted(ids))/1e9/n,
            summed_request_s_per_decision=sum(receipts[r]['elapsed_s'] for r in sorted(ids))/n)
    return dict(rejected_requests=len(rejected), rejected_reserve_usd=margin/1e9,
                maximum_accounted_usd=(sum(total.values())+margin)/1e9, by_role=by_role, standalone_policy=per_decision, seal_sha256=digest(out/'frozen_choices.json'), decision_count=len(choices['decisions']),
                api_calls=len(receipts), last_api_completion=max(events)[0], peak_concurrent=peak,
                total_usd=sum(total.values())/1e9, cost_usd={k:v/1e9 for k,v in total.items()},
                summed_request_seconds=dict(elapsed), routed_profiles=sum(routes.values()),
                map_disagreements=dict(disagreements))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seal',action='store_true')
    args=parser.parse_args()
    summary=audit()
    proof=OUT/'decision_audit.json'
    if args.seal:
        require(not (OUT/'unblinded_panels').exists(), 'Outcome folder already present')
        with proof.open('x') as handle:
            json.dump(dict(verified_utc=datetime.now(timezone.utc).isoformat(), audit=summary),handle,indent=2)
            handle.write('\n')
    else:
        require(read(proof)['audit']==summary, 'Receipt audit mismatch')
    print(json.dumps(summary,indent=2))
