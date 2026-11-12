"""Free text token counts + documented fixed image-token estimate. No generation.

This is a planning estimate, not a Google Cloud tuning invoice or submission.
The draft specifies MEDIUM image resolution (256 training tokens/image).
"""
import argparse
import json
import urllib.request
import urllib.error
from decimal import Decimal
from pathlib import Path
from api_budget import Budget, digest, CAP_NANOUSD
from prepare_gemini_tuning import ROOT, OUT

def text_request(example):
    contents = [{'role':c['role'],'parts':[p for p in c['parts'] if 'text' in p]}
                for c in example['contents']]
    # Direct contents form after the full generateContentRequest form returned
    # 404. Include system text in a separate user turn for count-only estimation.
    # This changes role-wrapper overhead: retain a planning margin, not exact billing.
    return {'contents':[{'role':'user','parts':example['systemInstruction']['parts']}]+contents}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count-tokens',action='store_true',help='Call only the free countTokens endpoint')
    p.add_argument('--local-estimate',action='store_true',help='Use conservative UTF-8 byte proxy; never call an API')
    args=p.parse_args()
    rows=[json.loads(x) for x in (OUT/'candidate_examples.local.jsonl').read_text().splitlines()]
    cache=OUT/'token_counts.json'
    counts=json.loads(cache.read_text()) if cache.exists() else {}
    budget=Budget()
    key=None
    for i,row in enumerate(rows,1):
        if args.local_estimate:break
        req=text_request(row); h=digest(req)
        if h not in counts:
            if not args.count_tokens:raise SystemExit('Token counts missing; use --count-tokens for free count-only requests')
            if key is None:
                keypath=ROOT/'data/private/gemini_budget/api_key'
                if keypath.stat().st_mode & 0o077:raise SystemExit('API key file is not owner-only')
                key=keypath.read_text().strip()
            rid='tuning-prep-count-'+h
            response=budget.reserve(rid,h,0,'count',{'model':'gemini-2.5-pro','operation':'tuning_draft_text_count'})
            if response is None:
                request=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:countTokens',
                    data=json.dumps(req).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key},method='POST')
                try:
                    with urllib.request.urlopen(request,timeout=45) as r:response=json.load(r)
                    if type(response.get('totalTokens')) is not int:raise ValueError('Invalid token response')
                    budget.settle(rid,0,response)
                except Exception as error:
                    budget.ambiguous(rid,type(error).__name__)
                    failure={'status':'count_failed','error_type':type(error).__name__,'http_status':getattr(error,'code',None),'request_hash':h,'paid_calls':0}
                    (OUT/'count_failure.json').write_text(json.dumps(failure,indent=2)+'\n')
                    print(json.dumps(failure))
                    return
            counts[h]=response
            cache.write_text(json.dumps(counts,indent=2)+'\n')
    line_counts=[]
    for i,row in enumerate(rows,1):
        text_tokens=(sum(len(p['text'].encode('utf-8')) for c in text_request(row)['contents'] for p in c['parts'])+64
                     if args.local_estimate else counts[digest(text_request(row))]['totalTokens'])
        nimages=sum('fileData' in part for c in row['contents'] for part in c['parts'])
        line_counts.append(dict(line=i,text_tokens=text_tokens,image_occurrences=nimages,
            medium_image_tokens=256*nimages,estimated_training_tokens=text_tokens+256*nimages))
    total=sum(r['estimated_training_tokens'] for r in line_counts)
    with budget.transaction() as ledger:spent=sum(e['charged_nanousd'] for e in ledger['entries'].values())
    remaining=Decimal(CAP_NANOUSD-spent)/Decimal(10**9)
    rate=Decimal('25')/Decimal(10**6)
    estimates=[]
    for epochs in [1,3,5,10]:
        cost=Decimal(total)*epochs*rate
        reserve=cost*Decimal('1.2')+Decimal('0.5')
        estimates.append(dict(epochs=epochs,training_usd=str(cost),
            planning_reserve_usd=str(reserve),fits_remaining_with_planning_reserve=reserve<=remaining))
    report=dict(model='gemini-2.5-pro',candidate_rows=len(rows),
        text_count_method=('UTF-8 bytes plus 64 wrapper units/example: conservative planning proxy, NOT measured Gemini tokens or a certified upper bound'
                          if args.local_estimate else 'Gemini Developer API countTokens for system/user/target text; system text counted as a user turn (wrapper-overhead approximation)'),
        text_tokens=sum(r['text_tokens'] for r in line_counts),
        image_occurrences=sum(r['image_occurrences'] for r in line_counts),
        image_token_method='Documented tuning MEDIUM resolution: 256 tokens per image occurrence',
        estimated_training_tokens_per_epoch=total,training_usd_per_million_tokens='25',
        gross_cap_usd='5',previous_conservative_commitment_usd=str(Decimal(spent)/Decimal(10**9)),
        remaining_usd=str(remaining),credit_discount_applied=False,estimates=estimates,
        planning_margin='20% training uncertainty plus $0.50 allowance for storage/evaluation; not a provider hard cap',
        exact_cloud_training_token_count_verified=False,training_authorized=False,
        new_paid_calls=0,line_counts=line_counts,
        sources=['https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/tuning/image',
                 'https://cloud.google.com/model-garden/pricing',
                 'https://discuss.ai.google.dev/t/gemini-api-counttokens/188451'])
    (OUT/'cost_estimate.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in {'line_counts','sources'}}))

if __name__=='__main__':main()
