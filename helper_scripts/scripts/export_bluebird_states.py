"""PROCEDURAL: export and check compact reproduction artifacts from original runs."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

source, destination = map(Path, sys.argv[1:])
sys.path.insert(0, str(source / 'scripts'))
from audit_bluebird_replay_variation import simulate

audit = json.loads((source / 'outputs/forecast_pilot/bluebird_variation_v1/audit.json').read_text())
states = {}
for case in audit['cases']:
    name, seed = case['requested_scenario'], case['seed']
    times, raw = simulate(name, seed)
    actual = hashlib.sha256(times.astype('<f8').tobytes() + raw.astype('<f8').tobytes()).hexdigest()
    assert actual == case['track_sha256'], (name, seed)
    states[f'{name}_{seed}'] = raw
np.savez_compressed(destination, time=times, **states)
print('Verified and saved', len(states), 'simulator trajectories.')
