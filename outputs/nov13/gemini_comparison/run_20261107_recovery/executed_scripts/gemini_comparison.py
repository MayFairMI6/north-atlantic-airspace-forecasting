"""Prepare/replay matched Gemini comparison. Default is strictly offline.

Execution is deliberately gated; preparation never reads API credentials or calls
countTokens. Fresh generateContent requests contain only explicit bounded inputs.
"""
import argparse
import base64
import datetime as dt
import json
import os
from pathlib import Path
import struct
import stat
import time
import urllib.request
from zoneinfo import ZoneInfo

from answer_contract import answer_question
from api_budget import Budget, BudgetError, LEDGER, ROOT, atomic_json, digest, exclusive_lock
from fair_memory import FairMemory
from fair_comparison import sha
from validate_cabin_probes import causal_turn

CONFIG = ROOT/'outputs/nov13/gemini_comparison/config.json'
VERIFICATION = ROOT/'data/private/gemini_budget/account_verification.json'
BASE = 'https://generativelanguage.googleapis.com/v1beta/models/'


def validate_config(cfg):
    pinned = dict(model='gemini-3.8-flash', api_version='v1beta',
                  input_nanousd_per_token=750, output_nanousd_per_token=3750,
                  max_input_tokens=12000, max_output_tokens=2048,
                  max_billed_output_tokens=2048, count_tokens_cost_nanousd=0,
                  thinking_level='LOW', gross_allowance_usd='5.00', max_generation_attempts=60)
    if any(cfg.get(k) != v for k, v in pinned.items()):
        raise BudgetError('Configuration differs from reviewed model, rates or bounds')
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    if not '2026-11-07' <= today <= cfg['pricing_valid_through'] <= '2026-12-31':
        raise BudgetError('Pinned pricing expired or not yet valid')
    if cfg['model_output_limit'] != 65536 or cfg['model_input_limit'] != 1048576:
        raise BudgetError('Unknown model limits')


def execution_gate(cfg, path=VERIFICATION):
    """Run before reading a key, constructing transport, or counting tokens."""
    validate_config(cfg)
    if cfg.get('rest_total_output_bound_verified') is not True:
        raise BudgetError('REST thinking/output billing bound is not verified; preparation only')
    if cfg.get('count_tokens_pricing_verified') is not True:
        raise BudgetError('CountTokens pricing/envelope is not verified; preparation only')
    path = Path(path)
    if not path.exists() or path.is_symlink():
        raise BudgetError('Private account/credits/project verification is missing')
    stat = path.stat()
    if stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        raise BudgetError('Private verification must be owned by this user and mode 600')
    value = json.loads(path.read_text())
    required = ('credits_checked', 'credit_eligibility_verified', 'credits_applied',
                'billing_available', 'api_billing_active', 'dedicated_project', 'monthly_provider_cap_enforced',
                'project_has_no_other_clients', 'paid_execution_authorized')
    if any(value.get(k) is not True for k in required):
        raise BudgetError('Account verification incomplete; credits/provider cap are not confirmed')
    today = dt.datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    if value.get('verified_date') != today:
        raise BudgetError('Account and pricing verification must be refreshed today')
    if (not isinstance(value.get('project_id'), str) or not value['project_id'] or
            value.get('model') != cfg['model'] or value.get('config_sha256') != digest(cfg) or
            type(value.get('monthly_provider_cap_nanousd')) is not int or
            not 0 < value['monthly_provider_cap_nanousd'] <= 5_000_000_000):
        raise BudgetError('Project/model/config/provider cap verification does not match')
    return value


def load_api_key(path=ROOT/'data/private/gemini_budget/api_key'):
    """Read only after execution approval; never print or serialize the secret."""
    key = os.environ.get('GEMINI_API_KEY')
    if key:
        return key
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        raise BudgetError('Private Gemini API key is not configured') from None
    with os.fdopen(fd) as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise BudgetError('API key file must be a regular owner-only file')
        key = stream.read(512).strip()
    if not key or len(key) >= 512 or any(ch.isspace() for ch in key):
        raise BudgetError('Private API key file is empty or malformed')
    return key


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise BudgetError('API redirect forbidden')


class Rest:
    """One HTTP attempt, no SDK retries, redirects, streaming or remote state."""
    def __init__(self, key, project):
        self.key, self.project = key, project
        self.opener = urllib.request.build_opener(NoRedirect)

    def post(self, model, method, payload):
        request = urllib.request.Request(BASE+model+':'+method,
            data=json.dumps(payload, separators=(',', ':')).encode(), method='POST',
            headers={'Content-Type':'application/json', 'x-goog-api-key':self.key,
                     'x-goog-user-project':self.project})
        with self.opener.open(request, timeout=120) as response:
            # No request headers, keys, URLs with credentials, or server error bodies logged.
            raw = response.read(16_000_001)
            if len(raw) > 16_000_000:
                raise BudgetError('Unexpectedly large API response')
            return json.loads(raw)


