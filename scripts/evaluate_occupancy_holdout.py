"""SUBSTANTIVE: evaluate frozen occupancy forecasts on disjoint terminal date blocks."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import torch

from audit_jfk_occupancy import HISTORY, POLICIES, evaluate
from forecast_jfk_3d import (
    HORIZONS, JFK_LAT, JFK_LON, PHASES, PRC, PRC_DAYS, ROOT, arrays, build_prc,
    digest, make_model, prepare, sample_flow, score,
)

PILOT = ROOT / 'outputs/forecast_pilot'
ORIGINAL = PILOT / 'jfk_3d_v1'


def cohort(dates, excluded, airport='KJFK', reference=(JFK_LAT, JFK_LON)):
    paths = [PRC / f'{date}_columns.parquet' for date in dates]
    source_days = {}
    data, coverage = build_prc(
        paths, test_only=True, excluded_flights=excluded, source_days=source_days,
        airport=airport, reference=reference, departure_only=airport != 'KJFK',
    )
    records = data['test']
    if not records:
        raise ValueError(f'No eligible windows for {airport}')
    windows, phase, ids, cutoff, origins = arrays(records)
    dates_found = np.array([source_days[flight] for flight in ids])
    if len(set(ids)) != len(ids) or set(ids) & excluded or set(dates_found) != set(dates):
        raise ValueError(f'Expected unique flights and all dates represented for {airport}')
    return dict(windows=windows, phase=phase, ids=ids, dates=dates_found, cutoff=cutoff, origins=origins), coverage


def train_reference(excluded):
    archive = json.loads((ORIGINAL / 'coverage.json').read_text())
    if digest(PRC / 'flight_list.csv') != archive['flight_list_sha256']:
        raise ValueError('Flight list changed')
    data, coverage = build_prc([PRC / f'{day}_columns.parquet' for day in PRC_DAYS])
    if coverage != archive['sources']:
        raise ValueError('Archive source or frozen cohort changed')
    excluded.update(row[2] for split in data.values() for row in split)
    windows, phase, *_ = arrays(data['train'])
    _, _, cv, truth = prepare(windows)
    rng = np.random.default_rng(41)
    return {label: rng.choice((truth - cv)[phase == label], size=20, replace=False) for label in PHASES}


def blocked_flights(blocks):
    """Conservatively exclude catalogued flights touching earlier analysis blocks."""
    exclude = set()
    with (PRC / 'flight_list.csv').open(newline='') as source:
        for row in csv.DictReader(source):
            days = {row['date'], row['actual_offblock_time'][:10], row['arrival_time'][:10]}
            if any(days.intersection(blocks.get(airport, ())) for airport in (row['adep'], row['ades'])):
                exclude.add(row['flight_id'])
    return exclude


def load_models():
    expected = json.loads((HISTORY / 'results.json').read_text())['checkpoint_sha256']
    models = {}
    for name in POLICIES:
        path = (ORIGINAL if name == 'recent' else HISTORY / name) / 'model.pt'
        if digest(path) != expected[name]:
            raise ValueError(f'Frozen checkpoint changed: {name}')
        model = make_model(torch.nn)
        model.load_state_dict(torch.load(path, weights_only=True))
        models[name] = model
    return models, {name: expected[name] for name in POLICIES}


def forecasts(data, models, residuals):
    windows = data['windows']
    _, _, cv, truth = prepare(windows)
    ensembles = {'cv_residual': cv[:, None] + np.stack([residuals[label] for label in data['phase']])}
    for name, policy in POLICIES.items():
        condition, _, reference, _ = prepare(windows, history_policy=policy)
        np.testing.assert_array_equal(cv, reference)
        ensembles[name] = sample_flow(models[name], condition, reference)
    return truth, cv, ensembles


def evaluate_block(data, models, residuals, output):
    truth, cv, ensembles = forecasts(data, models, residuals)
    point = {'cv': cv} | {name: paths.mean(axis=1) for name, paths in ensembles.items()}
    np.savez_compressed(output, truth=truth, cv=cv, **data, **ensembles)
    return dict(
        occupancy=evaluate(ensembles, truth, data['phase'], data['dates']),
        point=score(truth, data['phase'], data['ids'], pairs=[(name, 'cv') for name in ensembles], **point),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--protocol', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.protocol.read_text())
    validation_dates = plan['jfk_validation_dates']
    test_dates = plan['jfk_test_dates']
    heathrow_dates = plan['heathrow_test_dates']
    blocks = plan['previously_used_dates']
    if (min(validation_dates) <= max(blocks['KJFK']) or min(test_dates) <= max(validation_dates)
            or min(heathrow_dates) <= max(blocks['EGLL'])):
        raise ValueError('Expected fresh chronological date blocks')
    torch.set_num_threads(2)
    excluded = blocked_flights({'KJFK': blocks['KJFK']})
    residuals = train_reference(excluded)
    models, checkpoints = load_models()
    args.out.mkdir(parents=True, exist_ok=True)
    validation, validation_cov = cohort(validation_dates, excluded)
    excluded.update(validation['ids'])
    test, test_cov = cohort(test_dates, excluded)
    excluded.update(test['ids'])
    # Hold the transfer cohort disjoint from the JFK cohorts even though it
    # uses the same source dates. A transatlantic flight can touch both airports.
    excluded.update(blocked_flights({'EGLL': blocks['EGLL']}))
    heathrow, heathrow_cov = cohort(heathrow_dates, excluded, 'EGLL', plan['heathrow_reference_deg'])
    for name, data in (('JFK validation', validation), ('JFK holdout', test), ('Heathrow holdout', heathrow)):
        print(name, len(data['ids']), dict(zip(*np.unique(data['phase'], return_counts=True))), flush=True)
    # Keep the calibration block unscored until the calibration decision. Record its provenance now.
    np.savez_compressed(args.out / 'jfk_validation_inputs.npz', **validation)
    result = dict(
        anchor='https://arxiv.org/abs/2609.16528', protocol_sha256=digest(args.protocol),
        status='untouched in located records for each airport; single frozen training seed',
        horizon_seconds=HORIZONS.tolist(), checkpoint_sha256=checkpoints, primary_grid_m=100,
        validation_coverage=validation_cov,
        jfk=dict(coverage=test_cov, **evaluate_block(test, models, residuals, args.out / 'jfk_predictions.npz')),
        heathrow=dict(coverage=heathrow_cov, **evaluate_block(heathrow, models, residuals, args.out / 'heathrow_predictions.npz')),
    )
    (args.out / 'results.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
