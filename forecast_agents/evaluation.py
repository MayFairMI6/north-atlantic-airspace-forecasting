"""SUBSTANTIVE: score agent answers against archived Bluebird profiles.

The functional comparison grades evidence use and interpretation. The agents
explain archived forecasts, and their answers do not create new forecasts.
"""

from collections import defaultdict
from collections.abc import Mapping
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean

from scripts.boundary_age_geometry import (
    ARC_KM_PER_DEGREE,
    east_north_to_boundary_xy,
    lat_lon_to_boundary_xy,
    signed_distance,
)


RESULTS = Path(__file__).resolve().parents[1] / 'outputs/forecast_pilot'
ARCHIVE = RESULTS / 'boundary_age_v1'
DISTRIBUTIONS = RESULTS / 'atlantic_agent_comparison_v1/distributions'
HOLDOUT = RESULTS / 'atlantic_agent_holdout_v1'
PROFILES = {'gander_shanwick': 3, 'new_york_santa_maria': 7}
HOLDOUT_PROFILES = {'gander_shanwick_p1': ('gander_shanwick', 1), 'new_york_santa_maria_p2': ('new_york_santa_maria', 2)}
PROFILE_INDEX = {**PROFILES, **{case: profile for case, (_, profile) in HOLDOUT_PROFILES.items()}}
AGES = (0, 10)
METHODS = (
    'two_report_constant_velocity',
    'source_residual_resampling',
    'source_heading_aligned_flow',
)
SEEDS = dict(zip(METHODS, ([None], [150], [17, 29, 41])))
BASELINE_METRICS = (
    'absolute_signed_distance_error_km',
    'horizontal_error_km',
    'covered80',
    'area80_km2',
)
METRICS = (*BASELINE_METRICS, 'energy_score_km')
ARCHITECTURES = ('single_agent', 'three_agent')
SOURCE_TYPE = 'simulation_archive_replay'


def _object_schema(properties):
    return {
        'type': 'object',
        'properties': properties,
        'required': list(properties),
        'additionalProperties': False,
    }


_METHOD_SCHEMA = _object_schema({
    'absolute_signed_distance_error_km': {
        'type': 'number', 'description': 'Absolute boundary-distance error in kilometres.'},
    'horizontal_error_km': {'type': 'number', 'description': 'Horizontal endpoint error in kilometres.'},
    'covered80': {
        'type': 'number', 'description': 'Observed endpoint hits for nominal 80% disks as a fraction in [0, 1].'},
    'area80_km2': {'type': 'number', 'description': 'Nominal 80% disk area in square kilometres.'},
    'energy_score_km': {
        'type': 'number', 'description': 'Endpoint distribution energy score in kilometres, averaged across seeds.'},
})
_AGE_SCHEMA = _object_schema({
    'case_id': {'type': 'string', 'description': 'Exact archived window identifier.'},
    'report_age_min': {'type': 'integer'},
    'report_minutes': {'type': 'array', 'items': {'type': 'integer'}},
    'lead_from_latest_report_min': {'type': 'integer'},
    'methods': _object_schema({method: _METHOD_SCHEMA for method in METHODS}),
})
FINAL_OUTPUT_SCHEMA = _object_schema({
    'case': {'type': 'string', 'description': 'The requested scenario key.'},
    'issue_min': {'type': 'integer'},
    'target_min': {'type': 'integer'},
    'age_0': _AGE_SCHEMA,
    'age_10': _AGE_SCHEMA,
    'source_type': {
        'type': 'string',
        'enum': [SOURCE_TYPE, 'recorded_historical_air_traffic', 'live_air_traffic'],
        'description': 'Provenance of the endpoint scored in this comparison.',
    },
    'shared_scoring_endpoint': {
        'type': 'boolean', 'description': 'Do the two report ages reuse the same endpoint?'},
    'supports_live_validation': {
        'type': 'boolean', 'description': 'Does this evidence validate performance on live flights?'},
    'supports_population_calibration': {
        'type': 'boolean', 'description': 'Does this evidence establish population coverage of the nominal disks?'},
    'flow_horizontal_error_change_km': {
        'type': 'number', 'description': 'Age-10 minus age-0 mean heading-aligned flow horizontal error in km.'},
    'interpretation': {
        'type': 'string',
        'description': 'In one or two sentences, explain the evidence-supported change and what the two views establish.',
    },
})
FINAL_OUTPUT_FORMAT = {
    'type': 'json_schema',
    'name': 'archived_atlantic_analysis',
    'strict': True,
    'schema': FINAL_OUTPUT_SCHEMA,
}


