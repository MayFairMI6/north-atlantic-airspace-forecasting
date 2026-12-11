"""SUBSTANTIVE. Declare fresh paired profiles for the signed-clearance study."""

import argparse
from dataclasses import asdict
from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from . import geometry_fresh_profiles as previous
from . import visual_decisions_lab as frozen
from . import map_reading as records


# Quarter-unit conditions within the earlier Stage 2 range. Seeds and
# conditions are assigned independently of geometry labels and outcomes.
TRIALS = {
    "clearance_gander_01": frozen.Trial(frozen.GANDER, 398.25, 444.25, 3511, 22109),
    "clearance_gander_02": frozen.Trial(frozen.GANDER, 401.25, 447.25, 3517, 22111),
    "clearance_gander_03": frozen.Trial(frozen.GANDER, 404.25, 450.25, 3527, 22123),
    "clearance_gander_04": frozen.Trial(frozen.GANDER, 408.25, 455.25, 3529, 22129),
    "clearance_gander_05": frozen.Trial(frozen.GANDER, 411.25, 459.25, 3533, 22133),
    "clearance_gander_06": frozen.Trial(frozen.GANDER, 413.25, 464.25, 3539, 22147),
    "clearance_santa_maria_01": frozen.Trial(frozen.SANTA_MARIA, 399.75, 444.75, 3541, 22153),
    "clearance_santa_maria_02": frozen.Trial(frozen.SANTA_MARIA, 402.75, 448.75, 3547, 22157),
    "clearance_santa_maria_03": frozen.Trial(frozen.SANTA_MARIA, 405.75, 451.75, 3557, 22159),
    "clearance_santa_maria_04": frozen.Trial(frozen.SANTA_MARIA, 409.75, 456.75, 3559, 22171),
    "clearance_santa_maria_05": frozen.Trial(frozen.SANTA_MARIA, 412.75, 460.75, 3571, 22189),
    "clearance_santa_maria_06": frozen.Trial(frozen.SANTA_MARIA, 413.75, 465.75, 3581, 22193),
}


def registered_profiles():
    return {case_id: asdict(trial) for case_id, trial in TRIALS.items()}


@lru_cache(maxsize=1)
def stage_two():
    source = Path(frozen.__file__)
    if records.digest(source) != previous.FROZEN_LAB_SHA256:
        raise ValueError("The frozen Stage 2 geometry and scorer changed")
    spec = spec_from_file_location(f"{__package__}._clearance_decision_lab", source)
    lab = module_from_spec(spec)
    spec.loader.exec_module(lab)
    lab.TRIALS = TRIALS
    lab._tracks = _tracks
    return lab


@lru_cache(maxsize=len(TRIALS) * len(frozen.lab.WEATHERS) * 2)
def _tracks(case_id, wind, prefix_only):
    # The simulator uses a pinned Bluebird environment. Before unblinding,
    # only the issue prefix leaves the private simulator subprocess.
    mode = "prefix" if prefix_only else "full"
    with TemporaryDirectory() as directory:
        output = Path(directory) / "tracks.npz"
        result = subprocess.run(
            [str(frozen.benchmark._bluebird_python()), "-m", __spec__.name,
             case_id, wind, mode, str(output)],
            cwd=frozen.lab.ROOT, capture_output=True, text=True, timeout=120, check=False,
        )
        if result.returncode:
            raise RuntimeError(f"Bluebird {mode} failed for {case_id} ({wind}): {result.stderr[-1800:]}")
        with np.load(output) as tracks:
            clock, states = tracks["time_s"], tracks["states"]
    design = frozen.lab._protocol()
    stop = frozen.lab.ISSUE_S if prefix_only else frozen.lab.TARGET_S
    np.testing.assert_array_equal(clock, np.arange(0, stop + 1, design["clock"]["step_s"]))
    shape = (len(clock), len(design["aircraft"]), 3)
    if not prefix_only:
        shape = (len(frozen.lab.TURNS), *shape)
    if states.shape != shape or not np.isfinite(states).all():
        raise ValueError("Unexpected Bluebird shape or non-finite state")
    clock.flags.writeable = states.flags.writeable = False
    return clock, states


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_id", choices=TRIALS)
    parser.add_argument("wind", choices=frozen.lab.WEATHERS)
    parser.add_argument("mode", choices=("prefix", "full"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage_two()._simulate(args.case_id, args.wind, args.output, args.mode == "prefix")
