"""PROCEDURAL. Resume a blocked study after an explicit provider rejection without reissuing completed calls."""
import fcntl
from . import budget_decisions as study

def recover():
    root = study.ROOT
    if (root/'frozen_choices.json').exists() or (root/'unblinded_panels').exists():
        raise ValueError('Study already sealed')
    ledger = study.records.read(root/'billing.json')
    prior = root/'rejected'
    for path in (root/'runs').glob('*/api/*.json'):
        receipt = study.records.read(path)
        if receipt['status']=='completed':
            continue
        call, = receipt['provider_calls']
        if (call['http_status'],call['error_code'],call['response_id'])!=(400,'invalid_response',None):
            raise ValueError('Only explicit invalid_response rejections can be retried here')
        rid=receipt['request_id']
        entry=ledger[rid]
        destination=prior/call['client_request_id']
        destination.mkdir(parents=True,exist_ok=False)
        study.records.commit(destination/'reserve.json',dict(request=rid,**entry))
        path.rename(destination/'receipt.json')
        del ledger[rid]
        study.records.write(root/'billing.json',ledger)
    # Unresolved charges are reserved in full on top of every subsequent batch.
    reserved=sum(study.records.read(p)['held'] for p in prior.glob('*/reserve.json'))
    if reserved>100_000_000:
        raise ValueError('Recovery allowance exceeded')
    study.CAP -= reserved
    print('Rejected-attempt reserve USD',reserved/1e9,flush=True)

if __name__=='__main__':
    with (study.ROOT/'decision.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        recover()
        study.run('dispatch')
