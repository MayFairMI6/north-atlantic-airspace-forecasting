"""SUBSTANTIVE. Hold out fresh profiles with the frozen Stage 2 geometry and scorer."""

import argparse
from dataclasses import asdict
from functools import lru_cache
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from . import visual_decisions_lab as frozen


FROZEN_LAB_SHA256 = "d0ad396328dc5d849db2f4e37d3370409aa1a950b53ef8dcb10355eb01ecb19a"
APPROVED_RENDERER_SHA256 = "1a40acd9c94454904351998347117868775021ee437da929f053ceb463737ddb"

# Fix both seeds and the initial conditions before calling the hidden scorer.
# Half-kilometre and half-knot increments stay inside the Stage 2 ranges and
# keep every distance and speed distinct from the whole-unit prior profiles.
_TRIALS = {
    "fresh_gander_01": frozen.Trial(frozen.GANDER, 398.5, 445.5, 3251, 21001),
    "fresh_gander_02": frozen.Trial(frozen.GANDER, 402.5, 448.5, 3253, 21011),
    "fresh_gander_03": frozen.Trial(frozen.GANDER, 407.5, 454.5, 3257, 21013),
    "fresh_gander_04": frozen.Trial(frozen.GANDER, 412.5, 462.5, 3259, 21017),
    "fresh_santa_maria_01": frozen.Trial(frozen.SANTA_MARIA, 399.5, 446.5, 3271, 21019),
    "fresh_santa_maria_02": frozen.Trial(frozen.SANTA_MARIA, 404.5, 450.5, 3299, 21023),
    "fresh_santa_maria_03": frozen.Trial(frozen.SANTA_MARIA, 408.5, 455.5, 3301, 21031),
    "fresh_santa_maria_04": frozen.Trial(frozen.SANTA_MARIA, 413.5, 464.5, 3307, 21059),
}
CASES = list(_TRIALS)


def preregistered_profiles():
    return {case_id: asdict(trial) for case_id, trial in _TRIALS.items()}


@lru_cache(maxsize=1)
def _stage_two():
    # Run the existing implementation against this registry in its own module
    # namespace. Existing Stage 2 callers retain their trial registry and cache.
    source = Path(frozen.__file__)
    if sha256(source.read_bytes()).hexdigest() != FROZEN_LAB_SHA256:
        raise ValueError("The frozen Stage 2 geometry and scorer changed")
    spec = spec_from_file_location(f"{__package__}._fresh_geometry_stage_two", source)
    isolated = module_from_spec(spec)
    spec.loader.exec_module(isolated)
    isolated.TRIALS = _TRIALS
    isolated._tracks = _tracks
    return isolated


@lru_cache(maxsize=len(CASES) * len(frozen.lab.WEATHERS) * 2)
def _tracks(case_id, wind, prefix_only):
    # The pinned Bluebird environment runs the original simulation. Only the
    # scenario registry and the subprocess entry point differ from Stage 2.
    mode = "prefix" if prefix_only else "full"
    with TemporaryDirectory() as directory:
        output = Path(directory) / "tracks.npz"
        child = subprocess.run(
            [str(frozen.benchmark._bluebird_python()), "-m", "forecast_agents.geometry_fresh_profiles",
             "--simulate-private", case_id, wind, mode, str(output)],
            cwd=frozen.lab.ROOT, capture_output=True, text=True, timeout=120, check=False,
        )
        if child.returncode:
            raise RuntimeError(f"Bluebird {mode} generation failed for {case_id} ({wind}): {child.stderr[-1800:]}")
        with np.load(output) as archive:
            clock, states = archive["time_s"], archive["states"]

    design = frozen.lab._protocol()
    stop = frozen.lab.ISSUE_S if prefix_only else frozen.lab.TARGET_S
    np.testing.assert_array_equal(clock, np.arange(0, stop + 1, design["clock"]["step_s"]))
    shape = (len(clock), len(design["aircraft"]), 3)
    if not prefix_only:
        shape = (len(frozen.lab.TURNS), *shape)
    if states.shape != shape or not np.isfinite(states).all():
        raise ValueError("Unexpected state dimensions or non-finite simulator output")
    clock.flags.writeable = states.flags.writeable = False
    return clock, states


def prepare(case_id, dest):
    """Write the issue-only geometry, candidate menu and six approved map frames."""
    from . import map_reading, visual_frames_render

    if map_reading.digest(Path(visual_frames_render.__file__)) != APPROVED_RENDERER_SHA256:
        raise ValueError("The approved Stage 2 renderer changed")
    stage_two = _stage_two()
    menu = stage_two.menu(case_id)
    geometry = {wind: stage_two.public_geometry(case_id, wind) for wind in frozen.lab.WEATHERS}
    dest = Path(dest)
    map_reading.commit(dest / "geometry.json", geometry)
    map_reading.commit(dest / "menu.json", menu)
    image_paths = [
        visual_frames_render.render_frame(case, frame["frame_id"], dest / f"{frame['frame_id']}.png")
        for case in geometry.values()
        for frame in case["frames"]
    ]
    return {"geometry": geometry, "menu": menu, "image_paths": image_paths}


def panel(case_id):
    """Release interactions through the frozen scorer after decisions are sealed."""
    return _stage_two().hidden_panel(case_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate-private", action="store_true", required=True)
    parser.add_argument("case_id", choices=CASES)
    parser.add_argument("wind", choices=frozen.lab.WEATHERS)
    parser.add_argument("mode", choices=("prefix", "full"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    _stage_two()._simulate(args.case_id, args.wind, args.output, args.mode == "prefix")
