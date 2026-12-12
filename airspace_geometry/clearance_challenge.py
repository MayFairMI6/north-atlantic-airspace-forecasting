"""SUBSTANTIVE. Freeze simulated issue-time forecast regions for a map-reading challenge."""

from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from . import map_reading as records
from . import scenario_lab as source
from . import visual_frames as frames
from . import visual_frames_render as renderer
from .geometry_fresh_profiles import APPROVED_RENDERER_SHA256


OUT = source.ROOT / "outputs/forecast_pilot/astra_clearance_challenge_v1"
ARCHIVE = source.OUTPUT / "states.npz"
FLOW = "source_heading_aligned_flow"
CADENCE_S = 60
HORIZON_S = 600
ISSUE_GRID_START_S = 840
ISSUE_GRID_STOP_EXCLUSIVE_S = 1881
ISSUE_GRID_STEP_S = 20
ISSUE_GRID = tuple(range(ISSUE_GRID_START_S, ISSUE_GRID_STOP_EXCLUSIVE_S, ISSUE_GRID_STEP_S))
METERS_PER_KM = 1000
BOUNDARY_EAST_KM = 0
CLEARANCE_REPORT_DECIMALS = 6
FIRST_REPORT_CADENCE_STEPS_BACK = 2
CALIBRATION_SEED = 17
GROUPS_PER_BOUNDARY = 2
SIDE_ROTATION_PERIOD = 2
CALLSIGN_HASH_BYTES = 3
CALLSIGN_MODULUS = 10000
BANDS = ("ambiguous", "near", "far")
SIDES = ("west", "east")
CLASSES = ("intersects", "separate")
MODELS = {"luna": ("gpt-6-luna", "low"), "astra": ("gpt-6.2-astra", "medium")}
ARMS = ("luna_map", "luna_clearance", "astra_map", "astra_clearance")
# Figure dimensions, axes fraction and stroke widths come from the pinned renderer.
FIGURE_WIDTH_IN, FIGURE_HEIGHT_IN, DPI = 13, 8.8, 132
AXES_WIDTH_FRACTION, AXES_HEIGHT_FRACTION = 0.891, 0.793
NATIVE_SIZE_PX = (1716, 1161)
POINTS_PER_INCH = 72
# Half the two stroke widths accounts for visible ink around the mathematical lines. One extra
# native pixel allows for rasterization; exact intersection still uses zero clearance.
RASTER_MARGIN_PX = 1
MERIDIAN_PT, OUTLINE_PT = 1.15, 1.35
AMBIGUOUS_PX = (MERIDIAN_PT + OUTLINE_PT) / 2 * DPI / POINTS_PER_INCH + RASTER_MARGIN_PX
NEAR_PX = 14
TARGET_PX = {"ambiguous": 2, "near": 8, "far": 55}


def horizontal_scale(camera):
    left, right, bottom, top = camera
    return min(FIGURE_WIDTH_IN * DPI * AXES_WIDTH_FRACTION / (right - left),
               FIGURE_HEIGHT_IN * DPI * AXES_HEIGHT_FRACTION / (top - bottom))


def signed_clearance(region, meridian):
    """Exact signed clearance in the six-decimal exported map coordinates, in km."""
    center, boundary, east_radius = (Decimal(str(x)) for x in
                                     (region["center_east_km"], meridian, region["east_radius_km"]))
    return float(abs(center - boundary) - east_radius)


def independently_intersects(region, meridian, camera):
    """Solve the ellipse equation at the meridian and check the visible segment."""
    east, north, a, b, line = (Decimal(str(x)) for x in
                              (region["center_east_km"], region["center_north_km"],
                               region["east_radius_km"], region["radius_km"], meridian))
    normalized_square = (line - east) ** 2 / a ** 2
    if normalized_square > 1 or not camera[0] <= meridian <= camera[1]:
        return False
    root = b * (1 - normalized_square).sqrt()
    y1, y2 = north - root, north + root
    return (camera[2] <= y1 <= camera[3]) or (camera[2] <= y2 <= camera[3])


def clearance_band(clearance_px):
    magnitude = abs(clearance_px)
    if magnitude <= AMBIGUOUS_PX:
        return "ambiguous"
    if magnitude <= NEAR_PX:
        return "near"
    return "far"


def _recommendations(fitted, clocks, states, issue_s, config):
    # The forecast function accepts only a truncated state array, then assembles
    # the three 60 s reports and transforms back from the heading-aligned basis.
    from score_oceanic_twin_cadence import forecast_from_states

    end = np.searchsorted(clocks, issue_s, side="right")
    settings = {**config, "clock": {**config["clock"], "cutoff_s": issue_s,
                                    "cadences_s": [CADENCE_S], "horizons_s": [HORIZON_S]}}
    rows, origins, _, basis, draws = forecast_from_states(settings, clocks[:end], states[:, :end], fitted)
    means_km = np.einsum("nij,nj->ni", basis, draws[FLOW][0].mean(axis=-2)) / METERS_PER_KM
    return rows, origins, means_km