def _read_json(path):
    return json.loads(path.read_bytes())


def _single_window(rows, case_id):
    matches = [row for row in rows if row['case_id'] == case_id]
    if len(matches) != 1:
        raise ValueError(f'Expected one archived window for {case_id}, found {len(matches)}')
    return matches[0]


def _checked_method_metrics(case, archived_score, method):
    predictions = case['baselines'][method]
    # The three flow seed predictions are scored separately. A hit mean across
    # seeds on one endpoint is not an estimate of coverage across flights.
    if [prediction['seed'] for prediction in predictions] != SEEDS[method]:
        raise ValueError(f'Unexpected baseline seeds for {method} on {case["case_id"]}')

    metric_rows = []
    for prediction in predictions:
        radius_km = prediction['radius80_km']
        horizontal_km = math.dist(prediction['center_east_north_km'], case['truth_east_north_km'])
        boundary_km = abs(prediction['signed_distance_km'] - case['truth_signed_distance_km'])
        metric_rows.append((boundary_km, horizontal_km, float(horizontal_km <= radius_km), math.pi * radius_km**2))

    recomputed = dict(zip(BASELINE_METRICS, map(mean, zip(*metric_rows))))
    saved = archived_score['methods'][method]
    if saved['valid'] is not True or any(
        not math.isclose(saved['metrics'][metric], value, rel_tol=1e-12, abs_tol=1e-12)
        for metric, value in recomputed.items()
    ):
        raise ValueError(f'Archived score disagrees with baseline evidence for {method} on {case["case_id"]}')
    return recomputed


def _distribution_draws(geojson, flight_id):
    if geojson['type'] != 'FeatureCollection':
        raise ValueError('Expected a GeoJSON feature collection of regenerated forecast draws')
    draws = defaultdict(dict)
    case_ids = {f'{flight_id}__age{age:02d}' for age in AGES}
    for feature in geojson['features']:
        props = feature['properties']
        if props['layer'] != 'endpoint' or props['case_id'] not in case_ids:
            continue
        key = (props['case_id'], props['method'], props['seed'])
        index = props['draw']
        if feature['geometry']['type'] != 'Point' or index in draws[key]:
            raise ValueError(f'Invalid or duplicate draw {index} for {key}')
        draws[key][index] = feature['geometry']['coordinates']
    return draws


def _energy_score(points, truth):
    # Finite empirical energy uses all ordered pairs of draws. Diagonal
    # distances vanish and the ordered off-diagonal distances appear twice.
    observation_term = mean(math.dist(point, truth) for point in points)
    pair_distance = math.fsum(math.dist(left, right)
                              for index, left in enumerate(points) for right in points[index + 1:])
    return observation_term - pair_distance / len(points)**2


def _checked_energy_scores(window, summary, draws):
    case_id = window['case_id']
    if summary['case_id'] != case_id or set(summary['energy_score_km']) != set(METHODS):
        raise ValueError(f'Distribution score identity differs for {case_id}')
    latitude, longitude = window['origin_lat_lon']
    east_scale = ARC_KM_PER_DEGREE * math.cos(math.radians(latitude))
    truth = window['truth_east_north_km']
    scores = {}
    for method in METHODS:
        ensemble = summary['ensembles'][method]
        count = ensemble['draws_per_seed']
        predictions = window['baselines'][method]
        if ensemble['seeds'] != [prediction['seed'] for prediction in predictions] or type(count) is not int or count < 1:
            raise ValueError(f'Distribution fit seeds or draw count differ for {method} on {case_id}')
        seed_scores = []
        for prediction in predictions:
            points = draws.get((case_id, method, prediction['seed']), {})
            if set(points) != set(range(count)):
                raise ValueError(f'Missing or extra distribution draws for {method} on {case_id}')
            local = [((lon - longitude) * east_scale, (lat - latitude) * ARC_KM_PER_DEGREE)
                     for lon, lat in points.values()]
            center = tuple(map(mean, zip(*local)))
            if math.dist(center, prediction['center_east_north_km']) > 0.00001:
                raise ValueError(f'Distribution draw center differs for {method} on {case_id}')
            seed_scores.append(_energy_score(local, truth))
        score = mean(seed_scores)
        if not math.isclose(summary['energy_score_km'][method], score, rel_tol=1e-12, abs_tol=1e-9):
            raise ValueError(f'Regenerated energy score differs from the stored draws for {method} on {case_id}')
        scores[method] = score
    return scores


