"""PROCEDURAL. Run one small, offline transfer evaluation on the bundled data."""
from pathlib import Path
import json
import numpy as np
from run_oceanic_transfer import align_to_heading, empirical, prepare_relative, residual_archive
from run_oceanic_report_forecasts import errors


# Small fixed cohort for the offline installation check.
SMOKE_SOURCE_WINDOWS = 16
SMOKE_TARGET_WINDOWS = 4
RESIDUAL_DRAWS = 32
HORIZONTAL_COORDINATES = 2
METRES_PER_KILOMETRE = 1000

PILOT = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot"

def subset(path, count):
    data = prepare_relative(path, False)
    return align_to_heading({key: value[:count] for key, value in data.items()})

def main():
    source = subset(PILOT / "nat_boundaries_v1/development_positions.npz", SMOKE_SOURCE_WINDOWS)
    target = subset(PILOT / "oceanic_confirmation_2025/target_positions.npz", SMOKE_TARGET_WINDOWS)
    draws = empirical(target, residual_archive(source))
    point, energy = errors(draws, target["truth"])
    if draws.shape != (SMOKE_TARGET_WINDOWS, RESIDUAL_DRAWS, HORIZONTAL_COORDINATES) or not np.isfinite([point, energy]).all():
        raise ValueError("Smoke evaluation failed")
    print(json.dumps({"source_windows":SMOKE_SOURCE_WINDOWS,"target_windows":SMOKE_TARGET_WINDOWS,"draws_per_window":RESIDUAL_DRAWS,
                      "mean_point_error_km":float(point.mean()/METRES_PER_KILOMETRE),
                      "mean_energy_score_km":float(energy.mean()/METRES_PER_KILOMETRE)},indent=2))

if __name__ == "__main__":
    main()