def _visible_candidate(boundary, origin):
    x, y = frames.lat_lon_to_boundary_xy(frames.BOUNDARIES[boundary], origin[:2])
    left, right, bottom, top = frames.CAMERA_KM
    return left < x < right and bottom < y < top


def _options(archive, config, fitted, radii):
    clocks, states = archive["time_s"], archive["states_lat_lon_fl"]
    boundaries, roster = archive["boundary_id"], archive["aircraft"]
    options = {}
    scale = horizontal_scale(frames.CAMERA_KM)
    radius_km = float(radii[FLOW][0]) / METERS_PER_KM
    for issue_s in ISSUE_GRID:
        rows, origins, means = _recommendations(fitted, clocks, states, issue_s, config)
        for (run, aircraft, _, _), origin, center in zip(rows, origins, means, strict=True):
            boundary = str(boundaries[run])
            if not _visible_candidate(boundary, origin):
                continue
            region = frames.projected_region(boundary, FLOW, str(roster[aircraft]), origin[:2], center,
                                             radius_km, label=frames.METHOD_LABELS[FLOW])
            # Keep all marks inside the approved fixed camera, same as the renderer.
            x, y = region["center_east_km"], region["center_north_km"]
            a, b = region["east_radius_km"], region["radius_km"]
            left, right, bottom, top = frames.CAMERA_KM
            if not (left < x - a < x + a < right and bottom < y - b < y + b < top):
                continue
            side = frames.boundary_side(x)
            clearance = signed_clearance(region, BOUNDARY_EAST_KM)
            truth = "intersects" if clearance <= 0 else "separate"
            band = clearance_band(clearance * scale)
            if side == "on_boundary" or clearance == 0:
                # Constructed tangencies and centers on the line stay in software tests.
                continue
            options.setdefault((boundary, side, truth, band), []).append({
                "run": int(run), "aircraft_index": int(aircraft), "issue_s": issue_s,
                "band": band, "truth": truth, "center_side": side, "clearance_km": clearance,
                "clearance_px": clearance * scale, "region": region, "boundary_id": boundary,
                "report_origin_lat_lon": origin[:2].tolist(), "forecast_center_local_km": center.tolist(),
            })
    return options


def _select(options):
    """Find one row per stratum and no repeated archive run within a boundary."""
    strata = [(boundary, side, truth, band) for boundary in frames.BOUNDARIES
              for side in SIDES for truth in CLASSES for band in BANDS]
    ranked = {}
    for stratum in strata:
        by_run = {}
        order = sorted(options.get(stratum, []), key=lambda item: (
            abs(abs(item["clearance_px"]) - TARGET_PX[item["band"]]),
            item["issue_s"], item["run"], item["aircraft_index"],
        ))
        for item in order:
            by_run.setdefault(item["run"], item)
        if not by_run:
            raise ValueError(f"Missing bank stratum {stratum}")
        ranked[stratum] = by_run

    owner = {}
    chosen = {}

    def assign(stratum, seen):
        # An augmenting path moves an existing choice if its run is needed.
        for run, item in ranked[stratum].items():
            if run not in seen:
                seen.add(run)
                if run not in owner or assign(owner[run], seen):
                    chosen[stratum], owner[run] = item, stratum
                    return True
        return False

    for stratum in sorted(strata, key=lambda stratum: (len(ranked[stratum]), stratum)):
        if not assign(stratum, set()):
            raise ValueError(f"Could not find distinct archive runs for {stratum}")
    return chosen


def _groups(chosen):
    for index, boundary in enumerate(frames.BOUNDARIES):
        for group in range(GROUPS_PER_BOUNDARY):
            slots = [(boundary, SIDES[(group + band_index + class_index) % SIDE_ROTATION_PERIOD], truth, band)
                     for band_index, band in enumerate(BANDS) for class_index, truth in enumerate(CLASSES)]
            slots.sort(key=lambda slot: sha256(repr(("clearance-bank-v1", slot)).encode()).hexdigest())
            yield f"G{GROUPS_PER_BOUNDARY * index + group + 1:02d}", [chosen[item] for item in slots]


