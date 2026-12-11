"""SUBSTANTIVE. Audit the broadcast-velocity comparator against actual report timing."""
import json
from pathlib import Path

import numpy as np

from benchmark_sfo_flow_tiny import OUT, SOURCE


def main():
    with np.load(SOURCE) as data:
        test = data['split'].astype(str) == 'test'
        origin = data['history_xyz_m'][test, -1, :2].astype('d')
        speed = data['history_speed_mps'][test, -1].astype('d')
        course = np.deg2rad(data['history_track_deg'][test, -1].astype('d'))
        velocity = np.column_stack((speed * np.sin(course), speed * np.cos(course)))
        elapsed = data['future_t_s'][test].astype('d')
        target = data['future_xyz_m'][test, :, :2].astype('d')
        dates = data['source_utc_date'][test].astype(str)
        duration = elapsed[:, -1]
    assert np.all(np.diff(elapsed, axis=1) > 0) and np.all(elapsed[:, 0] > 0)
    forecast = origin[:, None, :] + elapsed[:, :, None] * velocity[:, None, :]
    errors = np.linalg.norm(forecast - target, axis=-1)

    def metrics(mask):
        return dict(windows=int(mask.sum()), median_lead_s=float(np.median(duration[mask])),
                    average_displacement_m=float(errors[mask].mean()),
                    final_displacement_m=float(errors[mask, -1].mean()))

    all_windows = metrics(np.ones(len(duration), dtype=bool))
    original = json.loads((OUT / 'constant_velocity.json').read_text())
    for key in ('average_displacement_m', 'final_displacement_m'):
        assert abs(original[key] - all_windows[key]) < .01
    report = dict(all=all_windows, by_date={d: metrics(dates == d) for d in np.unique(dates)},
                  by_realized_lead_s={})
    for lo, hi in [(0, 90), (90, 120), (120, 150), (150, 180), (180, 300), (300, np.inf)]:
        mask = (duration >= lo) & (duration < hi)
        if mask.any():
            report['by_realized_lead_s'][f'[{lo},{hi})'] = metrics(mask)
    (OUT / 'constant_velocity_audit.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report['by_realized_lead_s'], indent=2))


if __name__ == '__main__':
    main()