def usage(response, cfg, counted):
    if response.get('modelVersion') != cfg['model']:
        raise BudgetError('Unrecognized modelVersion; do not release reservation')
    u = response.get('usageMetadata')
    if not isinstance(u, dict):
        raise BudgetError('Missing usageMetadata')
    for field in ('promptTokenCount', 'candidatesTokenCount', 'totalTokenCount'):
        if type(u.get(field)) is not int or u[field] < 0:
            raise BudgetError('Missing or invalid usage counter: '+field)
    if u.get('toolUsePromptTokenCount', 0) != 0:
        raise BudgetError('Unexpected tool usage')
    # Implicit provider caching may occur. Charge every input token at the full
    # uncached rate; there is no application cache creation/storage API call.
    if not 0 <= u.get('cachedContentTokenCount', 0) <= u['promptTokenCount']:
        raise BudgetError('Invalid cached input count')
    inp = u['promptTokenCount']
    thoughts = u.get('thoughtsTokenCount', 0)
    if type(thoughts) is not int or thoughts < 0:
        raise BudgetError('Invalid thinking counter')
    out = u['candidatesTokenCount']+thoughts
    if u['totalTokenCount'] != inp+out or inp != counted:
        raise BudgetError('Token accounting inconsistent with exact countTokens input')
    if inp > cfg['max_input_tokens'] or out > cfg['max_billed_output_tokens']:
        raise BudgetError('Token usage exceeded reviewed input/output envelope')
    # A zero thought counter may be omitted in JSON. Even when the total
    # reconciles, retain the full output allowance rather than release an
    # uncertain charge. Nonzero unexplained residuals still fail above.
    billed_out = out if 'thoughtsTokenCount' in u else cfg['max_billed_output_tokens']
    return inp*cfg['input_nanousd_per_token']+billed_out*cfg['output_nanousd_per_token']