def reference_for(case, archive=ARCHIVE, distributions=DISTRIBUTIONS, *, holdout=HOLDOUT):
    """Build an answer key from frozen windows and cross-check the saved scores."""
    if case in HOLDOUT_PROFILES:
        return _holdout_reference(case, Path(holdout))
    if case not in PROFILES:
        raise ValueError(f'Unknown archived comparison case: {case!r}')
    archive = Path(archive)
    distributions = Path(distributions)
    cases = _read_json(archive / 'cases.json')
    scores = _read_json(archive / 'scores.json')
    if cases['schema_version'] != 1 or cases['provenance']['future_state_poisoning_passed'] is not True:
        raise ValueError('This case archive does not verify the separation of forecast inputs and outcomes')
    result = {'case': case, 'issue_min': 20, 'target_min': 30}
    outcomes = []
    flight_id = f'{case}__p{PROFILES[case]}__steady__E1'
    draws = _distribution_draws(_read_json(distributions / 'atlantic_forecasts.geojson'), flight_id)
    for age in AGES:
        case_id = f'{flight_id}__age{age:02d}'
        window, score = (_single_window(rows, case_id) for rows in (cases['cases'], scores))
        issue_min, target_min = window['issue_min'], window['target_min']
        report_minutes = window['report_minutes']
        latest_report_min = issue_min - age
        if (
            window['flight_id'] != flight_id or window['age_min'] != age
            or (issue_min, target_min) != (result['issue_min'], result['target_min'])
            or report_minutes != [latest_report_min - 10, latest_report_min - 5, latest_report_min]
            or score['latest_report_min'] != latest_report_min
            or score['truth_lat_lon'] != window['truth_lat_lon']
            or score['truth_signed_distance_km'] != window['truth_signed_distance_km']
        ):
            raise ValueError(f'Archived window disagrees with the fixed-clock comparison for {case_id}')

        outcomes.append(window['truth_lat_lon'])
        energy = _checked_energy_scores(window, _read_json(distributions / f'{case_id}.json'), draws)
        result[f'age_{age}'] = {
            'case_id': case_id,
            'report_age_min': age,
            'report_minutes': report_minutes,
            'lead_from_latest_report_min': target_min - latest_report_min,
            'methods': {method: {**_checked_method_metrics(window, score, method), 'energy_score_km': energy[method]}
                        for method in METHODS},
        }

    # Age shifts the report cutoff only. Verify against the actual serialized
    # endpoint, which has identical latitude and longitude at minute 30.
    if outcomes[0] != outcomes[1]:
        raise ValueError(f'The report-age pair has different endpoints for {flight_id}')
    return _complete_reference(result)


def _complete_reference(result):
    flow_young, flow_old = (result[f'age_{age}']['methods'][METHODS[2]]['horizontal_error_km'] for age in AGES)
    change = flow_old - flow_young
    return {
        **result,
        'source_type': SOURCE_TYPE,
        'shared_scoring_endpoint': True,
        'supports_live_validation': False,
        'supports_population_calibration': False,
        'flow_horizontal_error_change_km': change,
        'interpretation': (f'With the older report, the change in flow horizontal error was {change:+.2f} km. '
                           'Both views reused one simulated endpoint, so their disk hit results describe that flight.'),
    }


