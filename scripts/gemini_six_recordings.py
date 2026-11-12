"""Run the 24-question paired comparison after an exact free token preflight."""
import argparse
import json
import re

import numpy as np

from api_budget import Budget, BudgetError, CAP_NANOUSD, LEDGER, ROOT, atomic_json, digest, exclusive_lock
from gemini_comparison import CONFIG, Rest, execution_gate, load_api_key
from gemini_haneda import dispatch, payload_for, read_answer
from shared_visual_memory import digest as file_digest, select_history, write_rows

OUT = ROOT / 'outputs/shared_memory_budget/gemini_six_recordings'
IMAGES = ROOT / 'data/private/shared_budget_six_recordings'
CAMPAIGN = 'six-recordings-24-questions-v1'
SECONDS_EXPRESSION = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?(?:\s+(?:and|or)\s+\d+(?:\.\d+)?)*)\s+seconds\b', re.I)
UNTIMED_SYSTEM = (
    'Answer only from the supplied video frames in chronological order. '
    'For a supported answer cite the supplied frame IDs that directly establish it. '
    'For a comparison across two moments cite both moments, with one frame per moment. '
    'If the supplied evidence is insufficient, set status to unknown, answer exactly unknown, '
    'and use an empty citations array. Do not infer hidden operational details from visual frames.'
)


def question_seconds(question):
    return list(dict.fromkeys(float(value) for phrase in SECONDS_EXPRESSION.findall(question)
                              for value in re.findall(r'\d+(?:\.\d+)?', phrase)))


def question_time_history(vectors, frame_times, question):
    """Retrieve requested observed times before filling unused historical slots."""
    times = np.asarray(frame_times, dtype=float)
    if len(times) != len(vectors) or len(times) < 6 or not np.all(np.diff(times) > 0):
        raise ValueError('Expected chronological observed frames and a two-frame current buffer')
    history_end = len(times) - 2
    selected = set()
    for target in question_seconds(question):
        if target < times[0] or target > times[-1]:
            continue
        index = int(np.argmin(np.abs(times - target)))
        if index < history_end and abs(times[index] - target) <= 0.51:
            selected.add(index)
    if len(selected) > 4:
        raise ValueError('Requested observed times exceed the four-frame budget')
    changes = np.r_[0.0, np.linalg.norm(np.diff(vectors[:history_end], axis=0), axis=1)]
    for index in np.argsort(-changes, kind='stable'):
        if len(selected) == 4:
            break
        selected.add(int(index))
    return sorted(selected)


def temporal_change_history(vectors, frame_times):
    """Choose the largest adjacent feature change in each elapsed-time quarter."""
    historical = vectors[:-2]
    times = np.asarray(frame_times[:-2], dtype=float)
    if len(times) != len(historical) or len(times) < 4 or not np.all(np.diff(times) > 0):
        raise ValueError('Temporal selection requires four populated chronological quarters')
    edges = np.linspace(times[0], times[-1], 5)
    quarters = np.searchsorted(edges[1:-1], times, side='right')
    change = np.r_[0.0, np.linalg.norm(np.diff(historical, axis=0), axis=1)]
    selected = []
    for quarter in range(4):
        candidates = np.flatnonzero(quarters == quarter)
        if not len(candidates):
            raise ValueError('An observed time quarter has no frame candidates')
        selected.append(int(candidates[np.argmax(change[candidates])]))
    return selected


def untimed_questions(directory, clips):
    references = directory / 'references.json'
    protocol = json.loads((directory / 'protocol.json').read_text())
    if file_digest(references) != protocol['references_sha256']:
        raise ValueError('Frozen untimed questions or evidence changed')
    for name, key in [('recordings.json', 'parent_recordings_sha256'), ('features.npz', 'parent_feature_sha256')]:
        if file_digest(directory.parent / name) != protocol[key]:
            raise ValueError('Frozen untimed recordings or features changed')
    questions = json.loads(references.read_text())
    clips_by_key = {clip['recording']: clip for clip in clips}
    if not questions or len(questions) != len({q['case_id'] for q in questions}):
        raise ValueError('Expected unique untimed questions')
    for question in questions:
        text = question['question']
        if question_seconds(text) or re.search(r'\d|\btimestamp\b', text, re.I):
            raise ValueError('Untimed prompts cannot specify numeric times')
        frames = clips_by_key[question['recording']]['frames']
        observed = {f['frame_id']: f['seconds'] for f in frames}
        current = {f['frame_id'] for f in frames[-2:]}
        groups = [set(group) for group in question['evidence_groups']]
        if question['answerable']:
            if (len(groups) != 2 or not all(g and g <= observed.keys() for g in groups) or
                    max(observed[f] for f in groups[0]) >= min(observed[f] for f in groups[1]) or
                    all(g & current for g in groups)):
                raise ValueError('Expected two distinct evidence moments including earlier evidence')
        elif groups:
            raise ValueError('Abstention control cannot have reference evidence')
    return questions