class Backend:
    def __init__(self, cfg, data, manifest, execute=False, transport=None, budget=None, project=None, attempt_id=0, max_new_generations=60):
        self.cfg, self.data, self.manifest = cfg, data, manifest
        self.execute, self.transport = execute, transport
        self.budget = budget
        self.project = project
        self.context = None
        self.attempt_id = attempt_id
        self.max_new_generations = max_new_generations
        self.new_generations = 0
        self.planned = []

    def generate(self, system, prompt, frames, limit):
        if self.execute and self.new_generations >= self.max_new_generations:
            raise BudgetError("Manual generation checkpoint reached; resume uses cached responses")
        parts, ids = [], []
        for frame in frames:
            path = self.data/frame['file']
            raw = path.read_bytes()
            fid = frame.get('frame_id', frame.get('id'))
            expected = self.manifest[fid]
            if (sha(path) != expected['sha256'] or raw[:8] != b'\x89PNG\r\n\x1a\n' or
                    max(struct.unpack('>II', raw[16:24])) > 448):
                raise BudgetError('Frozen model image mismatch')
            ids.append(fid)
            parts.extend([dict(text=f"Source {fid}; sampled {frame['seconds']:.3f}s."),
                          dict(inlineData=dict(mimeType='image/png', data=base64.b64encode(raw).decode()))])
        parts.append(dict(text=prompt))
        payload = dict(systemInstruction=dict(parts=[dict(text=system)]),
                       contents=[dict(role='user', parts=parts)],
                       generationConfig=dict(candidateCount=1,
                           maxOutputTokens=self.cfg['max_output_tokens'],
                           thinkingConfig=dict(thinkingLevel=self.cfg['thinking_level'])))
        # The Qwen field limit stays recorded. Gemini maxOutputTokens caps
        # thinking plus answer tokens, under the verified REST contract.
        request_hash = digest(dict(model=self.cfg['model'], payload=payload))
        identity = dict(context=self.context, request_hash=request_hash)
        if self.attempt_id:
            identity["manual_attempt"] = self.attempt_id
        rid = digest(identity)
        self.planned.append(dict(context=self.context, request_id=rid, request_sha256=request_hash,
                                 image_ids=ids, qwen_field_limit=limit,
                                 gemini_combined_output_parameter=self.cfg['max_output_tokens'],
                                 gemini_billed_output_reservation_tokens=self.cfg['max_billed_output_tokens']))
        if not self.execute:
            return dict(text='unknown', finish_reason='dry_run', output_tokens=0,
                        input_tokens=None, image_count=len(frames), elapsed_seconds=0,
                        request_sha256=request_hash, gemini_usage=None)
        count_payload = dict(generateContentRequest=dict(model='models/'+self.cfg['model'], **payload))
        count_id = 'count:'+rid
        # CountTokens is documented as unbilled, including generateContentRequest.
        # Keep a durable zero-cost entry for duplicate/crash protection.
        reserve_count = self.cfg['count_tokens_cost_nanousd']
        counted_response = self.budget.reserve(count_id, digest(count_payload), reserve_count,
                                             'count', dict(project=self.project))
        if counted_response is None:
            try:
                counted_response = self.transport.post(self.cfg['model'], 'countTokens', count_payload)
                counted = counted_response.get('totalTokens')
                if type(counted) is not int or not 0 < counted <= self.cfg['max_input_tokens']:
                    raise BudgetError('CountTokens exceeds envelope or schema unknown')
                self.budget.settle(count_id, reserve_count, counted_response)
            except Exception as error:
                self.budget.ambiguous(count_id, type(error).__name__)
                raise BudgetError('CountTokens dispatch failed; reservation retained') from None
        counted = counted_response['totalTokens']
        reserve = counted*self.cfg['input_nanousd_per_token']+self.cfg['max_billed_output_tokens']*self.cfg['output_nanousd_per_token']
        result = self.budget.reserve(rid, request_hash, reserve, 'generate',
                                     dict(context=self.context, project=self.project,
                                          config_sha256=digest(self.cfg)))
        start = time.perf_counter()
        if result is None:
            try:
                self.new_generations += 1
                result = self.transport.post(self.cfg['model'], 'generateContent', payload)
                self.budget.record_response(rid, result)
                raw_usage = result.get('usageMetadata', {})
                cost_fields = ('promptTokenCount', 'candidatesTokenCount', 'thoughtsTokenCount')
                if all(type(raw_usage.get(k)) is int and raw_usage[k] >= 0 for k in cost_fields):
                    observed_cost = (raw_usage['promptTokenCount']*self.cfg['input_nanousd_per_token']+
                        (raw_usage['candidatesTokenCount']+raw_usage['thoughtsTokenCount'])*self.cfg['output_nanousd_per_token'])
                    if observed_cost > reserve:
                        # Persist an account-wide halt even when other response
                        # fields fail validation. Never quietly retain an
                        # insufficient reservation and continue elsewhere.
                        self.budget.settle(rid, observed_cost, result)
                actual = usage(result, self.cfg, counted)
                candidates = result.get('candidates')
                if not isinstance(candidates, list) or len(candidates) != 1:
                    raise BudgetError('Unknown candidate schema')
                candidate = candidates[0]
                if candidate.get('finishReason') not in {'STOP', 'MAX_TOKENS', 'SAFETY', 'RECITATION', 'OTHER'}:
                    raise BudgetError('Unknown finishReason')
                for part in candidate.get('content', {}).get('parts', []):
                    if set(part)-{'text','thought','thoughtSignature'}:
                        raise BudgetError('Nontext/tool output is outside protocol')
                self.budget.settle(rid, actual, result)
            except Exception as error:
                self.budget.ambiguous(rid, type(error).__name__)
                reason = str(error) if isinstance(error, BudgetError) else type(error).__name__
                raise BudgetError('Generation stopped; reservation retained: '+reason) from None
        candidate = result['candidates'][0]
        text = ''.join(part.get('text', '') for part in candidate.get('content', {}).get('parts', [])
                       if part.get('thought') is not True)
        return dict(text=text, finish_reason='eos' if candidate['finishReason']=='STOP' else 'length',
                    output_tokens=result['usageMetadata']['candidatesTokenCount'],
                    input_tokens=result['usageMetadata']['promptTokenCount'], image_count=len(frames),
                    elapsed_seconds=time.perf_counter()-start, gemini_usage=result['usageMetadata'],
                    request_sha256=request_hash)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--attempt-id', type=int, choices=range(0,3), default=0, help='Explicit manual recovery identity; preserves all prior reservations')
    parser.add_argument('--max-new-generations', type=int, choices=range(1,61), default=60)
    parser.add_argument('--execute', action='store_true', help='Requires private verified account gate')
    parser.add_argument('--config', type=Path, default=CONFIG)
    parser.add_argument('--output', type=Path, default=CONFIG.parent/'dry_run')
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text())
    validate_config(cfg)
    verification = execution_gate(cfg) if args.execute else None
    lock = exclusive_lock(str(LEDGER)+'.run.lock', nonblocking=True) if args.execute else __import__('contextlib').nullcontext()
    with lock:
        run(cfg, args, verification)


