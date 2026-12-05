"""SUBSTANTIVE: score paired, fixed-target boundary forecasts from saved files.

The scorer uses only archived inputs, baseline forecasts, and response objects.
It requires no provider credentials, simulation, or model fitting.
"""

import argparse
from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import mean

from boundary_age_geometry import (
    correction_center_to_east_north,
    east_north_to_boundary_xy,
    signed_distance,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRECTORY = ROOT / 'outputs/forecast_pilot/boundary_age_v1'
ARMS = {
    'two_report_constant_velocity': 'Constant velocity',
    'source_residual_resampling': 'Residual resampling',
    'source_heading_aligned_flow': 'Heading-aligned flow',
    'concise': 'Luna concise',
    'examples': 'Luna with two examples',
}
PROMPTS = ('concise', 'examples')
AGES = (0, 5, 10)
FIELDS = ('along_km', 'left_km', 'radius80_km')
BOUNDARIES = {
    'gander_shanwick': 'Gander–Shanwick',
    'new_york_santa_maria': 'New York Oceanic East–Santa Maria',
}
METRICS = (
    'absolute_signed_distance_error_km', 'horizontal_error_km',
    'covered80', 'area80_km2', 'signed_distance_error_km', 'correct_side',
)
FROZEN_SEEDS = {
    'two_report_constant_velocity': [None],
    'source_residual_resampling': [150],
    'source_heading_aligned_flow': [17, 29, 41],
}


def file_json(path):
    return json.loads(path.read_bytes())


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def dump_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def dump_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def score_prediction(case, center, radius):
    # Horizontal coverage uses the latest-report frame, in kilometres. Signed
    # distance uses the common boundary frame and is positive toward destination.
    boundary_xy = east_north_to_boundary_xy(case, center)
    distance = float(signed_distance(case, boundary_xy))
    error = distance - case['truth_signed_distance_km']
    horizontal = math.dist(center, case['truth_east_north_km'])
    area = radius * (math.pi * radius)
    if not all(math.isfinite(value) for value in (distance, error, horizontal, area)):
        raise ValueError('nonfinite_derived_metric')
    return dict(
        center_east_north_km=[float(value) for value in center],
        center_boundary_xy_km=[float(value) for value in boundary_xy],
        predicted_signed_distance_km=distance, radius80_km=radius,
        signed_distance_error_km=error, absolute_signed_distance_error_km=abs(error),
        horizontal_error_km=horizontal, covered80=horizontal <= radius, area80_km2=area,
        correct_side=side(distance) == side(case['truth_signed_distance_km']),
    )


def side(distance):
    return (distance > 0) - (distance < 0)


def output_fields(items):
    output = {}
    for key, value in items:
        if key in output:
            raise ValueError('duplicate_output_key')
        output[key] = value
    return output


def response_prediction(case, response):
    status = response.get('status')
    if status == 'incomplete':
        details = response.get('incomplete_details')
        reason = details.get('reason') if isinstance(details, dict) else None
        return None, f"incomplete/{reason or 'unknown'}"
    if status != 'completed':
        raw_error = response.get('error') or {}
        code = raw_error.get('code') if isinstance(raw_error, dict) else None
        detail = code or response.get('error_code') or response.get('http_status') or response.get('transport_error')
        return None, f"response_{status or 'unknown'}/{detail or 'unknown'}"
    try:
        content = [part for item in response['output'] if item.get('type') == 'message' for part in item['content']]
        if any(part['type'] == 'refusal' for part in content):
            return None, 'refusal'
        texts = [part['text'] for part in content if part['type'] == 'output_text']
        if len(texts) != 1:
            return None, 'unexpected_output_text_count'
        try:
            forecast = json.loads(texts[0], object_pairs_hook=output_fields)
        except (ValueError, TypeError):
            return None, 'invalid_output_json'
        if not isinstance(forecast, dict) or set(forecast) != set(FIELDS):
            return None, 'invalid_output_fields'
        if any(type(value) not in (int, float) or not math.isfinite(value) for value in forecast.values()):
            return None, 'nonfinite_or_nonnumeric_output'
        if forecast['radius80_km'] < 0:
            return None, 'negative_radius'
        center = correction_center_to_east_north(case, forecast['along_km'], forecast['left_km'])
        return {**forecast, **score_prediction(case, center, forecast['radius80_km'])}, None
    except OverflowError:
        return None, 'nonfinite_derived_metric'
    except (TypeError, AttributeError, KeyError):
        return None, 'invalid_response_structure'
    except ValueError as error:
        return None, str(error)


def load_cases(directory):
    archive = file_json(directory / 'cases.json')
    selection = archive['selection']
    cases = archive['cases']
    groups = selection['groups']
    expected = {
        (group['boundary'], group['profile_index'], group['profile_seed'], weather, aircraft, age)
        for group in groups for weather in group['weather'] for aircraft in group['aircraft'] for age in AGES
    }
    keys = ('boundary_id', 'profile_index', 'profile_seed', 'weather', 'aircraft', 'age_min')
    actual = {tuple(case[key] for key in keys) for case in cases}
    if archive['schema_version'] != 1 or len(cases) != 48 or len(actual) != 48 or actual != expected:
        raise ValueError('Case set differs from the 48 preselected windows')
    if archive['provenance']['future_state_poisoning_passed'] is not True:
        raise ValueError('Pre-issue input separation check failed')
    request_ids = set()
    for case in cases:
        boundary, profile, _, weather, aircraft, age = (case[key] for key in keys)
        prefix = f'{boundary}__p{profile}__{weather}__{aircraft}__age{age:02d}'
        expected_ids = {prompt: f'{prefix}__{prompt}' for prompt in PROMPTS}
        if (case['case_id'] != prefix or case['request_ids'] != expected_ids
                or (case['issue_min'], case['target_min']) != (20, 30)
                or case['report_minutes'] != [10-age, 15-age, 20-age]):
            raise ValueError(f'Case identifiers or fixed clock differ for {prefix}')
        request_ids.update(expected_ids.values())
    if request_ids != set(archive['request_sha256']) or len(request_ids) != selection['requests']:
        raise ValueError('The request checksum list differs from the frozen request IDs')
    return archive


def observed_flight_levels(directory, archive):
    raw = (directory / 'tracks.json').read_bytes()
    if sha256(raw).hexdigest() != archive['provenance']['tracks_sha256']:
        raise ValueError('Simulator track archive failed its frozen checksum')
    tracks = json.loads(raw)
    time_index = {second: index for index, second in enumerate(tracks['time_s'])}
    by_flight = {track['flight_id']: track for track in tracks['tracks']}
    levels = {}
    for case in archive['cases']:
        minute = case['report_minutes'][-1]
        track = by_flight[case['flight_id']]
        # The track's third column is the simulator flight level. Verify
        # the selected second matches the case's latest observed coordinates.
        lat, lon, flight_level = track['states_lat_lon_fl'][time_index[minute * 60]]
        if [lat, lon] != case['report_lat_lon'][-1] or not math.isfinite(flight_level):
            raise ValueError(f"Latest report differs from the track for {case['case_id']}")
        levels[case['case_id']] = flight_level
    return levels


def load_response(directory, request_id):
    path = directory / 'responses' / f'{request_id}.json'
    if not path.exists():
        return None, None, 'missing_response'
    raw = path.read_bytes()
    checksum = sha256(raw).hexdigest()
    try:
        response = json.loads(raw)
    except (ValueError, UnicodeError):
        return None, checksum, 'invalid_response_json'
    if not isinstance(response, dict):
        return None, checksum, 'invalid_response_structure'
    return response, checksum, None


def load_attempt(directory, request_id, request_sha):
    path = directory / 'attempts' / f'{request_id}.json'
    if not path.exists():
        return False, 'missing_attempt_receipt'
    try:
        receipt = file_json(path)
    except (ValueError, UnicodeError):
        return True, 'invalid_attempt_receipt'
    if (not isinstance(receipt, dict) or receipt.get('request_id') != request_id
            or receipt.get('request_sha256') != request_sha or not receipt.get('attempted_utc')):
        return True, 'attempt_receipt_mismatch'
    return True, None


def request_problem(directory, request_id, response, archive):
    path = directory / 'requests' / f'{request_id}.json'
    if not path.exists():
        return 'missing_locked_request'
    if file_hash(path) != archive['request_sha256'][request_id]:
        return 'request_checksum_mismatch'
    request = file_json(path)
    selection = archive['selection']
    if (request.get('model') != selection['model'] or request.get('store') is not False
            or request.get('reasoning', {}).get('effort') != selection['reasoning_effort']
            or request.get('max_output_tokens') != selection['max_output_tokens']):
        return 'unexpected_locked_request_settings'
    if response is None or response.get('status') in {'error', 'transport_error'}:
        return None
    for field in ('model', 'instructions', 'max_output_tokens'):
        if field in response and response[field] != request[field]:
            return f'response_{field}_mismatch'
    if response.get('status') == 'completed' and not response_id(response):
        return 'missing_provider_response_id'
    return None


def response_id(response):
    provider_id = response.get('id') if response else None
    return provider_id if isinstance(provider_id, str) and provider_id else None


def baseline_predictions(case, arm):
    predictions = case['baselines'][arm]
    if [item['seed'] for item in predictions] != FROZEN_SEEDS[arm]:
        raise ValueError(f'Frozen seed list differs for {arm}')
    scores = []
    for prediction in predictions:
        radius = prediction['radius80_km']
        if not math.isfinite(radius) or radius < 0:
            raise ValueError(f'Invalid frozen radius for {arm}')
        score = score_prediction(case, prediction['center_east_north_km'], radius)
        if not math.isclose(score['predicted_signed_distance_km'], prediction['signed_distance_km'], abs_tol=1e-7):
            raise ValueError(f'Frozen signed distance differs for {arm}')
        scores.append(dict(seed=prediction['seed'], **score))
    return scores


def score_cases(directory, archive, flight_levels):
    loaded = {
        request_id: load_response(directory, request_id)
        for request_id in archive['request_sha256']
    }
    provider_ids = Counter(filter(None, (response_id(response) for response, _, _ in loaded.values())))
    scores, failures = [], []
    for case in archive['cases']:
        row = {key: case[key] for key in (
            'case_id', 'flight_id', 'boundary_id', 'profile_index', 'profile_seed', 'weather', 'aircraft',
            'direction', 'age_min', 'truth_signed_distance_km', 'truth_lat_lon',
        )}
        row['latest_report_min'] = case['report_minutes'][-1]
        row['latest_observed_flight_level'] = flight_levels[case['case_id']]
        row['methods'] = {}
        if case['age_min'] == 0:
            issue_xy = east_north_to_boundary_xy(case, [0, 0])
            row['issue_signed_distance_km'] = float(signed_distance(case, issue_xy))
        for arm in ARMS:
            if arm not in PROMPTS:
                predictions = baseline_predictions(case, arm)
                row['methods'][arm] = dict(valid=True, predictions=predictions)
                continue
            request_id = case['request_ids'][arm]
            response, checksum, load_problem = loaded[request_id]
            request_sha = archive['request_sha256'][request_id]
            attempted, attempt_problem = load_attempt(directory, request_id, request_sha)
            problem = request_problem(directory, request_id, response, archive)
            provider_id = response_id(response)
            if not problem and provider_ids[provider_id] > 1:
                problem = 'duplicate_provider_response_id'
            if load_problem == 'missing_response':
                load_problem = 'missing_response_after_attempt' if attempted else 'not_attempted'
                if not attempted:
                    attempt_problem = None
            problem = problem or attempt_problem or load_problem
            prediction = None
            if not problem:
                prediction, problem = response_prediction(case, response)
            row['methods'][arm] = dict(
                valid=prediction is not None, predictions=[prediction] if prediction is not None else [],
                request_id=request_id, request_sha256=request_sha, attempted=attempted,
                response_sha256=checksum, provider_response_id=provider_id,
                status=response.get('status') if response else None,
                usage=(response.get('usage') or {}) if response else {}, failure_reason=problem,
            )
            if problem:
                failures.append(dict(case_id=case['case_id'], request_id=request_id, arm=arm,
                                     boundary_id=case['boundary_id'], age_min=case['age_min'],
                                     reason=problem, attempted=attempted, response_archived=checksum is not None))
        for method in row['methods'].values():
            # Averaging over flow seeds preserves one metric vector per case,
            # so a flow case has the same weight as a single-response case.
            method['metrics'] = metric_means(method['predictions'])
        scores.append(row)
    return scores, failures


def metric_means(items):
    return {metric: mean(item[metric] for item in items) if items else None for metric in METRICS}


def common_rows(rows):
    return [row for row in rows if all(row['methods'][arm]['valid'] for arm in ARMS)]


def window_forecast_table(scores):
    common_ids = {row['case_id'] for row in common_rows(scores)}
    table = []
    for row in scores:
        case = {key: row[key] for key in ('case_id', 'flight_id', 'boundary_id', 'profile_index', 'profile_seed',
                                          'weather', 'aircraft', 'direction', 'age_min', 'latest_report_min',
                                          'latest_observed_flight_level', 'truth_signed_distance_km')}
        for arm, method in row['methods'].items():
            predictions = method['predictions']
            radius = mean(item['radius80_km'] for item in predictions) if predictions else None
            table.append(dict(**case, arm=arm, valid=method['valid'], five_arm_common=row['case_id'] in common_ids,
                              mean_radius80_km=radius, **method['metrics']))
    return table


def summarize_group(rows):
    common = common_rows(rows)
    by_arm = {}
    for arm in ARMS:
        available = [row for row in rows if row['methods'][arm]['valid']]
        by_arm[arm] = dict(
            valid=len(available), common=len(common),
            available_metrics=metric_means([row['methods'][arm]['metrics'] for row in available]),
            common_metrics=metric_means([row['methods'][arm]['metrics'] for row in common]),
        )
    return dict(planned=len(rows), methods=by_arm)


def age_differences(rows):
    by_key = {(r['aircraft'], r['weather'], r['age_min']): r for r in rows}
    comparisons = []
    for early, late in combinations(AGES, 2):
        eligible = [(row, by_key[row['aircraft'], row['weather'], late]) for row in rows if row['age_min'] == early]
        common_early = {row['case_id'] for row in common_rows(rows)}
        common = [(a, b) for a, b in eligible if a['case_id'] in common_early and b['case_id'] in common_early]
        by_arm = {}
        for arm in ARMS:
            matched = [(a, b) for a, b in eligible if a['methods'][arm]['valid'] and b['methods'][arm]['valid']]
            results = {}
            for scope, pairs in (('available', matched), ('common', common)):
                deltas = [
                    {metric: b['methods'][arm]['metrics'][metric] - a['methods'][arm]['metrics'][metric]
                     for metric in METRICS} for a, b in pairs
                ]
                results[scope] = dict(pairs=len(pairs), change=metric_means(deltas))
            by_arm[arm] = results
        comparisons.append(dict(early_age_min=early, later_age_min=late, planned_pairs=len(eligible), methods=by_arm))
    return comparisons


def pairwise_differences(rows):
    comparisons = []
    for first, second in combinations(ARMS, 2):
        paired = [row for row in rows if row['methods'][first]['valid'] and row['methods'][second]['valid']]
        changes = [{metric: row['methods'][second]['metrics'][metric] - row['methods'][first]['metrics'][metric]
                    for metric in METRICS} for row in paired]
        comparisons.append(dict(first=first, second=second, pairs=len(paired), second_minus_first=metric_means(changes)))
    return comparisons


def prompt_selection(scores, has_missing_responses):
    valid = {arm: sum(row['methods'][arm]['valid'] for row in scores) for arm in PROMPTS}
    paired = [row for row in scores if all(row['methods'][arm]['valid'] for arm in PROMPTS)]
    horizontal = {arm: metric_means([row['methods'][arm]['metrics'] for row in paired])['horizontal_error_km']
                  for arm in PROMPTS}
    selected = None
    if valid[PROMPTS[0]] != valid[PROMPTS[1]]:
        selected = max(valid, key=valid.get)
    elif paired and horizontal[PROMPTS[0]] != horizontal[PROMPTS[1]]:
        selected = min(horizontal, key=horizontal.get)
    return dict(selected=selected, provisional=has_missing_responses,
                rule='Highest valid count, then lowest mean horizontal error on common prompt windows.',
                valid_counts=valid, paired_windows=len(paired), paired_mean_horizontal_error_km=horizontal)


def side_counts(values):
    return dict(origin=sum(value < 0 for value in values), boundary=values.count(0),
                destination=sum(value > 0 for value in values))


def largest_concise_error(rows):
    if not rows:
        return None
    metric = 'absolute_signed_distance_error_km'
    worst = max(rows, key=lambda row: row['methods']['concise']['metrics'][metric])
    case = {key: worst[key] for key in ('case_id', 'boundary_id', 'profile_index', 'weather', 'aircraft',
                                      'direction', 'age_min', 'truth_signed_distance_km')}
    case['concise'] = worst['methods']['concise']['predictions'][0]
    case['constant_velocity'] = worst['methods']['two_report_constant_velocity']['predictions'][0]
    return case


def build_summary(archive, scores, failures):
    age_scopes = []
    table = []
    groups = [('overall', 'All cases', scores)]
    for field in ('boundary_id', 'weather', 'direction'):
        for value in sorted({row[field] for row in scores}):
            groups.append((field, value, [row for row in scores if row[field] == value]))
    for boundary in BOUNDARIES:
        for field in ('weather', 'direction'):
            for value in sorted({row[field] for row in scores}):
                groups.append((f'boundary_and_{field}', f'{boundary}/{value}',
                               [row for row in scores if row['boundary_id'] == boundary and row[field] == value]))
    for scope, label, group in groups:
        for age in (*AGES, None):
            rows = [row for row in group if age is None or row['age_min'] == age]
            cell = dict(scope=scope, group=label, age_min=age, **summarize_group(rows))
            cell['pairwise'] = pairwise_differences(rows)
            age_scopes.append(cell)
            for arm, metrics in cell['methods'].items():
                table.append(dict(scope=scope, group=label, age_min=age, arm=arm, planned=cell['planned'],
                                  valid=metrics['valid'], common=metrics['common'],
                                  **{f'{subset}_{metric}': value
                                     for subset in ('common', 'available')
                                     for metric, value in metrics[f'{subset}_metrics'].items()}))
    failures_by_reason = Counter(row['reason'] for row in failures)
    failures_by_arm = {arm: dict(Counter(row['reason'] for row in failures if row['arm'] == arm)) for arm in PROMPTS}
    api = [row['methods'][arm] for row in scores for arm in PROMPTS]
    age_zero = [row for row in scores if row['age_min'] == 0]
    crossings = sum(row['issue_signed_distance_km'] < 0 < row['truth_signed_distance_km'] for row in age_zero)
    profiles = []
    for boundary in BOUNDARIES:
        group = [row for row in scores if row['boundary_id'] == boundary]
        profiles.append(dict(boundary_id=boundary, profile_index=group[0]['profile_index'],
                             profile_seed=group[0]['profile_seed'], comparisons=age_differences(group)))
    input_tokens = sum(row['usage'].get('input_tokens', 0) for row in api)
    output_tokens = sum(row['usage'].get('output_tokens', 0) for row in api)
    reasoning_tokens = sum((row['usage'].get('output_tokens_details') or {}).get('reasoning_tokens', 0) for row in api)
    common = common_rows(scores)
    summary = dict(
        selection=archive['selection'], geometry=archive['geometry'], source_provenance=archive['provenance'],
        windows=len(scores), distinct_endpoints=len(age_zero), issue_to_target_crossings=crossings,
        observed_issue_side_counts=side_counts([row['issue_signed_distance_km'] for row in age_zero]),
        observed_target_side_counts=side_counts([row['truth_signed_distance_km'] for row in age_zero]),
        common_windows=len(common), profiled_boundaries=profiles, comparisons=age_scopes,
        largest_common_concise_boundary_error=largest_concise_error(common),
        prompt_selection=prompt_selection(scores, any(row['response_sha256'] is None for row in api)),
        failure_counts=dict(failures_by_reason), failure_counts_by_arm=failures_by_arm,
        api=dict(planned=len(api), attempted=sum(row['attempted'] for row in api),
                 archived=sum(row['response_sha256'] is not None for row in api),
                 valid=sum(row['valid'] for row in api), input_tokens=input_tokens, output_tokens=output_tokens,
                 reasoning_tokens=reasoning_tokens),
    )
    return summary, table


def dispatch_accounting(directory, summary, scores):
    path = directory / 'dispatch_ledger.json'
    if not path.is_file():
        return None
    ledger = file_json(path)
    if ledger['cases_sha256'] != summary['cases_sha256']:
        raise ValueError('The dispatch ledger names a different frozen case archive')
    api = summary['api']
    expected = {'attempted': api['attempted'], 'responses': api['archived'],
                'input_tokens': api['input_tokens'], 'output_tokens': api['output_tokens']}
    # The dispatch ledger may be one batch behind if read during a live run.
    if any(expected[key] != ledger[key] for key in expected):
        return dict(reconciled=False)
    rates = {key: Decimal(str(value)) for key, value in ledger['prices_per_million_usd'].items()}
    usage = [row['methods'][arm]['usage'] for row in scores for arm in PROMPTS if row['methods'][arm]['usage']]
    token_counts = Counter()
    for row in usage:
        details = row.get('input_tokens_details') or {}
        cached = details.get('cached_tokens', 0)
        cache_write = details.get('cache_write_tokens', 0)
        token_counts.update(input=row['input_tokens'] - cached - cache_write, cache_read=cached,
                            cache_write=cache_write, output=row['output_tokens'])
    estimate = round(sum(rates[key] * count for key, count in token_counts.items()) / 1_000_000, 8)
    if len(usage) != ledger['with_usage'] or estimate != Decimal(str(ledger['estimated_usage_usd'])):
        return dict(reconciled=False)
    return dict(reconciled=True, known_estimated_usd=ledger['estimated_usage_usd'],
                cumulative_known_estimated_usd=ledger['cumulative_estimated_known_usd'],
                attempted_without_usage=ledger['attempted_without_usage'], cumulative_cap_usd=ledger['cumulative_cap_usd'],
                unknown_cost_ceiling_usd=ledger['unknown_cost_ceiling_usd'], retries=ledger['retries'],
                google_requests=ledger['google_requests'])


def shown(value, format_spec='.2f'):
    return '—' if value is None else format(value, format_spec)


def coverage_change(value):
    return '—' if value is None else f'{100 * value:+.1f}'


def best_result(methods, metric):
    values = {arm: result['common_metrics'][metric] for arm, result in methods.items()}
    best = min(values.values())
    labels = ' and '.join(ARMS[arm] for arm, value in values.items() if value == best)
    return labels, best


def report(summary):
    api = summary['api']
    crossed, endpoints = summary['issue_to_target_crossings'], summary['distinct_endpoints']
    lines = [
        '# Report age and fixed-time North Atlantic boundary forecasts', '',
        f"The benchmark scored **{summary['common_windows']}/{summary['windows']} windows across all five arms**. "
        f"The request archive contains {api['archived']}/{api['planned']} response files and {api['valid']} valid forecasts.", '',
        f'Two previously unused Bluebird profiles supplied {endpoints} simulated endpoints, one profile per boundary '
        'with four aircraft and paired steady and gust conditions. Forecasts were issued at minute 20 and scored '
        'at minute 30. Latest reports were 0, 5 or 10 minutes old, with three reports spaced five minutes apart. '
        'The elapsed time from the newest report to the target was therefore 10, 15 or 20 minutes.', '',
        '## Errors and disk coverage by report age', '',
        'Every method in a comparison uses the same windows with valid scores from all five arms. The valid '
        'column gives each arm’s scoreable windows before matching. Boundary error is the absolute difference '
        'between forecast and observed signed distance from the boundary, in kilometres. The sign is '
        'positive toward the destination. Horizontal error is the distance between the forecast and '
        'observed positions. Disk coverage is the fraction of endpoints inside the '
        'forecast’s nominal 80% disk, including its rim. Disk area is π times radius squared. Larger disks '
        'can cover more endpoints even when their centers are less accurate. Flow metrics average three '
        'frozen model seeds within each window.', '',
        '| Age (min) | Forecast | Valid / planned | Matched | Boundary error (km) | Horizontal error (km) | Inside 80% disk | Mean disk area (km²) |',
        '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |',
    ]
    overall = [cell for cell in summary['comparisons'] if cell['scope'] == 'overall']
    for cell in overall:
        age = 'All' if cell['age_min'] is None else cell['age_min']
        for arm, result in cell['methods'].items():
            values = result['common_metrics']
            lines.append(f"| {age} | {ARMS[arm]} | {result['valid']}/{cell['planned']} | {result['common']} | "
                         f"{shown(values['absolute_signed_distance_error_km'])} | {shown(values['horizontal_error_km'])} | "
                         f"{shown(values['covered80'], '.1%')} | {shown(values['area80_km2'], ',.1f')} |")
    if summary['common_windows']:
        boundary_arm, boundary_error = best_result(overall[-1]['methods'], 'absolute_signed_distance_error_km')
        horizontal_arm, horizontal_error = best_result(overall[-1]['methods'], 'horizontal_error_km')
        lines += ['', f'The smallest mean boundary error over the matched windows was {boundary_error:.2f} km '
                       f'for {boundary_arm}. The smallest mean horizontal error was {horizontal_error:.2f} km '
                       f'for {horizontal_arm}.']
    lines += ['', '## Paired changes within each profile', '',
              'Each change is the older report age minus the younger report age, matched on the same aircraft '
              'and weather. All methods use the same paired windows at both ages. The full summary includes '
              '5-to-10-minute changes, method-specific matched counts, and signed error and side accuracy.', '',
              '| Boundary | Forecast | Age comparison (min) | Matched / planned | Δ boundary error (km) | '
              'Δ horizontal error (km) | Δ coverage (percentage points) | Δ disk area (km²) |',
              '| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for profile in summary['profiled_boundaries']:
        for comparison in profile['comparisons']:
            if comparison['early_age_min'] != 0:
                continue
            for arm, result in comparison['methods'].items():
                common = result['common']
                values = common['change']
                lines.append(f"| {BOUNDARIES[profile['boundary_id']]} | {ARMS[arm]} | "
                             f"{comparison['later_age_min']} vs 0 | {common['pairs']}/{comparison['planned_pairs']} | "
                             f"{shown(values['absolute_signed_distance_error_km'], '+.2f')} | "
                             f"{shown(values['horizontal_error_km'], '+.2f')} | "
                             f"{coverage_change(values['covered80'])} | {shown(values['area80_km2'], '+,.1f')} |")
    lines += ['', '## Boundary, weather and direction comparisons', '',
              'Values pool the three ages within a stratum and use windows valid for all five methods. '
              'The downloadable table has each stratum by age, including boundary-by-weather and '
              'boundary-by-direction slices. The full summary also has matched differences for every method pair.', '',
              '| Stratum | Matched / planned | CV boundary error (km) | Residual boundary error (km) | '
              'Flow boundary error (km) | Concise boundary error (km) | Two-example boundary error (km) |',
              '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for cell in summary['comparisons']:
        if cell['age_min'] is not None or cell['scope'] not in {'boundary_id', 'direction', 'weather'}:
            continue
        label = BOUNDARIES.get(cell['group'], cell['group'].capitalize())
        by_arm = cell['methods']
        errors = ' | '.join(shown(result['common_metrics']['absolute_signed_distance_error_km']) for result in by_arm.values())
        lines.append(f"| {label} | {by_arm[PROMPTS[0]]['common']}/{cell['planned']} | {errors} |")
    choice = summary['prompt_selection']
    selected = ARMS[choice['selected']] if choice['selected'] else 'Undetermined'
    counts = choice['valid_counts']
    horizontal = choice['paired_mean_horizontal_error_km']
    paired_error = (' There are no common prompt windows to compare.' if not choice['paired_windows'] else
                    f" The paired mean horizontal errors were {horizontal['concise']:.2f} km for concise and "
                    f"{horizontal['examples']:.2f} km for two examples.")
    provisional = ' The result is provisional while responses remain unavailable.' if choice['provisional'] else ''
    lines += ['', '## Prompt selection and response failures', '',
              f"**Prompt selection is {selected}.** The preset rule takes the higher valid count, then the lower "
              f"mean horizontal error on common prompt windows. Concise returned {counts['concise']} valid forecasts "
              f"and two examples returned {counts['examples']}, with {choice['paired_windows']} paired forecasts."
              f"{paired_error}{provisional} "
              'The primary study outcome is absolute signed boundary-distance error.', '',
              f"The receipts record {api['attempted']} attempts. Archived usage was {api['input_tokens']:,} input tokens "
              f"and {api['output_tokens']:,} output tokens, including {api['reasoning_tokens']:,} reasoning tokens.", '']
    accounting = summary['dispatch_accounting']
    if accounting and accounting['reconciled']:
        lines += [f"The estimated cost for returned usage was **${accounting['known_estimated_usd']:.8f}** and the "
                  f"cumulative estimate including the two pilots was **${accounting['cumulative_known_estimated_usd']:.8f}** "
                  f"against the ${accounting['cumulative_cap_usd']:.0f} cap. The ledger records {accounting['retries']} "
                  f"retries and {accounting['google_requests']} Google requests.", '']
        if accounting['attempted_without_usage']:
            lines += [f"{accounting['attempted_without_usage']} archived attempts have no returned usage. Their "
                      f"reserved ceiling was ${accounting['unknown_cost_ceiling_usd']:.8f}.", '']
    if summary['failure_counts']:
        lines += ['| Failure or missing archive record | Concise | Two examples |', '| --- | ---: | ---: |']
        for failure in sorted(summary['failure_counts']):
            by_arm = summary['failure_counts_by_arm']
            lines.append(f"| `{failure}` | {by_arm['concise'].get(failure, 0)} | {by_arm['examples'].get(failure, 0)} |")
        lines.append('')
    else:
        lines.extend(['All attempts returned a valid forecast. The request and response IDs passed the recorded provenance checks.', ''])
    worst = summary['largest_common_concise_boundary_error']
    if worst:
        forecast, cv = worst['concise'], worst['constant_velocity']
        coverage = 'inside' if forecast['covered80'] else 'outside'
        wind = 'steady wind' if worst['weather'] == 'steady' else 'gusts'
        lines += ['## Retrospective accuracy failure', '',
                  f"The concise prompt’s largest boundary error on the matched windows was "
                  f"**{forecast['absolute_signed_distance_error_km']:.2f} km** for {worst['aircraft']} "
                  f"{worst['direction']} in {wind} at {BOUNDARIES[worst['boundary_id']]} "
                  f"with a {worst['age_min']}-minute-old report. The predicted signed distance was "
                  f"{forecast['predicted_signed_distance_km']:+.2f} km and the observed distance was "
                  f"{worst['truth_signed_distance_km']:+.2f} km. Constant velocity had "
                  f"{cv['absolute_signed_distance_error_km']:.2f} km of boundary error on the same window. "
                  f"The observed endpoint lay {coverage} the concise forecast’s {forecast['radius80_km']:.2f} km disk.", '']
    lines += ['## Scope and offline reproduction', '',
              f'For {crossed}/{endpoints} simulated aircraft and weather runs, the observed endpoint was on the '
              'destination side at the target after being on the origin side at issue. On this design, a '
              'predict-destination rule has 100% side accuracy. The denominator for false crossing rate is zero. Both '
              'weather runs share a profile at each boundary, and every report age reuses the same endpoint. '
              'The comparisons describe these two profiles. Estimating performance or 80% disk calibration '
              'across new profiles and real flights requires independent observations that include crossings '
              'and noncrossings.', '',
              'The per-window table includes the simulated flight level at the latest report minute. For flow, '
              'its radius column averages the three radii and its area column averages the three areas.', '',
              'From the repository root, use the standard Python interpreter and the saved case, track, '
              'request, attempt and response files. The scoring command runs offline and uses the archived '
              'baseline forecast centers and radii.', '',
              '```sh', 'python3 scripts/score_boundary_age.py', '```', '',
              '[Comparison table](boundary_summary.csv) · [Full summary and paired contrasts](summary.json) · '
              '[Per-window forecasts and observed flight levels](window_forecasts.csv) · '
              '[Window scores and response checksums](scores.json) · [Failures by request](failures.json)']
    if accounting is not None:
        lines.extend(['', 'The source benchmark directory also includes the cost and request ledger in `dispatch_ledger.json`.'])
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=DEFAULT_DIRECTORY, help='Saved benchmark directory')
    parser.add_argument('--output-directory', type=Path, help='Write the scoring outputs to a separate directory')
    args = parser.parse_args()
    archive = load_cases(args.directory)
    flight_levels = observed_flight_levels(args.directory, archive)
    scores, failures = score_cases(args.directory, archive, flight_levels)
    summary, table = build_summary(archive, scores, failures)
    summary['cases_sha256'] = file_hash(args.directory / 'cases.json')
    summary['dispatch_accounting'] = dispatch_accounting(args.directory, summary, scores)
    output = args.output_directory or args.directory
    output.mkdir(parents=True, exist_ok=True)
    dump_json(output / 'scores.json', scores)
    dump_json(output / 'failures.json', failures)
    dump_json(output / 'summary.json', summary)
    dump_csv(output / 'boundary_summary.csv', table)
    dump_csv(output / 'window_forecasts.csv', window_forecast_table(scores))
    (output / 'REPORT.md').write_text(report(summary), encoding='utf-8')
    print(f"Scored {summary['api']['valid']}/{summary['api']['planned']} provider forecasts on "
          f"{summary['common_windows']}/{summary['windows']} five-arm matched windows.")


if __name__ == '__main__':
    main()