def _case(frame_id, picked, archive):
    run, index, issue_s = (picked[key] for key in ("run", "aircraft_index", "issue_s"))
    boundary = picked["boundary_id"]
    callsign = f"NAT{int.from_bytes(sha256(frame_id.encode()).digest()[:CALLSIGN_HASH_BYTES]) % CALLSIGN_MODULUS:04d}"
    initial = frames.projected_aircraft(boundary, callsign, picked["report_origin_lat_lon"])
    region = {**picked["region"], "aircraft_id": callsign}
    case = frames.public_case(frame_id, boundary, issue_s, issue_s + HORIZON_S,
                              [frames.frame(frame_id, issue_s, [initial])], [region], callsign)
    expected = picked["truth"] == "intersects"
    if (frames.intersects_boundary(region) != expected
            or independently_intersects(region, BOUNDARY_EAST_KM, case["camera_km"]) != expected):
        raise ValueError(f"Independent geometry checks disagree for {frame_id}")
    key = {name: value for name, value in picked.items() if name != "region"}
    key["reported_clearance_km"] = round(picked["clearance_km"], CLEARANCE_REPORT_DECIMALS)
    if (key["reported_clearance_km"] <= 0) != expected:
        raise ValueError(f"Reported clearance rounding changes {frame_id}")
    key["source"] = {
        "kind": "unchanged forecast from archived Bluebird simulated aircraft",
        "profile_index": int(archive["profile_index"][run]), "weather": str(archive["weather"][run]),
        "aircraft": str(archive["aircraft"][index]),
        "report_seconds": [issue_s - FIRST_REPORT_CADENCE_STEPS_BACK * CADENCE_S,
                           issue_s - CADENCE_S, issue_s],
        "calibration_seed": CALIBRATION_SEED,
    }
    return case, key


def prepare(out):
    renderer_sha = records.digest(Path(renderer.__file__))
    if renderer_sha != APPROVED_RENDERER_SHA256:
        raise ValueError("The approved renderer changed")
    archive_sha = records.digest(ARCHIVE)
    if archive_sha != source.STATES_SHA256:
        raise ValueError("The simulator archive changed")
    config = source._protocol()
    fitted, radii, calibration_diff = source._frozen_model()
    if any(calibration_diff.values()):
        raise ValueError("Frozen model calibration changed from the archived reference")
    cases, keys, groups = {}, {}, {}
    # Crossing timestamps and all target outcomes stay outside the bank code.
    with np.load(ARCHIVE) as data:
        archive = {name: data[name] for name in ("time_s", "states_lat_lon_fl", "boundary_id",
                                                 "aircraft", "profile_index", "weather")}
    options = _options(archive, config, fitted, radii)
    chosen = _select(options)
    for group, items in _groups(chosen):
        groups[group] = []
        for picked in items:
            frame_id = f"C{len(cases) + 1:02d}"
            case, key = _case(frame_id, picked, archive)
            cases[frame_id], keys[frame_id] = case, key
            groups[group].append(frame_id)
    if len({case["focus_aircraft_id"] for case in cases.values()}) != len(cases):
        raise ValueError("A neutral map callsign is duplicated")
    records.commit(out / "cases.json", cases)
    records.commit(out / "keys.json", keys)
    image_hashes = {}
    png_dimensions = set()
    for frame_id, case in cases.items():
        relative = Path("frames") / f"{frame_id}.png"
        if not (out / relative).exists():
            renderer.render_frame(case, frame_id, out / relative)
        with Image.open(out / relative) as picture:
            png_dimensions.add(picture.size)
        image_hashes[str(relative)] = records.digest(out / relative)
    width_px, height_px = png_dimensions.pop()
    if png_dimensions or (width_px, height_px) != NATIVE_SIZE_PX:
        raise ValueError("Unexpected approved renderer image dimensions")
    return {
        "groups": groups,
        "bank_size": len(keys),
        "source_state_sha256": archive_sha,
        "source_manifest_sha256": source.MODEL_MANIFEST_SHA256,
        "renderer_sha256": renderer_sha,
        "case_sha256": records.digest(out / "cases.json"),
        "key_sha256": records.digest(out / "keys.json"),
        "image_sha256": image_hashes,
        "issue_s": list(ISSUE_GRID), "cadence_s": CADENCE_S, "horizon_s": HORIZON_S,
        "source_scope": "Bluebird 0.4.0 simulation archive; 32 archived runs, four aircraft per run. No constructed visual cases.",
        "flow": "Frozen trained seed 17, 32 draws, 20 integration steps, sample seed 150 per full clock batch; source radius unchanged.",
        "pool_counts": {"/".join(key): len(rows) for key, rows in sorted(options.items())},
        "selection": "One per boundary × center side × geometry label × clearance band. Match distinct source-run rows. "
                     "Target selected absolute clearances of 2, 8 and 55 pixels when possible. No post-issue positions or outcomes are used.",
        "class_counts": dict(Counter(item["truth"] for item in keys.values())),
        "scale": {"pixels_per_km": horizontal_scale(frames.CAMERA_KM),
                  "png_width_px": width_px, "png_height_px": height_px,
                  "meridian_stroke_pt": MERIDIAN_PT, "ellipse_stroke_pt": OUTLINE_PT,
                  "ambiguous_at_most_px": AMBIGUOUS_PX, "near_at_most_px": NEAR_PX,
                  "ambiguity_rule": "Half the sum of the two stroke widths plus one raster pixel; based on native PNG resolution."},
    }
