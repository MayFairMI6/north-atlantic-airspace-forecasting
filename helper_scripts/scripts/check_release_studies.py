"""PROCEDURAL. Run the Bay Area and Atlantic scenario checks using recorded scores and receipts."""

import json
from pathlib import Path
import sys

# Also support direct invocation by filename from outside the repository.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from score_wind_pairs import evaluate as score_wind_pairs
from score_diversion_reach import evaluate as score_diversion_reach, evaluate_single_outages
from forecast_agents.audit_prevailing_selection import OUTPUTS, audit as audit_prevailing
from audit_sfo_matched import DEFAULT_RESULTS, DEFAULT_SOURCE, audit as audit_matched
from audit_sfo_native_scores import archived_scores
from forecast_agents.check_weighting import verify as verify_weighting
from forecast_agents.audit_three_scenarios import BASE, audit as audit_triplets
from forecast_agents.mixed_panel_archive_check import recalculate as audit_pairs


def main():
    matched = audit_matched(DEFAULT_RESULTS, DEFAULT_SOURCE, scores_only=True)
    native, manifest, scores, _ = archived_scores()
    pairs = audit_pairs(BASE)
    triplets = audit_triplets()
    winds = audit_prevailing(OUTPUTS/'atlantic_prevailing_winds_v1', OUTPUTS/'atlantic_weighting_v1', numpy_intervals=True)
    summary = {
        'Wind from initialization: matched profiles and heading ranking flips': {
            'profiles': winds['matched_profiles'], 'flips': winds['heading_ranking_flips'],
            'team_minus_direction': winds['team_minus_direction'],
        },
        'Paired Bluebird wind information (four cells, mixtures and break-even)': score_wind_pairs()['overall'],
        'Bluebird diversion reachability': score_diversion_reach(),
        'Post-hoc single-airport outages': evaluate_single_outages(),
        'Fresh Bluebird profiles, first round mean loss in metres': verify_weighting(),
        'Bay Area matched 120-second endpoints': matched,
        'Bay Area native-time paths': {
            'held_out_windows': native['windows'],
            'mean_error_m': dict(zip(manifest['metric_column_order'], scores.mean(axis=0).tolist(), strict=True)),
        },
        'Atlantic two scenarios': {
            'profiles': len(pairs['profiles']),
            'mean_loss_m': {arm: float(loss * 1000) for arm, loss in pairs['mean_loss_km'].items()},
            'uniform_random_loss_m': float(pairs['mean_baseline_loss_km']['any_pair'] * 1000),
        },
        'Atlantic three scenarios': {
            'profiles': len(triplets['rows']),
            'mean_loss_m': {arm: values['loss_m'] for arm, values in triplets['summary'].items()},
            'uniform_random_loss_m': triplets['uniform_random_loss_m'],
            'archived_analyst_responses': triplets['receipts'],
        },
    }
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
