"""SUBSTANTIVE. Across-fit variation of the two Atlantic flow forecasts in Table 1."""
from pathlib import Path

import numpy as np


def summarize():
    path = Path(__file__).resolve().parents[1] / 'outputs/forecast_pilot/oceanic_center_factorial_v1/forecasts.npz'
    with np.load(path) as archive:
        truth = archive['target_truth_heading_m']
        for center in ['two', 'three']:
            errors = []
            for draw in archive[center + '_flow_target_m']:
                # Each fit has 32 endpoint draws per forecast. Score a whole fit
                # before measuring variation across the three fixed seeds.
                point = np.linalg.norm(draw.mean(axis=1) - truth, axis=-1).mean()
                target = np.linalg.norm(draw - truth[:, None], axis=-1).mean()
                spread = np.linalg.norm(draw[:, :, None] - draw[:, None, :], axis=-1).mean()
                errors.append([point, target - spread / 2])
            sd = np.std(errors, axis=0, ddof=1) / 1000
            print(f'{center} reports, sample SD in km: point {sd[0]:.3f}, energy {sd[1]:.3f}')


if __name__ == '__main__':
    summarize()
