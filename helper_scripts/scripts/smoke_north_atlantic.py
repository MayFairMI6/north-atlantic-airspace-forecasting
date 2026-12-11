"""PROCEDURAL. Run one small, offline transfer evaluation on the bundled data."""
from pathlib import Path
import json
import numpy as np
from run_oceanic_transfer import align_to_heading, empirical, prepare_relative, residual_archive
from run_oceanic_report_forecasts import errors

PILOT = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot"

def subset(path, count):
    data = prepare_relative(path, False)
    return align_to_heading({key: value[:count] for key, value in data.items()})

def main():
    source = subset(PILOT / "nat_boundaries_v1/development_positions.npz", 16)
    target = subset(PILOT / "oceanic_confirmation_2025/target_positions.npz", 4)
    draws = empirical(target, residual_archive(source))
    point, energy = errors(draws, target["truth"])
    if draws.shape != (4, 32, 2) or not np.isfinite([point, energy]).all():
        raise ValueError("Smoke evaluation failed")
    print(json.dumps({"source_windows":16,"target_windows":4,"draws_per_window":32,
                      "mean_point_error_km":float(point.mean()/1000),
                      "mean_energy_score_km":float(energy.mean()/1000)},indent=2))

if __name__ == "__main__":
    main()
