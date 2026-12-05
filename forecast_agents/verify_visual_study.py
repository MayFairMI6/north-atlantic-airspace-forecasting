"""SUBSTANTIVE. Verify the frozen visual study and recompute its scores offline.

This command reads existing artifacts. It does not dispatch models, generate
hidden trajectories, or write study files. Scoring starts only after the full
selection manifest and its underlying receipts have been checked.
"""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import product
import json
from math import comb, isclose, isfinite
from pathlib import Path
import re
from statistics import mean

from . import visual_decisions as study
from . import visual_sdk as sdk


stage_one = study.stage_one
read = stage_one.read
digest = stage_one.digest
WINDS = ("steady", "gusts")
TIE_KM = 1e-8


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def close(actual, expected, detail):
    if actual is None or expected is None:
        require(actual is expected, detail)
    else:
        require(isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10), detail)


def _chronology_records(preregistration, chronology_path):
    if chronology_path is None:
        return None

    paths = ['frozen_selections.json', 'scoring/results.json',
             *(f'scoring/panels/{case_id}.json' for case_id in preregistration['profile_order'])]
    chronology = read(chronology_path)
    records = chronology['files']
    require(chronology['schema_version'] == 1 and set(records) == set(paths),
            'Chronology record does not cover the frozen selections, outcome panels and results')
    return records


def _artifact_mtime_ns(directory, name, chronology):
    path = directory / name
    if chronology is None:
        return path.stat().st_mtime_ns

    record = chronology[name]
    timestamp = record['mtime_unix_ns']
    require(type(timestamp) is int and timestamp > 0 and record['sha256'] == digest(path),
            f'Chronology timestamp or artifact hash mismatch at {name}')
    return timestamp


