"""SUBSTANTIVE. Freeze mixed-panel inputs and the issue-only selection record."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import clearance_challenge as rendering
from . import clearance_decisions as decisions
from . import geometry_fresh_profiles as frozen_sources
from . import map_reading as records
from . import mixed_panel_profiles as profiles
from . import visual_frames_render as renderer


OUT = profiles.frozen.lab.ROOT / "outputs/forecast_pilot/atlantic_mixed_panel_routing_v1"
WINDS = profiles.frozen.lab.WEATHERS
SELECTION = (
    "Within each boundary, retain profiles with at least one strictly negative clearance and one positive "
    "clearance in the eight-candidate menu. Require that all eight closed regions are wholly in the fixed "
    "camera. Order eligible profiles by the minimum absolute signed clearance in native renderer pixels, "
    "breaking ties by case ID. Select the two nearest and two farthest profiles from that order per boundary. "
    "The Bluebird prefix integrator stops at issue. No realized target states or panel scores are computed."
)


def exact_geometry(cases):
    entries = decisions.signed_clearance(cases)
    for entry in entries:
        wind = entry["frame_id"].split("_", 1)[0]
        case = cases[wind]
        candidate, = (row for row in case["regions"] if row["region_id"] == entry["candidate_id"])
        x, y = candidate["center_east_km"], candidate["center_north_km"]
        a, b = candidate["east_radius_km"], candidate["radius_km"]
        left, right, bottom, top = case["camera_km"]
        visible = left < x - a < x + a < right and bottom < y - b < y + b < top
        scale = rendering.horizontal_scale(case["camera_km"])
        pixels = entry["signed_clearance_km"] * scale
        intersects = entry["signed_clearance_km"] <= 0
        if visible and intersects != rendering.independently_intersects(candidate, case["boundary_east_km"], case["camera_km"]):
            raise ValueError("Signed clearance and the ellipse equation gave different intersection labels")
        entry.update(visible=visible, pixels_per_km=scale, signed_clearance_px=pixels,
                     band=rendering.clearance_band(pixels), geometry_intersects=intersects)
    if len(entries) != 8 or len({entry["candidate_id"] for entry in entries}) != 8:
        raise ValueError("A mixed panel requires eight distinct candidates")
    return entries


def grid_row(case_id, cases):
    exact = exact_geometry(cases)
    return {
        "case_id": case_id, "boundary_id": profiles.GRID[case_id].boundary,
        "eligible": (all(row["visible"] for row in exact)
                     and any(row["signed_clearance_km"] < 0 for row in exact)
                     and any(row["signed_clearance_km"] > 0 for row in exact)),
        "min_absolute_clearance_px": min(abs(row["signed_clearance_px"]) for row in exact),
        "candidate_geometry": exact,
    }


def select(rows):
    chosen = []
    for site in profiles.SITES:
        ranked = sorted((row for row in rows if row["boundary_id"] == site and row["eligible"]),
                        key=lambda row: (row["min_absolute_clearance_px"], row["case_id"]))
        if len(ranked) < 4:
            raise ValueError(f"The declared grid yielded only {len(ranked)} eligible profiles at {site}")
        chosen.extend(row["case_id"] for row in (*ranked[:2], *ranked[-2:]))
    return chosen


def _public(case_id):
    lab = profiles.stage_two()
    cases = {wind: lab.public_geometry(case_id, wind) for wind in WINDS}
    return case_id, cases


def _register(out):
    return {
        "initial_grid": profiles.specification(), "rule": SELECTION,
        "native_ambiguity_px": rendering.AMBIGUOUS_PX, "sites": list(profiles.SITES),
        "renderer_sha256": records.digest(Path(renderer.__file__)),
        "profile_source_sha256": records.digest(Path(profiles.__file__)),
        "selection_source_sha256": records.digest(Path(__file__)),
    }


def prepare_inputs(out, workers):
    registration = _register(out)
    if registration["renderer_sha256"] != frozen_sources.APPROVED_RENDERER_SHA256:
        raise ValueError("The approved dark renderer changed")
    records.commit(out / "grid_registration.json", registration)
    if not (out / "input_manifest.json").is_file():
        lab = profiles.stage_two()
        # Load and validate the archived FLOW model once. Concurrent first
        # calls can interleave the model's global random initialization.
        lab.lab._frozen_model()
        lab.lab._observed_offsets()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            cases = dict(pool.map(_public, profiles.GRID))
        rows = [grid_row(case_id, public) for case_id, public in cases.items()]
        chosen = select(rows)
        records.commit(out / "grid_issue_geometry.json", {"rows": rows, "selected_case_ids": chosen})
        assets = {}
        for case_id in chosen:
            folder = out / "inputs" / case_id
            public = cases[case_id]
            records.commit(folder / "geometry.json", public)
            records.commit(folder / "menu.json", lab.menu(case_id))
            records.commit(folder / "clearance.json", exact_geometry(public))
            for wind in WINDS:
                for frame in public[wind]["frames"]:
                    path = folder / f"{frame['frame_id']}.png"
                    if not path.is_file():
                        renderer.render_frame(public[wind], frame["frame_id"], path)
            assets[case_id] = inspect_assets(out, case_id)
            print(f"{case_id}: eight-candidate issue evidence frozen", flush=True)
        manifest = {"grid_sha256": records.digest(out / "grid_issue_geometry.json"),
                    "profile_order": chosen, "profiles": assets}
        records.commit(out / "input_manifest.json", manifest)
    return verify_inputs(out)


def inspect_assets(out, case_id):
    folder = out / "inputs" / case_id
    assets = [folder / name for name in ("geometry.json", "menu.json", "clearance.json")]
    cases, menu, exact = (records.read(path) for path in assets)
    if (exact != exact_geometry(cases) or menu != profiles.stage_two().menu(case_id)
            or {row["candidate_id"] for row in menu["candidates"]} != {row["candidate_id"] for row in exact}):
        raise ValueError(f"Input geometry or menu does not match the declared profile {case_id}")
    frames = [folder / f"{frame['frame_id']}.png" for wind in WINDS for frame in cases[wind]["frames"]]
    return {"image_files": [str(path.relative_to(out)) for path in frames],
            "hashes": {str(path.relative_to(out)): records.digest(path) for path in [*assets, *frames]}}


def verify_inputs(out):
    if records.read(out / "grid_registration.json") != _register(out):
        raise ValueError("Issue-only grid registration changed")
    grid_path = out / "grid_issue_geometry.json"
    grid = records.read(grid_path)
    if [row["case_id"] for row in grid["rows"]] != list(profiles.GRID):
        raise ValueError("The issue-only grid has missing or reordered profiles")
    chosen = select(grid["rows"])
    if grid["selected_case_ids"] != chosen:
        raise ValueError("Chosen IDs do not follow the issue-geometry rule")
    assets = {case_id: inspect_assets(out, case_id) for case_id in chosen}
    grid_index = {row["case_id"]: row for row in grid["rows"]}
    for case_id in chosen:
        public = records.read(out / "inputs" / case_id / "geometry.json")
        if grid_row(case_id, public) != grid_index[case_id]:
            raise ValueError(f"Selected case {case_id} differs from its grid record")
    expected = {"grid_sha256": records.digest(grid_path), "profile_order": chosen, "profiles": assets}
    if records.read(out / "input_manifest.json") != expected:
        raise ValueError("The frozen issue-input files changed")
    return expected


if __name__ == "__main__":
    prepare_inputs(OUT, workers=4)