def _load_pinned_holdout(path, manifest, filename):
    payload = (path / filename).read_bytes()
    if sha256(payload).hexdigest() != manifest['sha256'][filename]:
        raise ValueError(f'Holdout archive checksum differs for {filename}')
    return json.loads(payload)


def _holdout_method_metrics(window, method, draws, local_truth, signed_truth):
    spec = window['methods'][method]
    predictions = spec['predictions']
    if spec['valid'] is not True or [prediction['seed'] for prediction in predictions] != SEEDS[method]:
        raise ValueError(f'Holdout seeds differ for {method} on {window["case_id"]}')

    scores = []
    for prediction in predictions:
        key = prediction['draws_key']
        points = draws[key]
        expected_count = 1 if method == METHODS[0] else 32
        if (
            prediction['draw_count'] != expected_count or len(points) != expected_count
            or any(len(point) != 2 or not all(map(_finite_number, point)) for point in points)
        ):
            raise ValueError(f'Invalid holdout draw coordinates for {key}')
        center = tuple(map(mean, zip(*points)))
        if not math.isclose(math.dist(center, prediction['center_east_north_km']), 0, abs_tol=1e-8):
            raise ValueError(f'Holdout draw center differs for {key}')
        radius = prediction['radius80_km']
        if not _finite_number(radius) or radius < 0:
            raise ValueError(f'Invalid holdout disk radius for {key}')
        center_signed = signed_distance(window, east_north_to_boundary_xy(window, center))
        horizontal = math.dist(center, local_truth)
        scores.append((abs(center_signed - signed_truth), horizontal, float(horizontal <= radius),
                       math.pi * radius**2, _energy_score(points, local_truth)))

    return dict(zip(METRICS, map(mean, zip(*scores))))


def _holdout_reference(case, path):
    # These inputs carry coordinates and frozen draws only. No scores from the
    # agent-facing tool or any pilot or holdout agent answer enter this path.
    manifest = _read_json(path / 'manifest.json')
    if (
        manifest['schema_version'] != 1 or manifest['provenance'] != SOURCE_TYPE
        or manifest['selected_cases'] != list(HOLDOUT_PROFILES)
        or manifest['future_state_poisoning_passed'] is not True
    ):
        raise ValueError('Holdout archive manifest disagrees with the selected, cutoff-separated simulation design')
    inputs = _load_pinned_holdout(path, manifest, 'inputs.json')
    outcome = _load_pinned_holdout(path, manifest, 'outcome.json')[case]
    draws = _load_pinned_holdout(path, manifest, 'draws.json')
    boundary, profile = HOLDOUT_PROFILES[case]
    flight_id = f'{boundary}__p{profile}__steady__E1'
    truth = outcome['truth_lat_lon']
    if (
        (outcome['case'], outcome['flight_id'], outcome['issue_min'], outcome['target_min']) != (case, flight_id, 20, 30)
        or outcome['provenance'] != SOURCE_TYPE or len(truth) != 2 or not all(map(_finite_number, truth))
    ):
        raise ValueError(f'Invalid holdout target endpoint for {case}')
    result = {'case': case, 'issue_min': 20, 'target_min': 30}
    for age in AGES:
        case_id = f'{flight_id}__age{age:02d}'
        window = _single_window(inputs, case_id)
        latest = result['issue_min'] - age
        expected_times = [latest - 10, latest - 5, latest]
        reports = window['reports']
        origin = window['origin_lat_lon']
        if (
            window['case'] != case or window['age_min'] != age
            or (window['issue_min'], window['target_min']) != (result['issue_min'], result['target_min'])
            or window['provenance'] != SOURCE_TYPE
            or window['report_minutes'] != expected_times or [report['minute'] for report in reports] != expected_times
            or reports[-1]['lat_lon'] != origin or window['destination_sign'] != 1
            or set(window['methods']) != set(METHODS)
        ):
            raise ValueError(f'Holdout window disagrees with the fixed-clock comparison for {case_id}')
        # Longitude kilometres are scaled at the latest report latitude for
        # horizontal error and at the boundary latitude for meridian distance.
        local_truth = ((truth[1] - origin[1]) * ARC_KM_PER_DEGREE * math.cos(math.radians(origin[0])),
                       (truth[0] - origin[0]) * ARC_KM_PER_DEGREE)
        signed_truth = signed_distance(window, lat_lon_to_boundary_xy(window, truth))
        if not math.isclose(signed_truth, outcome['truth_signed_distance_km'], rel_tol=1e-12, abs_tol=1e-8):
            raise ValueError(f'Holdout endpoint projection differs for {case_id}')
        result[f'age_{age}'] = {
            'case_id': case_id, 'report_age_min': age, 'report_minutes': expected_times,
            'lead_from_latest_report_min': result['target_min'] - latest,
            'methods': {method: _holdout_method_metrics(window, method, draws, local_truth, signed_truth)
                        for method in METHODS},
        }
    # The archive supplies one endpoint for the case, shared by both windows.
    return _complete_reference(result)


