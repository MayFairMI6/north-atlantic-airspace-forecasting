"""SUBSTANTIVE: freeze the pre-issue replay cases and deterministic grading geometry."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import visual_frames as vf


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "outputs/forecast_pilot/oceanic_twin_cadence_v1"
CASES_FILE = "visual_frames_cases.json"
KEYS_FILE = "visual_frames_answer_keys.json"
PROTOCOL_FILE = "visual_frames_protocol.json"
CONDITIONS = ("single_frame", "ordered_frames", "numeric")
FRAME_IDS = ("F1", "F2", "F3")
MIN_CLEARANCE_KM = 0.85
SOURCE_MANIFEST_SHA256 = "0058af0ca0deea345c1a8a998b1ab6f4b940287fa7a012b28ba9388d8a4987c7"


@dataclass(frozen=True)
class Slot:
    profile_index: int
    weather: str
    aircraft_id: str
    cadence_s: int
    horizon_s: int
    issue_choices_s: tuple[int, ...]


# Applied identically to the two boundary archives. The sixth slot searches a
# fixed clock grid for a readable positive/negative region contrast, based only
# on the three reports that the candidate map itself would display.
SLOTS = (
    Slot(1, "gusts", "E1", 60, 300, (1200,)),
    Slot(4, "steady", "E2", 60, 300, (1200,)),
    Slot(7, "steady", "W1", 60, 600, (1200,)),
    Slot(2, "steady", "E1", 60, 300, (1540,)),
    Slot(0, "gusts", "W2", 30, 300, (1800,)),
    Slot(5, "steady", "W1", 120, 600, tuple(range(1202, 1242, 2))),
)


def _digest(path):
    return sha256(path.read_bytes()).hexdigest()


def _freeze(path, value):
    payload = (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
    if path.exists() and path.read_bytes() != payload:
        raise ValueError(f"Existing freeze disagrees with regenerated records: {path}")
    if not path.exists():
        temporary = path.with_suffix(".pending")
        temporary.write_bytes(payload)
        temporary.replace(path)


def _clock_index(clock, time_s):
    index = int(np.searchsorted(clock, time_s))
    if index == len(clock) or clock[index] != time_s:
        raise ValueError(f"Requested replay timestamp {time_s}s has no archived frame")
    return index


def _region_records(boundary_id, aircraft, origin, basis, means, radii):
    return [vf.projected_region(boundary_id, method, aircraft, origin[:2], basis @ means[method] / 1000,
                                float(radii[method][0]) / 1000, label=label)
            for method, label in vf.METHOD_LABELS.items()]


def _archived_regions(archive, record, boundary_id, slot, run, aircraft):
    row, = np.flatnonzero(np.all(archive["row_keys"] == [run, aircraft, slot.cadence_s, slot.horizon_s], axis=1))
    origin = archive["origin_lat_lon_fl"][row]
    np.testing.assert_array_equal(origin, record)
    means = {method: archive[f"{method}_draws_m"][0, row].mean(axis=0) for method in vf.METHOD_LABELS}
    radii = {method: archive[f"{method}_radii_m"] for method in vf.METHOD_LABELS}
    return _region_records(boundary_id, slot.aircraft_id, origin, archive["heading_basis_east_north"][row], means, radii)


def _prefix_regions(config, clock, positions, boundary_id, slot, issue_s, fitted, radii):
    from score_oceanic_twin_cadence import forecast_from_states

    if clock[-1] != issue_s or len(clock) != len(positions):
        raise ValueError("A refitted replay can only receive the prefix through its issue")
    settings = {**config, "clock": {**config["clock"], "cutoff_s": issue_s, "cadences_s": [slot.cadence_s],
                                    "horizons_s": [slot.horizon_s]}}
    row, origins, _, basis, draws = forecast_from_states(settings, clock, positions[None, :, None, :], fitted)
    np.testing.assert_array_equal(row, [[0, 0, slot.cadence_s, slot.horizon_s]])
    np.testing.assert_array_equal(origins[0], positions[-1])
    means = {method: draws[method][0, 0].mean(axis=0) for method in vf.METHOD_LABELS}
    return _region_records(boundary_id, slot.aircraft_id, origins[0], basis[0], means, radii)


def _visible_case(case_id, boundary_id, slot, issue_s, clock, prefix, regions):
    times = [issue_s - 2 * slot.cadence_s, issue_s - slot.cadence_s, issue_s]
    # Source aircraft IDs carry E/W prefixes denoting nominal route heading.
    # Keep a neutral, case-stable callsign on the maps and in the numeric view.
    identity = int.from_bytes(sha256(f"atlantic-callsign-v1|{case_id}".encode()).digest()[:3])
    display_id = f"NAT{identity % 10000:04d}"
    frames = [vf.frame(frame_id, time_s, [vf.projected_aircraft(boundary_id, display_id,
                       prefix[_clock_index(clock, time_s), :2])])
              for frame_id, time_s in zip(FRAME_IDS, times, strict=True)]
    shown_regions = [{**item, "aircraft_id": display_id} for item in regions]
    return vf.public_case(case_id, boundary_id, issue_s, issue_s + slot.horizon_s, frames, shown_regions, display_id)


def _answers_from_visible(case, seen):
    issue = seen[-1]
    aircraft_id = case["focus_aircraft_id"]
    positions = [next(a["east_km"] for a in item["aircraft"] if a["aircraft_id"] == aircraft_id) for item in seen]
    return {
        "case_id": case["case_id"], "aircraft_id": aircraft_id, "issue_time_s": issue["clock_s"],
        "boundary_side": vf.boundary_side(positions[-1], issue["boundary_east_km"]),
        "motion": vf.boundary_motion(positions, issue["boundary_east_km"]),
        "forecast_intersections": {item["region_id"]: vf.intersects_boundary(item, issue["boundary_east_km"])
                                   for item in issue["regions"]},
        "supporting_timestamps_s": [item["clock_s"] for item in seen],
        "future_turn": "not_identifiable",
    }


def case_answers(case):
    expected = {}
    for condition in CONDITIONS:
        frame_ids = (FRAME_IDS[-1],) if condition == "single_frame" else FRAME_IDS
        exact = [vf.visible_frame(case, frame_id) for frame_id in frame_ids]
        expected[condition] = _answers_from_visible(case, exact)
        if _answers_from_visible(case, vf.numeric_readout(case, frame_ids)) != expected[condition]:
            raise ValueError(f"Subpixel numeric rounding alters the answer in {case['case_id']}")
    return expected


def _clearances(case):
    return {item["region_id"]: abs(item["center_east_km"] - case["boundary_east_km"]) - item["east_radius_km"]
            for item in case["regions"]}


def _pick_readable(options):
    """Prefer separated yes/no answers and maximize the smallest horizontal clearance."""
    def priority(case):
        margins = list(_clearances(case).values())
        mixed = min(margins) < 0 < max(margins) and min(map(abs, margins)) >= MIN_CLEARANCE_KM
        motion = vf.boundary_motion([item["aircraft"][0]["east_km"] for item in case["frames"]])
        return (motion == "toward", mixed, min(map(abs, margins)), -case["issue_s"])

    selected = max(options, key=priority)
    if priority(selected)[:2] != (True, True):
        raise ValueError(f"No readable mixed region candidate at {selected['boundary_id']}")
    return selected


def _build_records(config, state_archive, forecast_archive):
    from .scenario_lab import _frozen_model

    fitted, radii, _ = _frozen_model()
    clock = state_archive["time_s"]
    states = state_archive["states_lat_lon_fl"]
    profile = state_archive["profile_index"]
    boundary_ids = state_archive["boundary_id"]
    weather = state_archive["weather"]
    roster = state_archive["aircraft"].tolist()
    assignment = sorted(((boundary, slot_number, slot) for boundary in vf.BOUNDARIES
                         for slot_number, slot in enumerate(SLOTS, 1)),
                        key=lambda item: sha256(f"atlantic-visual-v1|{item[0]}|{item[1]}".encode()).digest())
    cases, keys = [], {}
    for number, (boundary_id, slot_number, slot) in enumerate(assignment, 1):
        case_id = f"V{number:02d}"
        run, = np.flatnonzero((boundary_ids == boundary_id) & (profile == slot.profile_index) & (weather == slot.weather))
        aircraft = roster.index(slot.aircraft_id)
        options = []
        for issue_s in slot.issue_choices_s:
            checked = _clock_index(clock, issue_s)
            prefix_clock = clock[:checked + 1]
            prefix = states[run, :checked + 1, aircraft]
            if issue_s == config["clock"]["cutoff_s"]:
                regions = _archived_regions(forecast_archive, prefix[-1], boundary_id, slot, run, aircraft)
            else:
                regions = _prefix_regions(config, prefix_clock, prefix, boundary_id, slot, issue_s, fitted, radii)
            options.append(_visible_case(case_id, boundary_id, slot, issue_s, prefix_clock, prefix, regions))
        selected = _pick_readable(options) if len(options) > 1 else options[0]
        margins = _clearances(selected)
        if min(map(abs, margins.values())) < MIN_CLEARANCE_KM:
            raise ValueError(f"A selected region is too close to the meridian in {case_id}")
        cases.append(selected)
        keys[case_id] = {
            "expected_by_condition": case_answers(selected), "region_clearance_km": margins,
            "source": {"slot": slot_number, "profile_index": slot.profile_index, "weather": slot.weather,
                       "aircraft_id": slot.aircraft_id, "state_run_index": int(run), "issue_s": selected["issue_s"],
                       "forecast": "archived cutoff" if selected["issue_s"] == config["clock"]["cutoff_s"]
                       else "frozen model applied to censored prefix"},
        }
    return cases, keys


def prepare_stage1(out, archive=ARCHIVE):
    """Write independently usable evidence and answer files before any model request."""
    out, archive = Path(out), Path(archive)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = archive / "source_manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    if _digest(manifest_path) != SOURCE_MANIFEST_SHA256 or not manifest["future_state_poisoning_passed"]:
        raise ValueError("Replay source manifest or its prefix validation changed")
    sources = {name: _digest(archive / filename)
               for name, filename in {"states": "states.npz", "forecasts": "forecasts.npz", "protocol": "protocol.json"}.items()}
    if any(sources[name] != manifest[f"{name}_sha256"] for name in sources):
        raise ValueError("A replay source differs from its archived checksum")
    config = json.loads((archive / "protocol.json").read_bytes())
    with np.load(archive / "states.npz") as states, np.load(archive / "forecasts.npz") as forecasts:
        cases, keys = _build_records(config, states, forecasts)
    if len({case["focus_aircraft_id"] for case in cases}) != len(cases):
        raise ValueError("A neutral display callsign collided with another replay case")

    paths = {"cases": out / CASES_FILE, "keys": out / KEYS_FILE, "protocol": out / PROTOCOL_FILE}
    _freeze(paths["cases"], {"schema_version": 1, "cases": cases})
    _freeze(paths["keys"], {"schema_version": 1, "keys": keys})
    _freeze(paths["protocol"], {
        "schema_version": 1, "source_sha256": {**sources, "manifest": SOURCE_MANIFEST_SHA256},
        "frozen_artifact_sha256": {kind: _digest(paths[kind]) for kind in ("cases", "keys")},
        "conditions": list(CONDITIONS), "slots_per_boundary": [asdict(slot) for slot in SLOTS],
        "exposure": "Observations end at issue. Earlier frames have no regions. Maps contain no tracks or heading glyphs. "
                    "Neutral display callsigns omit the source roster's directional prefix.",
        "camera_km": list(vf.CAMERA_KM), "minimum_ring_clearance_km": MIN_CLEARANCE_KM,
        "mixed_slot_rule": "On the prespecified clock grid, require approaching motion and mixed intersection outcomes. "
                           "Maximize the minimum absolute distance of any ring rim to the meridian. Break ties at earlier issue.",
        "motion_rule": "Classify monotonic changes in absolute distance to the meridian. A range of 1 km or less is unchanged. "
                       "Fewer than two frames or a nonmonotonic sequence are indeterminate.",
        "flow_seed": 17,
    })
    return paths


def render_stage1(out):
    """Render only the three frozen observations per case, using the approved design."""
    from .visual_frames_render import render_frame

    out = Path(out)
    archive = json.loads((out / CASES_FILE).read_bytes())
    expected_hash = json.loads((out / PROTOCOL_FILE).read_bytes())["frozen_artifact_sha256"]["cases"]
    if _digest(out / CASES_FILE) != expected_hash:
        raise ValueError("Public cases differ from the frozen replay design")
    chart_paths = {}
    for case in archive["cases"]:
        files = {}
        for item in case["frames"]:
            frame_id = item["frame_id"]
            files[frame_id] = render_frame(case, frame_id, out / "frames" / case["case_id"] / f"{frame_id}.png")
        chart_paths[case["case_id"]] = files
    return chart_paths