def prepared_requests(config, policies, campaign, *, untimed=None):
    protocol = json.loads((OUT / 'protocol.json').read_text())
    encoding = json.loads((OUT / 'encoding.json').read_text())
    recordings = OUT / 'recordings.json'
    references = OUT / 'references.json'
    features = OUT / 'features.npz'
    if (file_digest(recordings) != protocol['recordings_sha256'] or
            file_digest(references) != protocol['references_sha256'] or
            file_digest(recordings) != encoding['recordings_sha256'] or
            file_digest(features) != encoding['features_sha256']):
        raise ValueError('Frozen recordings, references or feature provenance changed')
    clips = json.loads(recordings.read_text())
    questions = json.loads(references.read_text())
    if len(clips) != 6 or len({c['source_group'] for c in clips}) != 6 or len(questions) != 24:
        raise ValueError('Expected 24 questions in six recording groups')
    if untimed is not None:
        questions = untimed_questions(untimed, clips)
    if policies == ['question_time']:
        clips.sort(key=lambda clip: not clip['recording'].startswith('frankfurt_'))
    with np.load(features, allow_pickle=False) as cache:
        requests = []
        for clip in clips:
            key = clip['recording']
            frames, vectors = clip['frames'], cache[key]
            if vectors.shape != (len(frames), 512) or not np.isfinite(vectors).all():
                raise ValueError('Invalid recording features')
            q = [q for q in questions if q['recording'] == key]
            if not q and untimed is not None:
                continue
            if untimed is None and (len(q) != 4 or sum(x['answerable'] for x in q) != 3):
                raise ValueError('Expected three answerable questions and one control per recording')
            current_ids = [x['frame_id'] for x in frames[-2:]]
            times = [frame['seconds'] for frame in frames]
            for policy in policies:
                if policy == 'temporal_change':
                    indices = temporal_change_history(vectors, times)
                elif policy == 'question_time':
                    indices = None
                else:
                    indices = select_history(vectors, 4, policy)
                for question in q:
                    chosen = question_time_history(vectors, times, question['question']) if indices is None else indices
                    selected = [frames[i] for i in chosen] + frames[-2:]
                    row = dict(case_id=question['case_id'], recording=key, arm=policy+'_b4', budget=4,
                               question=question['question'], frames=selected, query_time=frames[-1]['seconds'], dialogue=[])
                    payload = payload_for(row, config, current_ids=current_ids, frame_directory=IMAGES)
                    if untimed is not None:
                        payload['systemInstruction']['parts'][0]['text'] = UNTIMED_SYSTEM
                    rid = campaign + ':' + digest({'case': row['case_id'], 'arm': row['arm'], 'payload': payload})
                    requests.append((row, payload, rid))
    expected = len(questions) * len(policies)
    if len(requests) != expected or len({rid for _, _, rid in requests}) != expected:
        raise ValueError('Unexpected number of distinct calls')
    return requests


