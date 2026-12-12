"""SUBSTANTIVE. Prepare issue-only evidence and release verified Bluebird outcomes."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

from . import budget_profiles as profiles
from . import clearance_challenge as rendering
from . import geometry_fresh_profiles as approvals
from . import map_reading as records
from . import mixed_panel_inputs as mixed
from . import visual_frames as replay
from . import visual_frames_render as renderer


OUT = profiles.frozen.lab.ROOT / "outputs/forecast_pilot/atlantic_weighting_v1"
WINDS = profiles.frozen.lab.WEATHERS
SELECTION = (
    "Retain all 24 registered profiles in grid order, without sorting or filtering by "
    "issue geometry or outcomes. Only the 0–1500 s prefix is integrated for preparation. "
    "Require all eight forecast ellipses to be wholly within the approved camera."
)
ARMS = ("single", "team", "selective")
BUDGETS = (2, 3, 4)
REGISTERED_PROFILE_COUNT = 24
# Distribution of eastbound aircraft per roster, checked independently for each boundary.
# At each boundary, keep eight balanced profiles and two of each imbalance. This tests
# population weighting when the correct eastbound mass is 1/4 or 3/4 rather than 1/2.
ROSTER_COUNTS_BY_EASTBOUND_AIRCRAFT = {1: 2, 2: 8, 3: 2}
CHOICE_SEAL_ROUND_COUNTS = (1, 2)
DEFAULT_PREPARATION_WORKERS = 4
MIN_PREPARATION_WORKERS = 1
PREPARATION_WORKER_STOP_EXCLUSIVE = 9


def registration():
    grid = profiles.specification()
    for field in ("start_distance_km", "speed_kt", "simulation_seed", "schedule_seed"):
        if len({row[field] for row in grid.values()}) != REGISTERED_PROFILE_COUNT:
            raise ValueError(f"The 24 profiles require distinct {field} values")
    for site in profiles.SITES:
        count = Counter(row["direction_order"].count("E") for row in grid.values() if row["boundary"] == site)
        if count != ROSTER_COUNTS_BY_EASTBOUND_AIRCRAFT:
            raise ValueError(f"The direction mix changed for {site}")
    renderer_sha256 = records.digest(Path(renderer.__file__))
    if renderer_sha256 != approvals.APPROVED_RENDERER_SHA256:
        raise ValueError("The approved dark renderer changed")
    return {
        "initial_grid": grid, "profile_order": list(grid), "rule": SELECTION,
        "sites": list(profiles.SITES), "clock": dict(profiles.frozen.lab.CLOCK),
        "frame_times_s": list(profiles.frozen.EVIDENCE_TIMES_S),
        "native_ambiguity_px": rendering.AMBIGUOUS_PX, "renderer_sha256": renderer_sha256,
        "profile_source_sha256": records.digest(Path(profiles.__file__)),
        "selection_source_sha256": records.digest(Path(__file__)),
        "stage_two_geometry_and_scorer_sha256": approvals.FROZEN_LAB_SHA256,
        "prefix_integrator_sha256": profiles.MIXED_PREFIX_SHA256,
        "rosters": {case_id: profile.aircraft() for case_id, profile in profiles.GRID.items()},
    }


def public_case(case_id):
    lab = profiles.stage_two(case_id)
    return case_id, {wind: lab.public_geometry(case_id, wind) for wind in WINDS}


def issue_row(case_id, cases):
    exact = mixed.exact_geometry(cases)
    if not all(row["visible"] for row in exact):
        raise ValueError(f"A forecast ellipse falls outside the approved camera for {case_id}")
    return {
        "case_id": case_id, "boundary_id": profiles.GRID[case_id].boundary,
        "eligible": True, "mixed_clearance_signs": (
            any(row["signed_clearance_km"] < 0 for row in exact)
            and any(row["signed_clearance_km"] > 0 for row in exact)
        ),
        "min_absolute_clearance_px": min(abs(row["signed_clearance_px"]) for row in exact),
        "candidate_geometry": exact,
    }


def inspect_assets(out, case_id):
    folder = out / "inputs" / case_id
    assets = [folder / name for name in ("geometry.json", "menu.json", "clearance.json")]
    cases, menu, exact = (records.read(path) for path in assets)
    if (set(cases) != set(WINDS) or exact != mixed.exact_geometry(cases)
            or menu != profiles.stage_two(case_id).menu(case_id)
            or {row["candidate_id"] for row in menu["candidates"]} != {row["candidate_id"] for row in exact}):
        raise ValueError(f"Issue geometry or menu differs from the declared profile {case_id}")
    frames = []
    roster = list(profiles.IDS)
    for wind in WINDS:
        case = cases[wind]
        canonical = replay.public_case(
            f"{case_id}_{wind}", profiles.GRID[case_id].boundary,
            profiles.frozen.lab.ISSUE_S, profiles.frozen.lab.TARGET_S, case["frames"], case["regions"],
        )
        if (case != canonical or [row["clock_s"] for row in case["frames"]] != list(profiles.frozen.EVIDENCE_TIMES_S)
                or any([a["aircraft_id"] for a in row["aircraft"]] != roster for row in case["frames"])
                or [row["region_id"] for row in case["regions"]] != [f"{name}_{wind}" for name in roster]):
            raise ValueError(f"Unexpected replay evidence for {case_id} ({wind})")
        for frame in case["frames"]:
            if frame["frame_id"] != f"{wind}_{frame['clock_s']}":
                raise ValueError(f"Unexpected frame ID for {case_id} ({wind})")
            frames.append(folder / f"{frame['frame_id']}.png")
    return {"image_files": [str(path.relative_to(out)) for path in frames],
            "hashes": {str(path.relative_to(out)): records.digest(path) for path in [*assets, *frames]}}


def verify_inputs(out):
    if records.read(out / "grid_registration.json") != registration():
        raise ValueError("The frozen grid or its sources changed")
    order = list(profiles.GRID)
    grid = out / "grid_issue_geometry.json"
    observed = records.read(grid)
    expected = {
        "rows": [issue_row(case_id, records.read(out / "inputs" / case_id / "geometry.json")) for case_id in order],
        "selected_case_ids": order,
    }
    if observed != expected:
        raise ValueError("Stored issue geometry differs from the registered grid")
    manifest = {"grid_sha256": records.digest(grid), "profile_order": order,
                "profiles": {case_id: inspect_assets(out, case_id) for case_id in order}}
    if records.read(out / "input_manifest.json") != manifest:
        raise ValueError("The frozen issue-input files changed")
    return manifest


def prepare_inputs(out, workers):
    records.commit(out / "grid_registration.json", registration())
    if (out / "input_manifest.json").is_file():
        return verify_inputs(out)
    # Initialize model and timestamps once before sharing the caches.
    profiles.frozen.lab._frozen_model()
    profiles.frozen.lab._observed_offsets()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        cases = dict(pool.map(public_case, profiles.GRID))
    order = list(profiles.GRID)
    rows = [issue_row(case_id, cases[case_id]) for case_id in order]
    grid = out / "grid_issue_geometry.json"
    records.commit(grid, {"rows": rows, "selected_case_ids": order})
    assets = {}
    for row in rows:
        case_id = row["case_id"]
        folder = out / "inputs" / case_id
        public = cases[case_id]
        records.commit(folder / "geometry.json", public)
        records.commit(folder / "menu.json", profiles.stage_two(case_id).menu(case_id))
        records.commit(folder / "clearance.json", row["candidate_geometry"])
        for wind in WINDS:
            for frame in public[wind]["frames"]:
                path = folder / f"{frame['frame_id']}.png"
                if not path.is_file():
                    renderer.render_frame(public[wind], frame["frame_id"], path)
        assets[case_id] = inspect_assets(out, case_id)
        print(f"{case_id}: eight-candidate issue evidence frozen", flush=True)
    records.commit(out / "input_manifest.json", {
        "grid_sha256": records.digest(grid), "profile_order": order, "profiles": assets,
    })
    return verify_inputs(out)


def _verify_choice_seal(out, digest, order):
    path = out / "frozen_choices.json"
    if not path.is_file() or records.digest(path) != digest:
        raise ValueError("The independently verified choice seal is required to release outcomes")
    sealed = records.read(path)
    rounds = sealed["rounds"]
    if type(rounds) is not int or rounds not in CHOICE_SEAL_ROUND_COUNTS:
        raise ValueError("The choice seal must declare one or two complete rounds")
    expected = set(product(order, BUDGETS, range(1, rounds + 1), ARMS))
    seen = []
    valid = {f"{name}_{wind}" for name, wind in product(profiles.IDS, WINDS)}
    for row in sealed["decisions"]:
        seen.append((row["case_id"], row["budget"], row["round"], row["arm"]))
        selection = row["selection"]
        if (not isinstance(selection, list) or len(selection) != row["budget"]
                or len(set(selection)) != len(selection) or set(selection) - valid):
            raise ValueError("A sealed selection violates its budget or candidate menu")
    if len(seen) != len(expected) or set(seen) != expected:
        raise ValueError("The choice seal does not cover every registered decision")


def release_outcomes(out, freeze_sha256, workers):
    order = verify_inputs(out)["profile_order"]
    _verify_choice_seal(out, freeze_sha256, order)
    profiles.frozen.lab._frozen_model()
    profiles.frozen.lab._observed_offsets()

    def evaluate(case_id):
        return profiles.stage_two(case_id).hidden_panel(case_id)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        panels = list(pool.map(evaluate, order))
    _verify_choice_seal(out, freeze_sha256, order)
    paths = {}
    for case_id, panel in zip(order, panels, strict=True):
        path = out / "unblinded_panels" / f"{case_id}.json"
        records.commit(path, panel)
        paths[str(path.relative_to(out))] = records.digest(path)
    receipt = {"choice_freeze_sha256": freeze_sha256, "profile_order": order, "panel_sha256": paths}
    records.commit(out / "outcome_manifest.json", receipt)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify", "outcomes"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, default=DEFAULT_PREPARATION_WORKERS,
                        choices=range(MIN_PREPARATION_WORKERS, PREPARATION_WORKER_STOP_EXCLUSIVE))
    parser.add_argument("--freeze-sha256")
    args = parser.parse_args()
    if args.action == "prepare":
        result = prepare_inputs(args.out, args.workers)
    elif args.action == "verify":
        result = verify_inputs(args.out)
    else:
        if not args.freeze_sha256:
            parser.error("outcomes requires --freeze-sha256 from the verified choice seal")
        result = release_outcomes(args.out, args.freeze_sha256, args.workers)
    print(f"{args.action}: {len(result['profile_order'])} profiles verified", flush=True)
