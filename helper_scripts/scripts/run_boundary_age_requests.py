"""PROCEDURAL. Dispatch the 96 pinned requests once and account for their usage."""
import argparse
import concurrent.futures
import datetime as dt
import fcntl
import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path


# Prices and limits from the archived boundary-age protocol, in US dollars per million tokens.
INPUT_RATE = .10
CACHED_INPUT_RATE = .01
CACHE_WRITE_RATE = .125
OUTPUT_RATE = .50
TOKENS_PER_MILLION = 1e6
REGISTERED_REQUESTS = 96
PRIOR_REQUESTS = 12
MAX_OUTPUT_TOKENS = 2048
PROTOCOL_ALLOWANCE_BYTES = 1000
INPUT_BUDGET_BOUND = 4000
HTTP_TIMEOUT_SECONDS = 150
DISPATCH_BATCH_SIZE = 4

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/forecast_pilot/boundary_age_v1'
PRIOR = ['openai_report_age_pilot_v1', 'openai_report_age_2048_v1']
CAP = 1.0


def dump(path, data):
    stage = path.with_suffix('.writing')
    stage.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')
    stage.replace(path)


def costs(usage):
    detail = usage.get('input_tokens_details') or {}
    reads = detail.get('cached_tokens', 0)
    writes = detail.get('cache_write_tokens', 0)
    standard = usage['input_tokens'] - reads - writes
    if standard < 0:
        raise ValueError('Conflicting cache usage totals')
    return (standard * INPUT_RATE + reads * CACHED_INPUT_RATE + writes * CACHE_WRITE_RATE + usage['output_tokens'] * OUTPUT_RATE) / TOKENS_PER_MILLION


def preflight():
    manifest = json.loads((OUT / 'cases.json').read_text())
    pinned = manifest['request_sha256']
    ids = [i for case in manifest['cases'] for i in case['request_ids'].values()]
    if len(set(ids)) != REGISTERED_REQUESTS or sorted(ids) != sorted(pinned):
        raise ValueError('Case membership or request count changed')
    paths = sorted((OUT / 'requests').glob('*.json'))
    if {p.stem for p in paths} != set(ids):
        raise ValueError('Missing or additional request')
    prior = [p for name in PRIOR for p in (OUT.parent / name).glob('*.response.json')]
    if len(prior) != PRIOR_REQUESTS:
        raise ValueError('Prior cost records incomplete')
    prior_usd = sum(costs(json.loads(p.read_text())['usage']) for p in prior)
    for p in paths:
        body = json.loads(p.read_bytes())
        if hashlib.sha256(p.read_bytes()).hexdigest() != pinned[p.stem]:
            raise ValueError(f'Request digest differs: {p.name}')
        if (body['model'], body['reasoning'], body['max_output_tokens'], body['store']) != (
            'gpt-6-luna', {'effort':'low'}, MAX_OUTPUT_TOKENS, False
        ) or set(body) != {'model','instructions','input','store','reasoning','max_output_tokens','text'}:
            raise ValueError('Request settings differ')
        if len(p.read_bytes()) + PROTOCOL_ALLOWANCE_BYTES > INPUT_BUDGET_BOUND:
            raise ValueError('Request too large for the reserved budget')
    reserved = len(paths) * (INPUT_BUDGET_BOUND * CACHE_WRITE_RATE + MAX_OUTPUT_TOKENS * OUTPUT_RATE) / TOKENS_PER_MILLION
    if reserved + prior_usd > CAP:
        raise ValueError('Study budget exceeded')
    return paths, dict(attempt_limit=REGISTERED_REQUESTS, prior_estimated_usd=round(prior_usd,8),
                       batch_max_usd=reserved, cumulative_cap_usd=CAP,
                       request_bytes_plus_protocol_allowance=INPUT_BUDGET_BOUND, max_output_tokens=MAX_OUTPUT_TOKENS,
                       prices_per_million_usd=dict(input=INPUT_RATE,cache_read=CACHED_INPUT_RATE,cache_write=CACHE_WRITE_RATE,output=OUTPUT_RATE),
                       price_source='https://developers.openai.com/api/docs/models/gpt-6-luna',
                       cases_sha256=hashlib.sha256((OUT/'cases.json').read_bytes()).hexdigest())


def send(path):
    raw = path.read_bytes()
    name = path.stem
    receipt = OUT / 'attempts' / path.name
    with receipt.open('x') as f:
        json.dump(dict(request_id=name, request_sha256=hashlib.sha256(raw).hexdigest(),
                       attempted_utc=dt.datetime.now(dt.timezone.utc).isoformat()), f)
    url = 'https://api.openai.com/v1/responses'
    req = urllib.request.Request(url, data=raw, headers={
        'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'],
        'OpenAI-Organization':os.environ['OPENAI_ORG_ID'],'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as reply:
            result=json.load(reply)
    except urllib.error.HTTPError as error:
        result={'status':'error','http_status':error.code}
    except (OSError,ValueError) as error:
        result={'status':'error','transport_error':type(error).__name__}
    dump(OUT/'responses'/path.name,result)
    return result.get('status')


def ledger(info):
    attempts=list((OUT/'attempts').glob('*.json'))
    cached=[json.loads(p.read_text()) for p in (OUT/'responses').glob('*.json')]
    known=[item['usage'] for item in cached if item.get('usage')]
    total=sum(costs(u) for u in known)
    unknown=len(attempts)-len(known)
    result=dict(**info,attempted=len(attempts),responses=len(cached),with_usage=len(known),
                completed=sum(item.get('status')=='completed' for item in cached),
                google_requests=0, retries=0, estimated_usage_usd=round(total,8),
                cumulative_estimated_known_usd=round(total+info['prior_estimated_usd'],8),
                attempted_without_usage=unknown,
                unknown_cost_ceiling_usd=round(unknown*info['batch_max_usd']/REGISTERED_REQUESTS,8),
                input_tokens=sum(u['input_tokens'] for u in known),output_tokens=sum(u['output_tokens'] for u in known))
    dump(OUT/'dispatch_ledger.json', result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true')
    args=parser.parse_args()
    paths, info=preflight()
    for sub in ['attempts','responses']:
        (OUT/sub).mkdir(exist_ok=True)
    with (OUT/'dispatch.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.live:
            if not all(os.environ.get(k) for k in ['OPENAI_API_KEY','OPENAI_ORG_ID']):
                raise RuntimeError('Set the authorized API credential and billing organization')
            pending=[p for p in paths if not (OUT/'attempts'/p.name).exists() and not (OUT/'responses'/p.name).exists()]
            # Bound concurrent calls and stop on a service error. A reserved request is never retried.
            with concurrent.futures.ThreadPoolExecutor(max_workers=DISPATCH_BATCH_SIZE) as pool:
                for start in range(0,len(pending),DISPATCH_BATCH_SIZE):
                    status=list(pool.map(send,pending[start:start+DISPATCH_BATCH_SIZE]))
                    state=ledger(info)
                    print(f"{state['attempted']}/96 attempted, {state['completed']} completed",flush=True)
                    if 'error' in status:
                        raise RuntimeError('Transport or service error. Inspect the sanitized response before dispatching remaining cases.')
        print(json.dumps(ledger(info),indent=2))


if __name__=='__main__':
    main()
