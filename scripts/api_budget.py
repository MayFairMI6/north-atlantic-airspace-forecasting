"""Durable, process-locked cumulative API allowance. No network or credentials.

Amounts are integer nanodollars (USD * 1e9); credits never reduce gross cost.
A reservation is chargeable until a validated successful usage record replaces it.
"""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile

CAP_NANOUSD = 5_000_000_000
MAX_GENERATIONS = 60
ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / 'data/private/gemini_budget/ledger.json'


class BudgetError(RuntimeError):
    pass


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(prefix='.'+path.name, dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, sort_keys=True, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@contextlib.contextmanager
def exclusive_lock(path, nonblocking=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise BudgetError('Lock must be owner-only and owned by this user')
        fcntl.flock(fd, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0))
        yield
    finally:
        os.close(fd)


class Budget:
    def __init__(self, path=LEDGER):
        # CLI always uses LEDGER; injection of a temporary path is for unit tests.
        self.path = Path(path)

    @contextlib.contextmanager
    def transaction(self):
        with exclusive_lock(str(self.path)+'.lock'):
            if self.path.is_symlink():
                raise BudgetError('Ledger symlink is forbidden')
            state = (json.loads(self.path.read_text()) if self.path.exists() else
                     dict(version=1, cap_nanousd=CAP_NANOUSD,
                          max_generations=MAX_GENERATIONS, halted=None, entries={}))
            if (state.get('version') != 1 or state.get('cap_nanousd') != CAP_NANOUSD or
                    state.get('max_generations') != MAX_GENERATIONS):
                raise BudgetError('Unknown or altered ledger allowance')
            for entry in state['entries'].values():
                if type(entry.get('charged_nanousd')) is not int or entry['charged_nanousd'] < 0:
                    raise BudgetError('Invalid ledger charge')
            yield state
            atomic_json(self.path, state)

    def authorize_campaign(self, name, requests, ceiling):
        """Add a frozen set of request identities without changing the legacy limit."""
        if not requests or type(ceiling) is not int or ceiling <= 0:
            raise BudgetError('Invalid campaign allowance')
        plan = dict(requests=requests, per_request_nanousd=ceiling)
        with self.transaction() as state:
            if state['halted']:
                raise BudgetError('Ledger halted: '+state['halted'])
            campaigns = state.setdefault('campaigns', {})
            if name in campaigns and campaigns[name] != plan:
                raise BudgetError('Campaign already frozen with different requests')
            spent = sum(e['charged_nanousd'] for e in state['entries'].values())
            outstanding = sum(rid not in state['entries'] for rid in requests)
            if spent + ceiling * outstanding > CAP_NANOUSD:
                raise BudgetError('Full campaign exceeds the cumulative $5 allowance')
            campaigns[name] = plan

    def reserve(self, request_id, request_hash, amount, kind, metadata, campaign=None):
        if type(amount) is not int or amount < 0 or kind not in {'count', 'generate'}:
            raise BudgetError('Invalid reservation')
        with self.transaction() as state:
            if state['halted']:
                raise BudgetError('Ledger halted: '+state['halted'])
            if campaign is not None:
                plan = state.get('campaigns', {}).get(campaign, {})
                if (kind != 'generate' or plan.get('requests', {}).get(request_id) != request_hash or
                        amount > plan.get('per_request_nanousd', 0)):
                    raise BudgetError('Request is outside the frozen campaign allowance')
            old = state['entries'].get(request_id)
            if old:
                if old['request_hash'] != request_hash:
                    raise BudgetError('Request ID reused for different content')
                if old['status'] == 'settled':
                    if digest(old['response']) != old['response_hash']:
                        raise BudgetError('Cached response hash mismatch')
                    return old['response']
                raise BudgetError('Prior dispatch ambiguous or unfinished; never automatically repeated')
            spent = sum(e['charged_nanousd'] for e in state['entries'].values())
            attempts = sum(e['kind'] == 'generate' for e in state['entries'].values())
            if spent+amount > CAP_NANOUSD:
                raise BudgetError('Cumulative $5 gross allowance would be exceeded')
            if kind == 'generate' and campaign is None and attempts >= MAX_GENERATIONS:
                raise BudgetError('Cumulative generation attempt limit reached')
            state['entries'][request_id] = dict(request_hash=request_hash, kind=kind,
                status='reserved', reserved_nanousd=amount, charged_nanousd=amount,
                metadata=metadata)
            return None

    def record_response(self, request_id, response):
        """Preserve a received body privately before accounting validation."""
        with self.transaction() as state:
            entry = state['entries'][request_id]
            if entry['status'] != 'reserved':
                raise BudgetError('Response does not belong to an outstanding dispatch')
            entry.update(received_response=response, received_response_hash=digest(response))

    def settle(self, request_id, actual, response, reconcile_received=False):
        error = None
        with self.transaction() as state:
            entry = state['entries'][request_id]
            if entry['status'] != 'reserved':
                if not (reconcile_received and entry['status']=='ambiguous' and
                        entry.get('received_response_hash')==digest(response) and
                        digest(entry.get('received_response'))==digest(response)):
                    raise BudgetError('Only an outstanding or verified received reservation can be settled')
            if type(actual) is not int or actual < 0 or actual > entry['reserved_nanousd']:
                state['halted'] = 'Validated usage exceeded reservation; investigate provider billing'
                entry['status'] = 'exceeded'
                if type(actual) is int and actual > 0:
                    entry['charged_nanousd'] = max(actual, entry['reserved_nanousd'])
                error = state['halted']
            else:
                entry.update(status='settled', charged_nanousd=actual, response=response,
                             response_hash=digest(response))
        if error:
            raise BudgetError(error)

    def ambiguous(self, request_id, reason):
        with self.transaction() as state:
            entry = state['entries'][request_id]
            if entry['status'] == 'reserved':
                entry.update(status='ambiguous', error_class=reason)
            # No refunds for transport errors, HTTP errors, malformed responses,
            # interrupted processes, or an unvalidated usage/modeI identity.

    def snapshot(self):
        with self.transaction() as state:
            return dict(gross_committed_nanousd=sum(e['charged_nanousd'] for e in state['entries'].values()),
                        generation_attempts=sum(e['kind'] == 'generate' for e in state['entries'].values()),
                        halted=state['halted'])