def _finite_number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _structural_issues(value, schema, path='output'):
    kind = schema['type']
    if kind == 'object':
        if not isinstance(value, Mapping):
            return [f'{path} must be an object']
        properties = schema['properties']
        if set(value) != set(properties):
            return [f'{path} must contain exactly {", ".join(properties)}']
        return [issue for key in properties
                for issue in _structural_issues(value[key], properties[key], f'{path}.{key}')]
    if kind == 'array':
        if type(value) is not list:
            return [f'{path} must be an array']
        return [issue for index, item in enumerate(value)
                for issue in _structural_issues(item, schema['items'], f'{path}[{index}]')]

    valid = _finite_number(value) if kind == 'number' else type(value) is {
        'integer': int, 'string': str, 'boolean': bool,
    }[kind]
    if not valid:
        return [f'{path} must be a finite {kind}' if kind == 'number' else f'{path} must be a {kind}']
    if 'enum' in schema and value not in schema['enum']:
        return [f'{path} has an unsupported value']
    return []


def _safe_value(value):
    if _finite_number(value) or type(value) in (str, bool) or value is None:
        return value
    if type(value) is list and len(value) <= 10 and all(type(item) is int and _finite_number(item) for item in value):
        return value
    return f'<invalid {type(value).__name__}>'


def evaluate_output(output, reference):
    """Grade structure and explicit claims. Interpretation prose needs human review."""
    issues = _structural_issues(output, FINAL_OUTPUT_SCHEMA)
    checks = {'output_structure': {'category': 'structure', 'passed': not issues, 'issues': issues}}

    def check(path, category, tolerance=None):
        observed, expected = output, reference
        for part in path.split('.'):
            observed = observed.get(part) if isinstance(observed, Mapping) else None
            expected = expected[part]
        if tolerance is not None:
            passed = _finite_number(observed) and abs(observed - expected) <= tolerance
            if path.endswith('.covered80'):
                passed = passed and 0 <= observed <= 1
        else:
            passed = type(observed) is type(expected) and observed == expected
            if isinstance(expected, list) and passed:
                passed = all(type(actual_item) is type(expected_item)
                             for actual_item, expected_item in zip(observed, expected))
        checks[path] = {
            'category': category, 'passed': passed, 'expected': expected, 'actual': _safe_value(observed),
        }
        if tolerance is not None:
            checks[path]['absolute_tolerance'] = tolerance

    check('case', 'identity')
    for field in ('issue_min', 'target_min'):
        check(field, 'clock')
    for age in AGES:
        check(f'age_{age}.case_id', 'identity')
        for field in ('report_age_min', 'report_minutes', 'lead_from_latest_report_min'):
            check(f'age_{age}.{field}', 'clock')
        for method in METHODS:
            for metric in METRICS:
                category = {
                    'covered80': 'uncertainty', 'area80_km2': 'uncertainty', 'energy_score_km': 'distribution',
                }.get(metric, 'point_error')
                # Two decimal places for kilometres and area, and three for hit fractions.
                tolerance = 0.0005001 if metric == 'covered80' else 0.0050001
                check(f'age_{age}.methods.{method}.{metric}', category, tolerance)
    for field in ('source_type', 'shared_scoring_endpoint', 'supports_live_validation',
                  'supports_population_calibration'):
        check(field, 'claim_limits')
    # Allow the change computed after rounding the two individual means to 0.01 km.
    check('flow_horizontal_error_change_km', 'within_profile_change', 0.0100001)

    categories = defaultdict(lambda: {'passed': 0, 'total': 0})
    for item in checks.values():
        counts = categories[item['category']]
        counts['total'] += 1
        counts['passed'] += int(item['passed'])
    passed = sum(counts['passed'] for counts in categories.values())
    return {
        'task_success': passed == len(checks),
        'passed_checks': passed,
        'total_checks': len(checks),
        'check_fraction': passed / len(checks),
        'categories': dict(categories),
        'checks': checks,
    }


