"""PROCEDURAL: export and check compact reproduction artifacts from original runs."""

import json
import sys
from pathlib import Path

import numpy as np
import torch

source = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(source / 'scripts'))
from evaluate_occupancy_holdout import blocked_flights, cohort, load_models
from evaluate_occupancy_prediction_regions import fit_block, summarize
from fit_occupancy_spread import BASE, generate
from forecast_jfk_3d import PRC, PRC_DAYS, arrays, build_prc, digest

torch.set_num_threads(2)
validation = BASE / 'jfk_validation_inputs.npz'
base = json.loads((BASE / 'protocol.json').read_text())
archive = source / 'outputs/forecast_pilot'
region = archive / 'occupancy_regions_v1'
plan = json.loads((region / 'protocol.json').read_text())
fits = json.loads((region / 'fit.json').read_text())
archived_sept = json.loads((region / 'test_results.json').read_text())
checkpoint = load_models()[0]['recent']

def save(name, **data):
    path = target / name
    np.savez_compressed(path, **data)
    print('Wrote', path, flush=True)

def identity(rows_by_split):
    return {row[2] for rows in rows_by_split.values() for row in rows}

with np.load(validation, allow_pickle=False) as data:
    raw, cv, truth = generate(data, checkpoint)
    actual_fit = fit_block(raw.mean(axis=1), cv, truth, data['phase'], plan['target'])
    assert actual_fit == fits['jfk']
    save('jfk_calibration_replayed.npz', raw=raw, cv=cv, truth=truth, phase=data['phase'],
         dates=data['dates'], ids=data['ids'])

reference = json.loads((archive / 'jfk_3d_v1/coverage.json').read_text())
assert digest(PRC / 'flight_list.csv') == reference['flight_list_sha256']
source_days = {}
records, coverage = build_prc([PRC / f'{date}_columns.parquet' for date in PRC_DAYS], source_days=source_days)
assert coverage == reference['sources']
later_dates = json.loads((archive / 'jfk_hybrid_v1/protocol.json').read_text())['fresh_dates']
later, later_coverage = build_prc([PRC / f'{date}_columns.parquet' for date in later_dates],
                                  source_days=source_days, excluded_flights=identity(records), test_only=True)
assert later_coverage == json.loads((archive / 'jfk_hybrid_v1/results.json').read_text())['fresh_coverage']
for name, rows in (('train', records['train']), ('validation', records['validation']),
                   ('original', records['test']), ('later', later['test'])):
    windows, phase, ids, cutoff, _ = arrays(rows)
    save(f'terminal_{name}_windows.npz', windows=windows, phase=phase, ids=ids, cutoff=cutoff,
         dates=np.array([source_days[flight] for flight in ids]))

earlier = json.loads((archive / 'occupancy_spread_v1/protocol.json').read_text())['confirmation_dates']
excluded = blocked_flights(dict(
    KJFK=[*base['previously_used_dates']['KJFK'], *base['jfk_validation_dates'], *base['jfk_test_dates'], *earlier],
    EGLL=[*base['previously_used_dates']['EGLL'], *base['heathrow_test_dates'], *earlier],
))
for name in ('jfk_validation_inputs', 'jfk_predictions', 'heathrow_predictions'):
    with np.load(BASE / f'{name}.npz', allow_pickle=False) as data:
        excluded.update(data['ids'])
excluded.update(identity(records))
for name, code, options in (
    ('jfk', 'KJFK', {}),
    ('heathrow', 'EGLL', {'reference': base['heathrow_reference_deg']}),
):
    data, coverage = cohort(plan['test_dates'], excluded, code, **options)
    assert coverage == archived_sept['airports'][name]['source_coverage']
    excluded.update(data['ids'])
    raw, cv, truth = generate(data, checkpoint)
    results = summarize(raw, cv, truth, data['phase'], data['dates'],
                        fits['jfk'], fits['heathrow'] if name == 'heathrow' else None)
    assert results == archived_sept['airports'][name]['phases']
    save(f'september_{name}_replayed.npz', raw=raw, cv=cv, truth=truth, **data)