def _receipt_finish_ns(receipt):
    finished = datetime.fromisoformat(receipt['finished_at'])
    require(finished.utcoffset() is not None, 'Provider receipt finish time has no UTC offset')
    elapsed = finished - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return ((elapsed.days * 86_400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds) * 1_000


def _cost(call, request_id):
    """Check USD estimates from saved token counts and short-context rates."""
    cost = call.get("cost_nanodollars")
    estimate = call.get("estimated_cost_usd")
    require(estimate == (cost / 10**9 if cost is not None else None), request_id)
    if cost is None:
        return
    model = re.sub(r"-\d{4}-\d{2}-\d{2}$", "", call["model"] or call["requested_model"])
    require(model in sdk._PRICES and call['service_tier'] in ('default', 'standard', None), request_id)
    usage = call['token_counts']
    require(all(value is None or type(value) is int and value >= 0 for value in usage.values()), request_id)
    inputs, outputs = usage['input_tokens'], usage['output_tokens']
    cached = usage['cached_input_tokens'] or 0
    writes = usage['cache_write_tokens'] or 0
    regular, cache_read, short_write, long_write, output = sdk._PRICES[model]
    require(inputs >= cached + writes and usage['total_tokens'] in (None, inputs + outputs)
            and outputs >= (usage['reasoning_tokens'] or 0)
            and inputs >= (usage['image_input_tokens'] or 0), request_id)
    short_cost = (inputs - cached - writes) * regular + cached * cache_read + writes * short_write + outputs * output
    # The aggregate receipt records writes but omits their duration split.
    extra = cost - short_cost
    step = long_write - short_write
    require(type(cost) is int and 0 <= extra <= writes * step and extra % step == 0, request_id)


def _ledger(calls):
    priced = [call['cost_nanodollars'] for call in calls if call.get('cost_nanodollars') is not None]
    return {
        'provider_dispatches': len(calls), 'priced_dispatches': len(priced),
        'unpriced_dispatches': len(calls) - len(priced),
        'known_list_price_usd': sum(priced) / 10**9,
        'complete_list_price_usd': sum(priced) / 10**9 if len(priced) == len(calls) else None,
    }


def _receipt(folder, reference, stage_receipts):
    path = study._receipt_path(folder, reference['request_id'])
    require(path not in stage_receipts, f'Duplicate receipt {path}')
    if 'receipt_sha256' in reference:
        require(digest(path) == reference['receipt_sha256'], f'Receipt changed at {path}')
    receipt = read(path)
    fingerprint = study._hash_text(study._json({key: receipt[key] for key in ('request', 'runtime', 'version')}))
    require(receipt['request_id'] == reference['request_id'] and receipt['request_sha256'] == fingerprint,
            f'Receipt request identity mismatch at {path}')
    calls = receipt['provider_calls']
    for index, call in enumerate(calls, start=1):
        require(call['sequence'] == index, f'Dispatch sequence mismatch at {path}')
        _cost(call, receipt['request_id'])
    totals = _ledger(calls)
    require(receipt['estimated_cost_usd'] == totals['complete_list_price_usd']
            and receipt['known_estimated_cost_usd'] == totals['known_list_price_usd']
            and receipt['usage']['priced_calls'] == totals['priced_dispatches']
            and receipt['usage']['unpriced_calls'] == totals['unpriced_dispatches'], f'Receipt cost mismatch at {path}')
    stage_receipts[path] = receipt
    return receipt


def _stage_one_turn(path, case, row, model, condition, receipt, files):
    prompt = f'Case ID: {case}. {stage_one.QUESTION}'
    if condition == 'numeric':
        prompt += '\nTimestamped map values using the same coordinate frame and displayed precision:\n'
        prompt += json.dumps(row['numeric'], separators=(',', ':'))
    metadata = receipt['request']
    call, = receipt['provider_calls']
    require(metadata['model'] == call['requested_model'] == model
            and metadata['reasoning_effort'] == call['reasoning_effort'] == stage_one.MODELS[model]
            and metadata['max_output_tokens'] == call['max_output_tokens'] == 4096
            and metadata['prompt_sha256'] == study._hash_text(prompt)
            and metadata['instructions_sha256'] == study._hash_text(stage_one.INSTRUCTIONS)
            and metadata['images'] == call['input_images']
            and [image['sha256'] for image in metadata['images']] == [digest(path / file) for file in files]
            and call['role'] == 'executor' and not receipt['advisor_calls'], f'Stage 1 input mismatch at {case}/{model}/{condition}')


def verify_stage_one(directory):
    protocol, scores, review, gate = (read(directory / f'{name}.json') for name in
                                      ('protocol', 'scores', 'evidence_review', 'gate'))
    require(protocol == stage_one.protocol(directory), 'Stage 1 frozen protocol changed')
    require(review['scores_sha256'] == gate['scores_sha256'] == digest(directory / 'scores.json')
            and gate['review_sha256'] == digest(directory / 'evidence_review.json')
            and gate['protocol_sha256'] == digest(directory / 'protocol.json'), 'Stage 1 gate hash chain changed')
    index = {(row['case_id'], row['model'], row['condition']): row for row in scores}
    reviewed = {(row['case_id'], row['model'], row['condition']): row['result_sha256']
                for row in review['reviewed_responses']}
    require(len(index) == len(scores) == len(reviewed) == len(review['reviewed_responses']) == 72
            and reviewed == {cell: row['result_sha256'] for cell, row in index.items()}, 'Stage 1 review coverage mismatch')
    keys = read(directory / 'private_keys.json')
    receipts = {}
    replacements = 0
    recovery_path = directory / 'interruption_recovery.json'
    recovery = read(recovery_path)['replacements'] if recovery_path.is_file() else {}
    for row, model, condition in product(stage_one.load_inputs(directory), stage_one.MODELS, stage_one.CONDITIONS):
        case = row['case_id']
        scored = index[case, model, condition]
        folder = directory / 'runs' / case / model / condition
        request_id = stage_one.reading_request_id(directory, case, model, condition)
        receipt = _receipt(folder, {'request_id': request_id}, receipts)
        files = row['image_files'] if condition == 'ordered_frames' else row['image_files'][-1:] if condition == 'single_frame' else []
        _stage_one_turn(directory, case, row, model, condition, receipt, files)
        original = f'visual-v1:{case}:{model}:{condition}'
        if original != request_id:
            entry = recovery[original]
            interrupted = _receipt(folder, {'request_id': original, 'receipt_sha256': entry['original_receipt_sha256']}, receipts)
            _stage_one_turn(directory, case, row, model, condition, interrupted, files)
            require(interrupted['request'] == receipt['request'] and entry['known_original_cost_usd'] is None
                    and interrupted['estimated_cost_usd'] is None, f'Authorized replacement changed at {original}')
            replacements += 1
        result_path = folder / 'result.json'
        result = read(result_path)
        output, status = receipt['output'], receipt['status']
        require(result['sdk_receipt_id'] == request_id and scored['result_sha256'] == digest(result_path)
                and all(result[key] == receipt[key] for key in ('output', 'status', 'provider_calls', 'estimated_cost_usd'))
                and scored['output'] == output and scored['status'] == status, f'Stage 1 score does not match {request_id}')
        require(status in ('completed', 'incomplete') and receipt['provider_calls'][0]['http_status'] == 200,
                f'Missing eligible provider response {request_id}')
        checks = (stage_one.validate(output, keys[case]['expected_by_condition'][condition]) if status == 'completed'
                  else dict.fromkeys(stage_one.FIELDS, False))
        require(scored['checks'] == checks and scored['correct'] == all(checks.values()), f'Stage 1 grading mismatch at {request_id}')
    require(replacements == len(recovery) and set(receipts) == set(directory.glob('runs/**/api/*.json')),
            'Stage 1 receipt inventory mismatch')
    outcomes = {}
    for model in stage_one.MODELS:
        subset = [row for row in scores if row['model'] == model]
        claims = {(item['case_id'], item['condition']) for item in review['unsupported_future_claims'][model]}
        require(all((case, model, condition) in index for case, condition in claims), 'Stage 1 flag has no source response')
        claims.update((row['case_id'], row['condition']) for row in subset
                      if (row['output'] or {}).get('future_turn') == 'identifiable')
        correct = {condition: sum(row['correct'] for row in subset if row['condition'] == condition)
                   for condition in stage_one.CONDITIONS}
        outcomes[model] = {'passed': correct['ordered_frames'] >= 10 and not claims,
                           'correct_sequence_cases': correct['ordered_frames'], 'future_leak_claims': len(claims),
                           'all_field_counts': correct, 'completed': sum(row['status'] == 'completed' for row in subset)}
    passing = [model for model in outcomes if outcomes[model]['passed']]
    winner = max(passing, key=lambda model: (outcomes[model]['correct_sequence_cases'], model == 'gpt-6-luna'), default=None)
    require((gate['models'], gate['selected_model'], gate['threshold'], gate['n_cases']) == (outcomes, winner, 10, 12)
            and winner is not None, 'Stage 1 gate result differs from fixed selection rule')
    binding = {'specialist_model': winner, 'specialist_reasoning_effort': stage_one.MODELS[winner],
               'stage_one_gate_sha256': digest(directory / 'gate.json')}
    return binding, receipts


def _geometry(case_id, menu, cases, preregistration):
    require(menu == study.lab.menu(case_id) and set(cases) == set(WINDS), f'Public candidate menu mismatch at {case_id}')
    clock = preregistration['clock']
    for wind in WINDS:
        case = cases[wind]
        frames = case['frames']
        candidates = [item for item in menu['candidates'] if item['wind'] == wind]
        aircraft = {item['aircraft_id'] for item in candidates}
        regions = {item['region_id']: item['aircraft_id'] for item in case['regions']}
        require(case['case_id'] == f'{case_id}_{wind}' and case['boundary_id'] == menu['boundary_id']
                and case['issue_s'] == clock['issue_s'] < clock['target_s'] == case['target_s']
                and [frame['clock_s'] for frame in frames] == preregistration['map_report_clocks_s']
                and frames[-1]['clock_s'] == case['issue_s'], f'Wrong evidence clocks or cutoff at {case_id}/{wind}')
        require(regions == {item['candidate_id']: item['aircraft_id'] for item in candidates}
                and len(case['regions']) == len(aircraft) == 4
                and all(len(frame['aircraft']) == 4 and {item['aircraft_id'] for item in frame['aircraft']} == aircraft
                        and frame['frame_id'] == f"{wind}_{frame['clock_s']}" for frame in frames),
                f'Inconsistent candidate identity at {case_id}/{wind}')
        canonical = study.replay.public_case(case['case_id'], case['boundary_id'], case['issue_s'], case['target_s'],
                                             frames, case['regions'])
        require(case == canonical, f'Unregistered geometry fields at {case_id}/{wind}')


def _pairs(*pairs, menu):
    candidates = {item['candidate_id'] for item in menu['candidates']}
    return all(len(pair) == len(set(pair)) == 2 and set(pair) <= candidates for pair in pairs)


def _proposals(folder, case_id, round_id, menu, receipts):
    record = read(folder / 'proposals.json')
    require(record['case_id'] == case_id and record['round'] == round_id
            and set(record['proposals']) == set(study.ROLE_INSTRUCTIONS) and len(record['receipts']) == 2,
            f'Unexpected proposal sources at {folder}')
    references = {item['request_id']: item for item in record['receipts']}
    for role, output in record['proposals'].items():
        turn = study._proposal_turn(case_id, round_id, role, menu)
        reference = references[turn.request_id]
        receipt = _receipt(folder, reference, receipts)
        require(study._verify_turn(receipt, turn) == output
                and _pairs([output['first'], output['second']], menu=menu)
                and all(reference[key] == receipt[key] for key in ('provider_calls', 'estimated_cost_usd', 'elapsed_s')),
                f'Shared proposal differs from its eligible receipt at {folder}')
    return record


def _decision(directory, folder, decision, protocol, proposals, menu, cases, receipts):
    case_id, round_id, policy, mode = (decision[key] for key in ('case_id', 'round', 'policy', 'modality'))
    turn = study._condition_turn(directory, case_id, round_id, policy, mode, protocol, menu, proposals['proposals'], cases)
    receipt = _receipt(folder, decision, receipts)
    output = study._verify_turn(receipt, turn)
    require(read(folder / 'decision.json') == decision
            and decision['proposals_sha256'] == study._hash_text(study._json(proposals)), f'Frozen decision mismatch at {folder}')
    provisional = [output['provisional_first'], output['provisional_second']]
    final = [output['final_first'], output['final_second']]
    changed = set(provisional) != set(final)
    advice_calls = receipt['advisor_calls']
    require(_pairs(provisional, final, menu=menu) and decision['provisional_pair'] == provisional
            and decision['final_pair'] == final and decision['changed_mind'] == changed
            and decision['rationale'] == output['rationale']
            and len(advice_calls) <= 1 and (policy != 'mandatory' or len(advice_calls) == 1)
            and (advice_calls or not changed), f'Unmatched decision or consultation policy at {folder}')
    consultation = None
    if advice_calls:
        advisor, = advice_calls
        arguments, reply = advisor['arguments'], advisor['output']
        tool_pair = [arguments['provisional_first'], arguments['provisional_second']]
        require(advisor['status'] == 'completed' and advisor['tool_name'] == turn.advisor.tool_name
                and advisor['question_sent'] == study.QUESTION and advisor['tool_call_id']
                and set(tool_pair) == set(provisional) and json.loads(advisor['tool_result']) == reply
                and study.Recommendation.model_validate(reply).model_dump() == reply
                and _pairs([reply['first'], reply['second']], menu=menu), f'Unmatched advisor exchange at {folder}')
        consultation = {'question': study.QUESTION, 'recorded_tool_question': arguments['question'],
                        'question_verbatim': arguments['question'] == study.QUESTION, 'provisional_pair': tool_pair,
                        'reply': reply, 'tool_call_id': advisor['tool_call_id']}
    require(decision['consultation'] == consultation
            and decision['cell_provider_calls'] == len(receipt['provider_calls'])
            and decision['shared_proposal_call_count'] == sum(len(row['provider_calls']) for row in proposals['receipts']),
            f'Consultation or provider-call summary mismatch at {folder}')
    for field in ('elapsed_s', 'estimated_cost_usd'):
        own = receipt[field]
        shared = [item[field] for item in proposals['receipts']]
        total = own + sum(shared) / 4 if own is not None and None not in shared else None
        close(decision[f'cell_{field}'], own, f'Cell {field} mismatch at {folder}')
        close(decision[f'attributed_{field}'], total, f'Attributed {field} mismatch at {folder}')


def _frozen_decisions(directory, protocol, preregistration, frozen_time_ns):
    frozen_path = directory / 'frozen_selections.json'
    require(frozen_path.is_file(), 'All Stage 2 selections must be frozen before reading outcome files')
    frozen = read(frozen_path)
    selections = frozen['selections']
    require(frozen['protocol_sha256'] == digest(directory / 'protocol.json')
            and list(selections) == preregistration['profile_order'] and len(selections) == 12,
            'Frozen Stage 2 manifest does not match preregistration')
    receipts, evidence = {}, {}
    for case_id, decisions in selections.items():
        folder = directory / 'inputs' / case_id
        evidence[case_id] = menu, cases = read(folder / 'menu.json'), read(folder / 'geometry.json')
        _geometry(case_id, menu, cases, preregistration)
        require(len(decisions) == 8 and all(row['case_id'] == case_id for row in decisions), f'Decision identity mismatch at {case_id}')
        expected_order = []
        for round_id in preregistration['rounds']:
            run_folder = directory / 'runs' / case_id / f'round_{round_id}'
            proposals = _proposals(run_folder / 'proposals', case_id, round_id, menu, receipts)
            expected_order.extend((round_id, *cell) for cell in preregistration['condition_order'][case_id][str(round_id)])
            for row in (decision for decision in decisions if decision['round'] == round_id):
                _decision(directory, run_folder / row['policy'] / row['modality'], row, protocol, proposals, menu, cases, receipts)
        require(expected_order == [(item['round'], item['policy'], item['modality']) for item in decisions],
                f'Stage 2 decision order mismatch at {case_id}')
    require(len(receipts) == 144 and set(receipts) == set(directory.glob('runs/**/api/*.json')),
            'Expected exactly 48 shared proposal and 96 decision receipts')
    require(all(_receipt_finish_ns(data) <= frozen_time_ns for data in receipts.values()),
            'A decision or proposal finished after the frozen selection manifest')
    return selections, evidence, receipts


def _claim_value(claim, cases, rounded=False):
    wind, _, seconds = claim['frame_id'].rpartition('_')
    if wind not in cases or not seconds.isdigit():
        return None
    case = cases[wind]
    frames = [frame for frame in case['frames'] if frame['clock_s'] <= int(seconds)]
    if not frames or frames[-1]['frame_id'] != claim['frame_id']:
        return None
    region = next((region for region in case['regions'] if region['region_id'] == claim['candidate_id']), None)
    if region is None:
        return None
    marks = [next(aircraft['east_km'] for aircraft in frame['aircraft'] if aircraft['aircraft_id'] == region['aircraft_id'])
             for frame in frames]
    center, east_radius = region['center_east_km'], region['east_radius_km']
    boundary = case['boundary_east_km']
    if rounded:
        marks = [round(mark, 1) for mark in marks]
        center, east_radius = round(center, 1), round(east_radius, 1)
    if claim['feature'] == 'boundary_side':
        return 'west' if marks[-1] < boundary else 'east' if marks[-1] > boundary else 'on_boundary'
    if claim['feature'] == 'distance_trend':
        if len(marks) == 1:
            return 'indeterminate'
        distances = [abs(mark - boundary) for mark in marks]
        if max(distances) - min(distances) <= 1:
            return 'unchanged'
        if distances == sorted(distances):
            return 'away'
        if distances == sorted(distances, reverse=True):
            return 'toward'
        return 'indeterminate'
    if claim['feature'] == 'forecast_intersection' and int(seconds) == case['issue_s']:
        return 'intersects' if abs(center - boundary) <= east_radius else 'separate'
    return None


def _candidate_values(panel, menu):
    values = {}
    winds = {}
    candidates = panel['candidates']
    require(len(candidates) == 8, f"Wrong number of panel candidates at {panel['case_id']}")
    for data, planned in zip(candidates, menu['candidates'], strict=True):
        candidate_id = data['candidate_id']
        require(all(data[key] == value for key, value in planned.items()), f'Panel candidate differs from menu at {candidate_id}')
        errors = data['flow_cell_horizontal_error_km']
        require(all(isfinite(error) and error >= 0 for error in errors.values()), f'Invalid endpoint errors at {candidate_id}')
        straight = errors['straight_long'] - errors['straight_short']
        turn = errors['turn_long'] - errors['turn_short']
        interaction = turn - straight
        close(data['straight_long_minus_short_km'], straight, candidate_id)
        close(data['turn_long_minus_short_km'], turn, candidate_id)
        close(data[study.lab.INTERACTION], interaction, candidate_id)
        confirmation = data['maneuver_confirmation']
        require(confirmation['preissue_tracks_identical'] and confirmation['realized_after_issue_by_target']
                and menu['clock']['issue_s'] < confirmation['first_100m_route_separation_s'] <= menu['clock']['target_s'],
                f'Maneuver cutoff mismatch at {candidate_id}')
        values[candidate_id] = interaction
        winds[candidate_id] = data['wind']
    require(Counter(winds.values()) == {'steady': 4, 'gusts': 4}, f"Wrong wind groups at {panel['case_id']}")
    return values, winds


def _pair_score(actual, pair, values, winds, panel_mean):
    average = mean(values[candidate] for candidate in pair)
    conditions = sorted({winds[candidate] for candidate in pair})
    require(actual['pair'] == list(pair) and actual['wind_conditions'] == conditions
            and actual['covers_both_winds'] == (len(conditions) == 2), f'Pair identity or winds disagree for {pair}')
    loss = abs(average - panel_mean)
    close(actual['pair_mean_km'], average, f'Wrong pair mean for {pair}')
    close(actual['loss_km'], loss, f'Wrong pair loss for {pair}')
    return loss


def _profile_results(case_id, decisions, profile, panel, menu, cases):
    values, winds = _candidate_values(panel, menu)
    panel_mean = mean(values.values())
    require(profile['boundary_id'] == menu['boundary_id'] and set(profile['candidate_interactions_km']) == set(values),
            f'Wrong reported profile or candidate set at {case_id}')
    for candidate, value in values.items():
        close(profile['candidate_interactions_km'][candidate], value, f'Wrong reported interaction at {case_id}/{candidate}')
    close(profile['panel_mean_interaction_km'], panel_mean, f'Wrong panel mean at {case_id}')
    baseline = profile['stratified_random_baseline']
    cross_wind_pairs = list(product(*(tuple(candidate for candidate in values if winds[candidate] == wind) for wind in WINDS)))
    baseline_results = baseline['enumerated_pairs']
    require(len(cross_wind_pairs) == len(baseline_results) == 16, f'Wrong number of baseline pairs at {case_id}')
    losses = [_pair_score(result, pair, values, winds, panel_mean)
              for result, pair in zip(baseline_results, cross_wind_pairs, strict=True)]
    for key, reducer in [('expected', mean), ('minimum', min), ('maximum', max)]:
        close(baseline[f'{key}_loss_km'], reducer(losses), f'Wrong {key} baseline loss at {case_id}')

    rows = profile['decisions']
    require(len(rows) == len(decisions) == 8, f'Wrong number of scored decisions at {case_id}')
    statistics = defaultdict(list)
    issues = []
    for scored, frozen in zip(rows, decisions, strict=True):
        require(all(scored[key] == value for key, value in frozen.items()), f"Scored selection changed at {frozen['request_id']}")
        final = _pair_score(scored['final_score'], frozen['final_pair'], values, winds, panel_mean)
        initial = _pair_score(scored['provisional_score'], frozen['provisional_pair'], values, winds, panel_mean)
        close(scored['difference_from_expected_baseline_loss_km'], final - mean(losses), frozen['request_id'])
        close(scored['fraction_stratified_pairs_at_least_as_accurate'], sum(loss <= final + TIE_KM for loss in losses) / 16,
              frozen['request_id'])
        consultation = frozen['consultation']
        claims = consultation['reply']['claims'] if consultation else []
        checks = []
        if consultation and (not 1 <= len(claims) <= 3 or not consultation['question_verbatim']):
            issues.append({'request_id': frozen['request_id'], 'claim_count': len(claims),
                           'lead_question_verbatim': consultation['question_verbatim']})
        for claim in claims:
            expected = _claim_value(claim, cases)
            checks.append({**claim, 'expected_value': expected, 'supported': expected == claim['value']})
            rounded = _claim_value(claim, cases, rounded=True) if frozen['modality'] == 'numeric' else expected
            if claim['value'] != expected or rounded != expected:
                issues.append({'request_id': frozen['request_id'], 'claim': claim,
                               'canonical_value': expected, 'rounded_numeric_value': rounded})
        require(scored['specialist_geometry_checks'] == checks, f"Grounded-claim grading mismatch at {frozen['request_id']}")
        statistics[(frozen['policy'], frozen['modality'])].append((scored, final, initial))
    return statistics, mean(losses), issues


def _contrasts(by_arm):
    mm, mn, am, an = (mean(final for _, final, _ in by_arm[arm]) for arm in study.scoring.ARMS)
    return {
        'adaptive_minus_mandatory_km': (am + an - mm - mn) / 2,
        'ordered_maps_minus_numeric_km': (mm + am - mn - an) / 2,
        'policy_by_modality_difference_km': am - an - mm + mn,
        'adaptive_minus_mandatory_maps_km': am - mm,
        'adaptive_minus_mandatory_numeric_km': an - mn,
        'ordered_maps_minus_numeric_mandatory_km': mm - mn,
        'ordered_maps_minus_numeric_adaptive_km': am - an,
    }


def _sign_test(actual, effects, name):
    wins = sum(effect > TIE_KM for effect in effects)
    losses = sum(effect < -TIE_KM for effect in effects)
    count = wins + losses
    p_value = min(1, 2 * sum(comb(count, index) for index in range(min(wins, losses) + 1)) / 2**count)
    require((actual['positive_profiles'], actual['negative_profiles'], actual['tied_profiles'])
            == (wins, losses, len(effects) - count), f'Sign counts differ for {name}')
    close(actual['mean_difference_km'], mean(effects), name)
    close(actual['two_sided_exact_sign_p'], p_value, name)


def _condition_summary(actual, observations, name):
    decisions = [row for row, _, _ in observations]
    consulted = [row['consultation'] for row in decisions if row['consultation']]
    claims = [claim for row in decisions for claim in row['specialist_geometry_checks']]
    wind_counts = Counter(tuple(row['final_score']['wind_conditions']) for row in decisions)
    costs = [row['attributed_estimated_cost_usd'] for row in decisions]
    times = [row['attributed_elapsed_s'] for row in decisions]
    counts = {
        'decisions': 24, 'decisions_with_consultation': len(consulted),
        'changes_of_mind': sum(row['changed_mind'] for row in decisions),
        'pairs_with_both_winds': wind_counts['gusts', 'steady'], 'pairs_with_only_steady': wind_counts['steady',],
        'pairs_with_only_gusts': wind_counts['gusts',], 'specialist_geometry_claims': len(claims),
        'grounded_specialist_geometry_claims': sum(claim['supported'] for claim in claims),
        'decisions_with_unpriced_calls': costs.count(None),
    }
    require(len(decisions) == 24 and all(actual[key] == value for key, value in counts.items()),
            f'Reported condition counts differ for {name}')
    for key, value in {
        'mean_loss_km': mean(final for _, final, _ in observations),
        'mean_difference_from_expected_baseline_loss_km': mean(row['difference_from_expected_baseline_loss_km'] for row in decisions),
        'mean_final_minus_provisional_loss_km': mean(final - initial for _, final, initial in observations),
        'mean_estimated_cost_usd': mean(costs) if None not in costs else None,
        'mean_attributed_sdk_elapsed_s': mean(times) if None not in times else None,
    }.items():
        close(actual[key], value, f'{key} differs for {name}')
    # A correct claim verifies issue-time geometry, not its relation to representativeness.
    grounded = Counter(claim['feature'] for claim in claims if claim['supported'])
    features = Counter(claim['feature'] for claim in claims)
    return {**counts, 'grounded_by_feature': dict(grounded), 'claims_by_feature': dict(features),
            'mean_loss_km': actual['mean_loss_km'], 'mean_list_price_usd': actual['mean_estimated_cost_usd']}


def verify_stage_two(directory, binding, chronology_path=None):
    protocol = study._protocol(directory, binding)
    preregistration = read(directory / 'preregistration.json')
    chronology = _chronology_records(preregistration, chronology_path)
    frozen_path = directory / 'frozen_selections.json'
    freeze_ns = _artifact_mtime_ns(directory, 'frozen_selections.json', chronology)
    selections, evidence, receipts = _frozen_decisions(directory, protocol, preregistration, freeze_ns)
    results_name = 'scoring/results.json'
    results_path = directory / results_name
    results_ns = _artifact_mtime_ns(directory, results_name, chronology)
    results = read(results_path)
    require(results['frozen_selections_sha256'] == digest(frozen_path) and len(results['profiles']) == 12
            and [row['case_id'] for row in results['profiles']] == list(selections), 'Scored profile manifest differs from freeze')
    all_observations, all_contrasts = defaultdict(list), defaultdict(lambda: defaultdict(list))
    baselines, issues = [], []
    for profile in results['profiles']:
        case_id = profile['case_id']
        panel_name = f'scoring/panels/{case_id}.json'
        require(freeze_ns <= _artifact_mtime_ns(directory, panel_name, chronology) <= results_ns,
                f'Stage 2 outcome file appears out of order at {case_id}')
        panel = read(directory / panel_name)
        plan = preregistration['profiles'][case_id]
        require(panel['case_id'] == case_id and panel['profile'] == plan, f'Scored seed or profile changed at {case_id}')
        by_arm, baseline, profile_issues = _profile_results(case_id, selections[case_id], profile, panel, *evidence[case_id])
        issues.extend(profile_issues)
        baselines.append(baseline)
        for arm, rows in by_arm.items():
            require(len(rows) == 2 and {row['round'] for row, _, _ in rows} == {1, 2}, f'Unequal proposal rounds at {case_id}')
            close(profile['mean_loss_km_by_condition']['_'.join(arm)], mean(final for _, final, _ in rows), case_id)
            all_observations[arm].extend(rows)
        for key, effect in _contrasts(by_arm).items():
            close(profile['paired_differences_km'][key], effect, f'Wrong crossed effect at {case_id}')
            all_contrasts[key]['overall'].append(effect)
            all_contrasts[key][plan['boundary']].append(effect)
    summary = results['summary']
    require(summary['decisions'] == 96 and summary['profiles'] == 12, 'Stage 2 sample size differs from preregistration')
    conditions = {'_'.join(arm): _condition_summary(summary['by_condition']['_'.join(arm)], rows, '_'.join(arm))
                  for arm, rows in all_observations.items()}
    for key, groups in all_contrasts.items():
        actual = summary['paired_differences'][key]
        _sign_test(actual['overall'], groups['overall'], key)
        for boundary, record in actual['by_boundary'].items():
            require(len(groups[boundary]) == 6, f'Unequal boundary count for {boundary}')
            _sign_test(record, groups[boundary], f'{key}/{boundary}')
    baseline = mean(baselines)
    close(summary['expected_stratified_random_loss_km'], baseline, 'Overall cross-wind baseline disagreement')
    calls = [call for receipt in receipts.values() for call in receipt['provider_calls']]
    costs = _ledger(calls)
    require(summary['total_provider_calls_including_shared_proposals'] == len(calls), 'Stage 2 call count mismatch')
    close(summary['total_estimated_cost_usd'], costs['complete_list_price_usd'], 'Stage 2 total cost mismatch')
    agreements = [len({tuple(sorted(row['provisional_pair'])) for row in decisions if row['round'] == round_id})
                  for decisions in selections.values() for round_id in preregistration['rounds']]
    return {
        'decisions': 96, 'profiles': 12, 'expected_baseline_loss_km': baseline, 'baseline_pairs_each_profile': 16,
        'by_condition': conditions, 'paired_differences': summary['paired_differences'],
        'profile_rounds_with_same_provisional_pair_in_all_four_arms': agreements.count(1),
        'advisor_geometry_issues': issues, 'finished_receipts': len(receipts),
        'preregistration_sha256': digest(directory / 'preregistration.json'), 'protocol_sha256': digest(directory / 'protocol.json'),
        'frozen_selections_sha256': digest(frozen_path), 'results_sha256': digest(results_path),
    }, receipts


def _all_calls(receipts):
    return [call for receipt in receipts.values() for call in receipt['provider_calls']]


def verify(directory, stage_one_directory, stage_one_only=False, *, chronology_path=None):
    binding, stage_one_receipts = verify_stage_one(stage_one_directory)
    review = {'stage_one': {**binding, **_ledger(_all_calls(stage_one_receipts)), 'receipts': len(stage_one_receipts)}}
    if stage_one_only:
        calls = _all_calls(stage_one_receipts)
    else:
        stage_two, stage_two_receipts = verify_stage_two(directory, binding, chronology_path)
        first_start = min(datetime.fromisoformat(item['started_at']) for item in stage_two_receipts.values())
        latest_read = max(datetime.fromisoformat(item['finished_at']) for item in stage_one_receipts.values()
                          if item.get('finished_at'))
        require(latest_read <= first_start, 'Stage 2 dispatch predates a recorded Stage 1 completion')
        calls = _all_calls(stage_one_receipts) + _all_calls(stage_two_receipts)
        review['stage_two'] = {**stage_two, **_ledger(_all_calls(stage_two_receipts))}
    completed = [call for call in calls if call.get('http_status') == 200]
    require(all(call.get('client_request_id') for call in calls)
            and len({call['client_request_id'] for call in calls}) == len(calls), 'Missing or repeated client dispatch identities')
    for field in ('openai_request_id', 'response_id'):
        require(all(call.get(field) for call in completed) and len({call[field] for call in completed}) == len(completed),
                f'Missing or repeated response identity: {field}')
    review['combined_costs'] = {**_ledger(calls), 'verified_credit_application_usd': None, 'verified_cash_charge_usd': None}
    return review


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--directory', default=study.OUT, type=Path)
    parser.add_argument('--stage-one-directory', default=stage_one.OUT, type=Path)
    parser.add_argument('--stage-one-only', action='store_true')
    parser.add_argument('--chronology', type=Path, help='Use hash-bound original timestamps for extracted study files')
    args = parser.parse_args()
    print(json.dumps(verify(args.directory, args.stage_one_directory, args.stage_one_only,
                            chronology_path=args.chronology), indent=2, allow_nan=False))
