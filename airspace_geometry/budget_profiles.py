"""SUBSTANTIVE. Register fresh Bluebird rosters and preserve the matched Stage 2 simulation."""

import argparse
from dataclasses import asdict, dataclass
from functools import lru_cache
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np

from . import geometry_fresh_profiles as approvals
from . import mixed_panel_profiles as mixed
from . import visual_decisions_lab as frozen


SITES = (frozen.GANDER, frozen.SANTA_MARIA)
MIXED_PREFIX_SHA256 = "7f2e8ff82b2842dadacbad3792449fae92b90dd097ed1f3a3f796e78554185dd"
IDS = ("A1", "A2", "A3", "A4")
LEVELS = (350, 360, 370, 380)
LATITUDE_OFFSETS_DEG = (-0.65, -0.23, 0.23, 0.65)
EASTBOUND_BEARING_DEG = 90
WESTBOUND_BEARING_DEG = 270
TRACK_MODES_PER_CASE_AND_WIND = 2  # Issue prefix and full maneuver paths.
BLUEBIRD_TIMEOUT_S = 120
BLUEBIRD_ERROR_TAIL_CHARS = 1800
TRACK_STATE_FIELDS = 3  # Latitude, longitude and flight level.


@dataclass(frozen=True)
class Profile:
    boundary: str
    start_distance_km: float
    speed_kt: float
    simulation_seed: int
    schedule_seed: int
    direction_order: str
    level_rotation: int

    def aircraft(self):
        levels = LEVELS[self.level_rotation:] + LEVELS[:self.level_rotation]
        return [
            {"id": name, "latitude_offset_deg": shift,
             "bearing_deg": EASTBOUND_BEARING_DEG if direction == "E" else WESTBOUND_BEARING_DEG,
             "flight_level": level}
            for name, shift, direction, level in zip(
                IDS, LATITUDE_OFFSETS_DEG, self.direction_order, levels, strict=True
            )
        ]


# Freeze all 24 profiles before any track runs. Distance and speed stay
# in the fixed-clock mixed-panel regime. In each site, the eight balanced
# and four asymmetric rosters vary which physical lane has each heading.
# Vary speed, start distance, direction roster and simulator seeds before observing errors.
# Counterbalancing which aircraft flies east reduces confounding with its altitude assignment.
GRID = {
    "budget_gander_01": Profile(SITES[0], 417.14, 443.28, 5101, 31201, "EEWW", 0),
    "budget_gander_02": Profile(SITES[0], 419.88, 444.37, 5107, 31207, "EWEW", 1),
    "budget_gander_03": Profile(SITES[0], 418.92, 445.16, 5113, 31213, "EWWE", 2),
    "budget_gander_04": Profile(SITES[0], 425.42, 446.34, 5119, 31219, "WEEW", 3),
    "budget_gander_05": Profile(SITES[0], 422.76, 447.18, 5147, 31223, "WEWE", 0),
    "budget_gander_06": Profile(SITES[0], 428.06, 448.44, 5153, 31231, "WWEE", 1),
    "budget_gander_07": Profile(SITES[0], 424.59, 449.36, 5167, 31237, "EWEW", 2),
    "budget_gander_08": Profile(SITES[0], 430.63, 450.28, 5171, 31247, "WEWE", 3),
    "budget_gander_09": Profile(SITES[0], 428.35, 451.43, 5179, 31249, "WEWW", 0),
    "budget_gander_10": Profile(SITES[0], 433.32, 452.47, 5189, 31253, "WWWE", 1),
    "budget_gander_11": Profile(SITES[0], 430.17, 453.32, 5197, 31259, "EWEE", 2),
    "budget_gander_12": Profile(SITES[0], 435.21, 454.31, 5209, 31267, "EEEW", 3),
    "budget_santa_maria_01": Profile(SITES[1], 417.74, 443.62, 5227, 31271, "WWEE", 1),
    "budget_santa_maria_02": Profile(SITES[1], 420.23, 444.67, 5231, 31277, "WEWE", 2),
    "budget_santa_maria_03": Profile(SITES[1], 419.04, 445.52, 5233, 31283, "WEEW", 3),
    "budget_santa_maria_04": Profile(SITES[1], 426.36, 446.63, 5237, 31297, "EWWE", 0),
    "budget_santa_maria_05": Profile(SITES[1], 423.25, 447.58, 5261, 31307, "EWEW", 1),
    "budget_santa_maria_06": Profile(SITES[1], 428.79, 448.66, 5273, 31319, "EEWW", 2),
    "budget_santa_maria_07": Profile(SITES[1], 425.31, 449.71, 5279, 31321, "EWWE", 3),
    "budget_santa_maria_08": Profile(SITES[1], 431.12, 450.62, 5281, 31327, "WEEW", 0),
    "budget_santa_maria_09": Profile(SITES[1], 428.83, 451.72, 5297, 31333, "EWWW", 1),
    "budget_santa_maria_10": Profile(SITES[1], 433.84, 452.68, 5303, 31337, "WWEW", 2),
    "budget_santa_maria_11": Profile(SITES[1], 430.75, 453.64, 5309, 31357, "WEEE", 3),
    "budget_santa_maria_12": Profile(SITES[1], 435.69, 454.72, 5323, 31379, "EEWE", 0),
}