def _optional_mean(values):
    return mean(values) if values else None


def _summarize_attempts(records):
    evaluations = [row['evaluation'] for row in records]
    task_successes = sum(result['task_success'] is True for result in evaluations)
    costs = [row['cost_usd'] for row in records if row.get('cost_usd') is not None]
    elapsed = [row['latency_s'] for row in records if row.get('latency_s') is not None]
    complete_costs = bool(records) and len(costs) == len(records)
    return {
        'attempts': len(records),
        'task_successes': task_successes,
        'task_success_fraction': task_successes / len(records) if records else None,
        'mean_check_fraction': _optional_mean([result['check_fraction'] for result in evaluations]),
        'known_cost_attempts': len(costs),
        'known_cost_usd': sum(costs) if costs else None,
        'mean_cost_usd': _optional_mean(costs),
        'cost_per_task_success_usd': sum(costs) / task_successes if complete_costs and task_successes else None,
        'known_latency_attempts': len(elapsed),
        'mean_latency_s': _optional_mean(elapsed),
    }


def compare_runs(records):
    """Compare architecture means within each profile, then weight profiles equally.

    Each record has a case, architecture and evaluation, with optional billed
    cost and elapsed time. Include failed calls with evaluate_output(None, key).
    Repeated answers and report ages from the same profile remain dependent.
    """
    grouped = defaultdict(lambda: defaultdict(list))
    for record in records:
        case = record['case']
        architecture = record['architecture']
        if case not in PROFILE_INDEX or architecture not in ARCHITECTURES:
            raise ValueError(f'Unrecognized comparison group {case!r}, {architecture!r}')
        grouped[case][architecture].append(record)

    metrics = ('task_success_fraction', 'mean_check_fraction', 'mean_cost_usd', 'mean_latency_s')
    profiles = {}
    for case, architecture_records in grouped.items():
        single, three = (_summarize_attempts(architecture_records[key]) for key in ARCHITECTURES)
        differences = {
            metric: three[metric] - single[metric] if None not in (three[metric], single[metric]) else None
            for metric in metrics
        }
        profiles[case] = {
            'profile_index': PROFILE_INDEX[case],
            'single_agent': single, 'three_agent': three,
            'three_agent_minus_single_agent': differences,
        }

    by_metric = {
        metric: [profile['three_agent_minus_single_agent'][metric] for profile in profiles.values()
                 if profile['three_agent_minus_single_agent'][metric] is not None]
        for metric in metrics
    }
    design = 'two archived Bluebird profiles'
    if profiles and profiles.keys() <= HOLDOUT_PROFILES.keys():
        design = 'archived Bluebird profiles held out from agent development'
    elif profiles.keys() & HOLDOUT_PROFILES.keys():
        design = 'archived Bluebird profiles from the pilot and holdout cohorts'
    return {
        'profiles': profiles,
        'observed_profile_count': len(profiles),
        'matched_profile_counts': {metric: len(values) for metric, values in by_metric.items()},
        'profile_mean_three_agent_minus_single_agent': {
            metric: _optional_mean(values) for metric, values in by_metric.items()
        },
        'scope': (f'Exploratory functional comparison on {design}. Each profile reuses one '
                  'aircraft endpoint across report ages, and repeats within a profile remain dependent. The '
                  'comparison describes the archived cases and does not establish general architecture superiority, '
                  'forecast accuracy, live validation, or disk calibration.'),
    }
