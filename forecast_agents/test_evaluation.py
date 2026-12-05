"""PROCEDURAL: exercise the archived answer checks and paired summaries offline."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .evaluation import (
    ARC_KM_PER_DEGREE, HOLDOUT_PROFILES, METHODS, SEEDS, SOURCE_TYPE, compare_runs, evaluate_output, reference_for,
)


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new_york = reference_for('new_york_santa_maria')
        cls.gander = reference_for('gander_shanwick')

    def test_frozen_timing_and_energy(self):
        for key in (self.new_york, self.gander):
            self.assertEqual((key['issue_min'], key['target_min']), (20, 30))
            self.assertEqual(key['age_0']['report_minutes'], [10, 15, 20])
            self.assertEqual(key['age_10']['report_minutes'], [0, 5, 10])
            self.assertEqual(key['age_0']['lead_from_latest_report_min'], 10)
            self.assertEqual(key['age_10']['lead_from_latest_report_min'], 20)
            self.assertTrue(key['shared_scoring_endpoint'])
            for age in ('age_0', 'age_10'):
                cv = key[age]['methods'][METHODS[0]]
                self.assertAlmostEqual(cv['energy_score_km'], cv['horizontal_error_km'])
                self.assertIn('__steady__E1__', key[age]['case_id'])
        self.assertAlmostEqual(self.new_york['flow_horizontal_error_change_km'], 8.0610445586)
        self.assertAlmostEqual(self.gander['flow_horizontal_error_change_km'], 12.0990751542)
        self.assertAlmostEqual(self.new_york['age_10']['methods'][METHODS[2]]['energy_score_km'], 24.8217313225)

    def test_rounded_metrics_and_independent_prose_pass(self):
        output = deepcopy(self.gander)
        for age in ('age_0', 'age_10'):
            for metrics in output[age]['methods'].values():
                for metric, value in metrics.items():
                    metrics[metric] = round(value, 3 if metric == 'covered80' else 2)
        output['flow_horizontal_error_change_km'] = round(
            output['age_10']['methods'][METHODS[2]]['horizontal_error_km']
            - output['age_0']['methods'][METHODS[2]]['horizontal_error_km'], 2)
        output['interpretation'] = 'A separate interpretation for manual review.'
        result = evaluate_output(output, self.gander)
        self.assertTrue(result['task_success'])
        self.assertEqual(result['passed_checks'], 47)

    def test_wrong_clock_claims_and_metrics_are_localized(self):
        output = deepcopy(self.new_york)
        output['age_10']['lead_from_latest_report_min'] = 10
        output['age_10']['report_minutes'] = [False, 5, 10]
        output['age_0']['methods'][METHODS[2]]['energy_score_km'] = output['age_0']['methods'][METHODS[2]][
            'horizontal_error_km']
        output['age_10']['methods'][METHODS[2]]['covered80'] = 0.8
        output['source_type'] = 'live_air_traffic'
        output['supports_population_calibration'] = True
        checks = evaluate_output(output, self.new_york)['checks']
        self.assertEqual({name for name, item in checks.items() if not item['passed']}, {
            'output_structure', 'age_10.lead_from_latest_report_min', 'age_10.report_minutes',
            f'age_0.methods.{METHODS[2]}.energy_score_km', f'age_10.methods.{METHODS[2]}.covered80',
            'source_type', 'supports_population_calibration',
        })

    def test_absent_output_keeps_denominator_and_serializes(self):
        exact = evaluate_output(self.gander, self.gander)
        absent = evaluate_output(None, self.gander)
        self.assertEqual(absent['total_checks'], exact['total_checks'])
        self.assertEqual(absent['passed_checks'], 0)
        self.assertFalse(absent['task_success'])
        invalid = deepcopy(self.gander)
        invalid['flow_horizontal_error_change_km'] = float('nan')
        invalid_result = evaluate_output(invalid, self.gander)
        self.assertFalse(invalid_result['task_success'])
        json.dumps(invalid_result, allow_nan=False)

    def test_comparison_weights_profiles_and_preserves_failures(self):
        def row(key, architecture, passed, cost=None):
            return {
                'case': key['case'], 'architecture': architecture,
                'evaluation': evaluate_output(key if passed else None, key), 'cost_usd': cost,
            }

        runs = [
            row(self.new_york, 'single_agent', False),
            row(self.new_york, 'three_agent', True, 0.01),
            row(self.new_york, 'three_agent', True, 0.03),
            row(self.gander, 'single_agent', True, 0.02),
            row(self.gander, 'three_agent', False, 0.01),
        ]
        comparison = compare_runs(runs)
        self.assertEqual(comparison['observed_profile_count'], 2)
        self.assertEqual(comparison['matched_profile_counts']['task_success_fraction'], 2)
        self.assertEqual(comparison['profile_mean_three_agent_minus_single_agent']['task_success_fraction'], 0)
        self.assertEqual(comparison['matched_profile_counts']['mean_cost_usd'], 1)
        new_york = comparison['profiles']['new_york_santa_maria']
        self.assertEqual(new_york['three_agent']['attempts'], 2)
        self.assertAlmostEqual(new_york['three_agent']['cost_per_task_success_usd'], 0.02)
        self.assertIsNone(new_york['single_agent']['mean_cost_usd'])


class HoldoutEvaluationTests(unittest.TestCase):
    def test_holdout_metrics_are_computed_from_pinned_raw_evidence(self):
        case = 'gander_shanwick_p1'
        inputs, draws = [], {}
        for age in (0, 10):
            case_id = f'gander_shanwick__p1__steady__E1__age{age:02d}'
            origin_lon = -1.0 - age / 10
            truth_east = (1.0 - origin_lon) * ARC_KM_PER_DEGREE
            report_times = [10 - age, 15 - age, 20 - age]
            methods = {}
            for method, seeds in SEEDS.items():
                predictions = []
                for seed in seeds:
                    draw_key = f'{case_id}.{method}.{seed}'
                    center = truth_east + 2 + age / 5
                    if method == METHODS[0]:
                        points = [[center, 0]]
                    else:
                        points = [[center - 2, 0], [center + 2, 0]] * 16
                    draws[draw_key] = points
                    predictions.append({'seed': seed, 'draws_key': draw_key, 'draw_count': len(points),
                                        'center_east_north_km': [center, 0], 'radius80_km': 3})
                methods[method] = {'valid': True, 'predictions': predictions}
            inputs.append({
                'case': case, 'case_id': case_id, 'age_min': age, 'issue_min': 20, 'target_min': 30,
                'report_minutes': report_times, 'origin_lat_lon': [0, origin_lon],
                'reports': [{'minute': minute, 'lat_lon': [0, origin_lon]} for minute in report_times],
                'boundary_lat_deg': 0, 'boundary_lon_deg': 0, 'destination_sign': 1, 'methods': methods,
                'provenance': SOURCE_TYPE,
            })

        outcome = {case: {
            'case': case, 'flight_id': 'gander_shanwick__p1__steady__E1', 'issue_min': 20, 'target_min': 30,
            'truth_lat_lon': [0, 1], 'truth_signed_distance_km': ARC_KM_PER_DEGREE, 'provenance': SOURCE_TYPE,
        }}
        with TemporaryDirectory() as directory:
            path = Path(directory)
            hashes = {}
            for filename, payload in (('inputs.json', inputs), ('outcome.json', outcome), ('draws.json', draws)):
                data = json.dumps(payload, allow_nan=False).encode()
                (path / filename).write_bytes(data)
                hashes[filename] = sha256(data).hexdigest()
            manifest = {'sha256': hashes, 'schema_version': 1, 'provenance': SOURCE_TYPE,
                        'selected_cases': list(HOLDOUT_PROFILES), 'future_state_poisoning_passed': True}
            (path / 'manifest.json').write_text(json.dumps(manifest))
            key = reference_for(case, holdout=path)
            self.assertTrue(evaluate_output(key, key)['task_success'])
            self.assertAlmostEqual(key['flow_horizontal_error_change_km'], 2)
            for age, error, covered in (('age_0', 2, 1), ('age_10', 4, 0)):
                metrics = key[age]['methods'][METHODS[1]]
                self.assertAlmostEqual(metrics['absolute_signed_distance_error_km'], error)
                self.assertAlmostEqual(metrics['horizontal_error_km'], error)
                self.assertEqual(metrics['covered80'], covered)
                self.assertAlmostEqual(metrics['energy_score_km'], error - 1)
            (path / 'draws.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'checksum differs for draws.json'):
                reference_for(case, holdout=path)

        comparison = compare_runs([{'case': case, 'architecture': 'single_agent', 'evaluation': evaluate_output(key, key)}])
        self.assertEqual(comparison['profiles'][case]['profile_index'], 1)
        self.assertIn('held out from agent development', comparison['scope'])
        self.assertEqual(comparison['matched_profile_counts']['task_success_fraction'], 0)


if __name__ == '__main__':
    unittest.main()