def run(cfg, args, verification):
    frozen_path = ROOT/cfg['frozen_config']
    frozen = json.loads(frozen_path.read_text())
    if sha(frozen_path) != cfg['frozen_config_sha256']:
        raise BudgetError('Frozen settings changed')
    for name, expected in frozen['script_sha256'].items():
        if sha(ROOT/'scripts'/name) != expected:
            raise BudgetError('Shared frozen script changed: '+name)
    for name in ('input', 'frames', 'cache'):
        if sha(ROOT/cfg[name]) != frozen[name+'_sha256']:
            raise BudgetError('Frozen '+name+' changed')
    tok_path = ROOT/cfg['tokenizer']
    if sha(tok_path) != frozen['tokenizer_sha256']:
        raise BudgetError('Canonical Qwen tokenizer changed')
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(tok_path))
    count = lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)
    inputs = json.loads((ROOT/cfg['input']).read_text())
    cache = json.loads((ROOT/cfg['cache']).read_text())
    if cache.get('not_reference_labels') is not True:
        raise BudgetError('Observation cache must be unverified observations')
    manifest = {f['frame_id']: f for source in json.loads((ROOT/cfg['frames']).read_text()) for f in source['frames']}
    transport, budget = None, None
    if args.execute:
        # No key lookup occurs during preparation, testing or account gating.
        key = load_api_key()
        transport, budget = Rest(key, verification['project_id']), Budget()
    backend = Backend(cfg, ROOT/cfg['data'], manifest, args.execute, transport, budget,
                      verification['project_id'] if verification else None, args.attempt_id, args.max_new_generations)
    report = dict(completed=False, dry_run=not args.execute, config_sha256=digest(cfg),
                  canonical_memory_tokenizer='Qwen frozen tokenizer; cap 512 serialized and rendered',
                  gemini_tokens='Independent API counts; never used for canonical record selection',
                  perception_mode='cached_unverified_VLM_observations', episodes={})
    for episode in inputs['episodes']:
        eid = episode['episode_id']
        states = {name:FairMemory(name) for name in frozen['policies']}
        report['episodes'][eid] = {name:[] for name in frozen['policies']}
        for number in range(1, len(episode['turns'])+1):
            turn = causal_turn(inputs, eid, number)['turn']
            observations = cache['episodes'][eid][str(number)]
            matched = None
            for policy, memory in states.items():
                memory.bound(count, turn['question'])
                before = memory.state()
                ids = [f['id'] for f in before['images']]+[f['frame_id'] for f in turn['frames']]
                if matched is None:
                    matched = ids
                if matched != ids or len(ids)>8:
                    raise BudgetError('Image inputs differ between memory policies')
                backend.context = [eid, number, policy]
                answer = answer_question(memory, turn, observations, backend.generate)
                memory.ingest(turn, observations, count)
                if max(count(memory.wire()), count(memory.prompt()))>512:
                    raise BudgetError('Canonical memory exceeds 512 Qwen tokens')
                report['episodes'][eid][policy].append(dict(turn=number, question=turn['question'],
                    answer=answer, before=before, after=memory.state(), matched_image_ids=ids,
                    before_tokens=dict(serialized=count(json.dumps(before,separators=(',', ':'),ensure_ascii=False)),
                                       rendered=count(FairMemory(policy,before).prompt())),
                    after_tokens=dict(serialized=count(memory.wire()),rendered=count(memory.prompt()))))
                states[policy] = FairMemory(policy,json.loads(memory.wire()))
                atomic_json(args.output/'results.json',report)
    report.update(completed=True, planned_generation_calls=len(backend.planned),
                  api_calls_made=0 if not args.execute else 'see durable ledger',
                  preparation_uses_placeholder_answers=not args.execute,
                  execution_ready=(cfg['rest_total_output_bound_verified'] and
                                   cfg['count_tokens_pricing_verified'] and
                                   cfg['account_status']['provider_cap_verified'] and
                                   cfg['account_status'].get('api_billing_active', False) and
                                   cfg['account_status'].get('execution_authorized', False)))
    atomic_json(args.output/'request_manifest.json',backend.planned)
    atomic_json(args.output/'results.json',report)
    print(json.dumps(dict(completed=True,dry_run=not args.execute,
                         planned_generation_calls=len(backend.planned),output=str(args.output))))


if __name__ == '__main__':
    try:
        main()
    except (BudgetError, BlockingIOError) as error:
        raise SystemExit(str(error)) from None