def specification():
    return {case_id: asdict(profile) for case_id, profile in GRID.items()}


def _isolated(source_module, checksum, name):
    source = Path(source_module.__file__)
    if sha256(source.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"The frozen source changed: {source.name}")
    spec = spec_from_file_location(f"{__package__}.{name}", source)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _protocol(case_id):
    return {**frozen.lab._protocol(), "aircraft": GRID[case_id].aircraft()}


@lru_cache(maxsize=len(GRID))
def stage_two(case_id):
    # The frozen implementation asks for the roster without a case ID. Bind
    # each profile in its own namespace so concurrent runs share only the
    # frozen model and timestamp cache, never a mutable roster.
    lab = _isolated(frozen, approvals.FROZEN_LAB_SHA256, "_budget_stage_two")
    lab.lab = SimpleNamespace(**{**vars(frozen.lab), "_protocol": lambda: _protocol(case_id)})
    lab.TRIALS = {case_id: GRID[case_id]}
    lab._tracks = tracks
    return lab


@lru_cache(maxsize=len(GRID) * len(frozen.lab.WEATHERS) * TRACK_MODES_PER_CASE_AND_WIND)
def tracks(case_id, wind, prefix_only):
    mode = "prefix" if prefix_only else "full"
    with TemporaryDirectory() as directory:
        output = Path(directory) / "tracks.npz"
        result = subprocess.run(
            [str(frozen.benchmark._bluebird_python()), "-m", "forecast_agents.budget_profiles",
             case_id, wind, mode, str(output)],
            cwd=frozen.lab.ROOT, capture_output=True, text=True, timeout=BLUEBIRD_TIMEOUT_S, check=False,
        )
        if result.returncode:
            raise RuntimeError(
                f"Bluebird {mode} failed for {case_id} ({wind}): {result.stderr[-BLUEBIRD_ERROR_TAIL_CHARS:]}"
            )
        with np.load(output) as archive:
            clock, states = archive["time_s"], archive["states"]
    design = _protocol(case_id)
    step = design["clock"]["step_s"]
    stop = frozen.lab.ISSUE_S if prefix_only else frozen.lab.TARGET_S
    np.testing.assert_array_equal(clock, np.arange(0, stop + 1, step))
    shape = (len(clock), len(design["aircraft"]), TRACK_STATE_FIELDS)
    if not prefix_only:
        shape = (len(frozen.lab.TURNS), *shape)
    if states.shape != shape or not np.isfinite(states).all():
        raise ValueError(f"Unexpected Bluebird positions for {case_id} ({wind})")
    if not prefix_only:
        prefix_clock, prefix = tracks(case_id, wind, True)
        np.testing.assert_array_equal(clock[:len(prefix_clock)], prefix_clock)
        for maneuver in states:
            np.testing.assert_array_equal(maneuver[:len(prefix_clock)], prefix)
    clock.flags.writeable = states.flags.writeable = False
    return clock, states


def simulate_prefix(case_id, wind, output):
    # Reuse the verified issue-only integrator. It ends at 1500 s and is
    # independent of the full maneuver path used after choice sealing.
    runner = _isolated(mixed, MIXED_PREFIX_SHA256, "_budget_prefix_runner")
    runner.GRID = GRID
    runner.frozen = stage_two(case_id)
    runner.simulate_prefix(case_id, wind, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_id", choices=GRID)
    parser.add_argument("wind", choices=frozen.lab.WEATHERS)
    parser.add_argument("mode", choices=("prefix", "full"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.mode == "prefix":
        simulate_prefix(args.case_id, args.wind, args.output)
    else:
        stage_two(args.case_id)._simulate(args.case_id, args.wind, args.output, False)