def coverage_audit(requests, references):
    by_case = {q['case_id']: q for q in references}
    rows = []
    for row, _, _ in requests:
        reference = by_case[row['case_id']]
        ids = {frame['frame_id'] for frame in row['frames']}
        current = {frame['frame_id'] for frame in row['frames'][-2:]}
        groups = [set(group) for group in reference['evidence_groups']]
        rows.append(dict(case_id=row['case_id'], arm=row['arm'],
                         answerable=reference['answerable'],
                         group_covered=[bool(ids & group) for group in groups],
                         current_group_covered=[bool(current & group) for group in groups]))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['prepare', 'count', 'execute'])
    selector = parser.add_mutually_exclusive_group()
    selector.add_argument('--temporal-change', action='store_true')
    selector.add_argument('--question-time', action='store_true')
    selector.add_argument('--untimed', action='store_true')
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text())
    if args.question_time:
        policies, campaign, out = ['question_time'], CAMPAIGN + '-question-time', OUT / 'question_time_v1'
    elif args.temporal_change:
        policies, campaign, out = ['temporal_change'], CAMPAIGN + '-temporal-change', OUT / 'temporal_change_v1'
    elif args.untimed:
        policies, campaign, out = ['recent', 'feature_change'], 'untimed-events-v1', OUT / 'untimed_v1'
    else:
        policies, campaign, out = ['recent', 'feature_change'], CAMPAIGN, OUT
    requests = prepared_requests(config, policies, campaign, untimed=out if args.untimed else None)
    plan = [{'id': rid, 'case_id': row['case_id'], 'arm': row['arm'], 'payload_sha256': digest(payload),
             'frame_ids': [f['frame_id'] for f in row['frames']]} for row, payload, rid in requests]
    plan_hash = digest(plan)
    if args.phase == 'prepare':
        atomic_json(out / 'request_plan.json', plan)
        write_rows(out / 'inference_inputs.jsonl', [row for row, _, _ in requests])
        if args.untimed:
            references = json.loads((out / 'references.json').read_text())
            atomic_json(out / 'coverage_audit.json', coverage_audit(requests, references))
        print(f'Prepared {len(plan)} requests. Plan hash {plan_hash}.')
        return
    if digest(json.loads((out / 'request_plan.json').read_text())) != plan_hash:
        raise BudgetError('Request plan changed after freezing')
    account = execution_gate(config)
    transport = Rest(load_api_key(), account['project_id'])
    budget = Budget()
    output_reserve = config['max_billed_output_tokens'] * config['output_nanousd_per_token']
    with exclusive_lock(str(LEDGER)+'.run.lock', nonblocking=True):
        if args.phase == 'count':
            estimates = {}
            for _, payload, rid in requests:
                count = {'generateContentRequest': {'model': 'models/'+config['model'], **payload}}
                tokens = dispatch(transport, budget, config, 'count:'+rid, count, 'count', 0)['totalTokens']
                estimates[rid] = dict(input_tokens=tokens, reserve_nanousd=tokens*config['input_nanousd_per_token']+output_reserve)
            before = budget.snapshot()
            ceiling = sum(v['reserve_nanousd'] for v in estimates.values())
            if before['halted'] or before['gross_committed_nanousd'] + ceiling > CAP_NANOUSD:
                raise BudgetError('Exact preflight exceeds the cumulative $5 allowance')
            atomic_json(out/'cost_preflight.json', dict(plan_sha256=plan_hash, estimates=estimates,
                        before=before, upper_nanousd=ceiling, generation_calls=len(estimates), count_cost_nanousd=0))
            print(json.dumps(dict(before=before, upper_nanousd=ceiling, generation_calls=len(estimates))))
            return
        preflight = json.loads((out/'cost_preflight.json').read_text())
        estimates = preflight['estimates']
        if (preflight['plan_sha256'] != plan_hash or set(estimates) != {rid for _, _, rid in requests} or
                preflight['upper_nanousd'] != sum(v['reserve_nanousd'] for v in estimates.values())):
            raise BudgetError('Exact cost verification differs from the planned requests')
        for entry in estimates.values():
            tokens = entry['input_tokens']
            if (type(tokens) is not int or not 0 < tokens <= config['max_input_tokens'] or
                    entry['reserve_nanousd'] != tokens * config['input_nanousd_per_token'] + output_reserve):
                raise BudgetError('Invalid cost reservation')
        budget.authorize_campaign(campaign, {rid: digest(payload) for _, payload, rid in requests},
                                  max(e['reserve_nanousd'] for e in estimates.values()))
        results = []
        for row, payload, rid in requests:
            estimate = estimates[rid]
            response = dispatch(transport, budget, config, rid, payload, 'generate', estimate['reserve_nanousd'],
                                estimate['input_tokens'], campaign=campaign)
            ids = [f['frame_id'] for f in row['frames']]
            try:
                answer = read_answer(response, ids)
                error = None
            except (ValueError, TypeError, KeyError) as exc:
                answer, error = None, str(exc)
            results.append(dict(case_id=row['case_id'], arm=row['arm'], recording=row['recording'], frame_ids=ids,
                                answer=answer, contract_error=error, usage=response['usageMetadata']))
            atomic_json(out/'results.json', results)
            print(f"{len(results)}/{len(requests)} {row['case_id']} {row['arm']} {'valid' if error is None else 'invalid'}", flush=True)
        atomic_json(out/'budget_after.json', budget.snapshot())


if __name__ == '__main__':
    main()
