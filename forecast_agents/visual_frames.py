"""SUBSTANTIVE: define the replay evidence that can reach a decision maker."""

from copy import deepcopy
from math import cos, isfinite, radians

from scripts.boundary_age_geometry import (
    east_north_to_boundary_xy,
    lat_lon_to_boundary_xy,
)


BOUNDARIES = {
    "gander_shanwick": {"west": "Gander", "east": "Shanwick", "boundary_lat_deg": 53, "boundary_lon_deg": -30},
    "new_york_santa_maria": {
        "west": "New York Oceanic East", "east": "Santa Maria", "boundary_lat_deg": 36, "boundary_lon_deg": -40,
    },
}
METHOD_LABELS = {
    "two_report_constant_velocity": "Constant velocity",
    "source_residual_resampling": "Residual resampling",
    "source_heading_aligned_flow": "Heading-aligned flow",
}
CAMERA_KM = (-220, 220, -135, 135)
PROVENANCE = "Bluebird simulation"
AIRCRAFT_FIELDS = ("aircraft_id", "east_km", "north_km")
REGION_FIELDS = ("region_id", "label", "aircraft_id", "center_east_km", "center_north_km", "radius_km", "east_radius_km")


def _seconds(value):
    seconds = int(value)
    if seconds < 0 or value != seconds:
        raise ValueError("Replay timestamps must be nonnegative elapsed whole seconds")
    return seconds


def _kilometres(value):
    number = float(value)
    if not isfinite(number):
        raise ValueError("Replay geometry must be finite")
    return round(number, 6)


def aircraft_position(aircraft_id, east_km, north_km):
    return {"aircraft_id": str(aircraft_id), "east_km": _kilometres(east_km), "north_km": _kilometres(north_km)}


def projected_aircraft(boundary_id, aircraft_id, lat_lon):
    return aircraft_position(aircraft_id, *lat_lon_to_boundary_xy(BOUNDARIES[boundary_id], lat_lon))


def frame(frame_id, clock_s, aircraft):
    return {"frame_id": str(frame_id), "clock_s": _seconds(clock_s), "aircraft": list(aircraft)}


def region(region_id, aircraft_id, center_east_km, center_north_km, radius_km, *, east_radius_km=None, label=None):
    """Use the original circle's two projected semiaxes when available."""
    radius = _kilometres(radius_km)
    east_radius = radius if east_radius_km is None else _kilometres(east_radius_km)
    if min(radius, east_radius) <= 0:
        raise ValueError("Forecast regions need positive radii")
    return {
        "region_id": str(region_id), "label": str(label if label is not None else region_id),
        "aircraft_id": str(aircraft_id), "center_east_km": _kilometres(center_east_km),
        "center_north_km": _kilometres(center_north_km), "radius_km": radius,
        "east_radius_km": east_radius,
    }


def projected_region(boundary_id, region_id, aircraft_id, latest_report_lat_lon, local_center_km, radius_km, *, label=None):
    """Project a forecast circle using the same longitude scales as the replay archive."""
    boundary = BOUNDARIES[boundary_id]
    origin = {**boundary, "origin_lat_lon": latest_report_lat_lon}
    center = east_north_to_boundary_xy(origin, local_center_km)
    east_scale = cos(radians(boundary["boundary_lat_deg"])) / cos(radians(latest_report_lat_lon[0]))
    return region(region_id, aircraft_id, *center, radius_km, east_radius_km=radius_km * east_scale, label=label)


def public_case(case_id, boundary_id, issue_s, target_s, frames, regions, focus_aircraft_id=None):
    """Copy only observed aircraft positions and forecast geometry into a case."""
    issue_s, target_s = _seconds(issue_s), _seconds(target_s)
    protected_frames = [frame(item["frame_id"], item["clock_s"], (
        aircraft_position(a["aircraft_id"], a["east_km"], a["north_km"]) for a in item["aircraft"]
    )) for item in frames]
    protected_regions = [region(item["region_id"], item["aircraft_id"], item["center_east_km"],
                                item["center_north_km"], item["radius_km"], east_radius_km=item["east_radius_km"],
                                label=item["label"]) for item in regions]
    clocks = [item["clock_s"] for item in protected_frames]
    if not clocks or clocks != sorted(set(clocks)) or clocks[-1] != issue_s or target_s <= issue_s:
        raise ValueError("Replay frames must have unique ordered clocks no later than issue")
    identities = {a["aircraft_id"] for a in protected_frames[0]["aircraft"]}
    if not identities or any(len(item["aircraft"]) != len(identities) or
                             {a["aircraft_id"] for a in item["aircraft"]} != identities for item in protected_frames):
        raise ValueError("Replay frames must show the same distinct aircraft")
    if len({item["frame_id"] for item in protected_frames}) != len(protected_frames):
        raise ValueError("Replay frame IDs must be distinct")
    if focus_aircraft_id is not None and focus_aircraft_id not in identities:
        raise ValueError("Focus aircraft must appear in every frame")
    if ({item["aircraft_id"] for item in protected_regions} - identities or
            len({item["region_id"] for item in protected_regions}) != len(protected_regions)):
        raise ValueError("Forecast regions require distinct IDs and displayed aircraft")
    boundary = BOUNDARIES[boundary_id]
    return {
        "case_id": str(case_id), "boundary_id": boundary_id, "provenance": PROVENANCE,
        "boundary_labels": {side: boundary[side] for side in ("west", "east")},
        "boundary_east_km": 0, "camera_km": list(CAMERA_KM), "focus_aircraft_id": focus_aircraft_id,
        "issue_s": issue_s, "target_s": target_s,
        "frames": protected_frames, "regions": protected_regions,
    }


def visible_frame(case, frame_id):
    """Return an isolated frame, with only the issue frame exposing the forecasts."""
    current, = (item for item in case["frames"] if item["frame_id"] == frame_id)
    fixed_fields = ("case_id", "boundary_id", "provenance", "boundary_labels", "boundary_east_km", "camera_km",
                    "focus_aircraft_id", "issue_s", "target_s")
    result = {field: deepcopy(case[field]) for field in fixed_fields}
    result.update(frame(current["frame_id"], current["clock_s"], (
        {field: item[field] for field in AIRCRAFT_FIELDS} for item in current["aircraft"]
    )))
    result["regions"] = ([{field: item[field] for field in REGION_FIELDS} for item in case["regions"]]
                         if current["clock_s"] == case["issue_s"] else [])
    return result


def numeric_readout(case, frame_ids=None):
    """Read off exactly the frame-specific marks available on the requested maps."""
    if frame_ids is None:
        frame_ids = [item["frame_id"] for item in case["frames"]]
    frames = []
    for frame_id in frame_ids:
        visible = visible_frame(case, frame_id)
        record = {key: visible[key] for key in ("clock_s", "boundary_labels", "boundary_east_km", "aircraft", "regions")}
        for item in record["aircraft"] + record["regions"]:
            # A tenth of a kilometre is subpixel at the renderer's map scale.
            for key, value in item.items():
                if key.endswith("_km"):
                    item[key] = round(value, 1)
        frames.append(record)
    return frames


def intersects_boundary(item, boundary_east_km=0):
    """A closed region reaches the vertical meridian at its east semiaxis."""
    return abs(item["center_east_km"] - boundary_east_km) <= item["east_radius_km"]


def boundary_side(east_km, boundary_east_km=0):
    if east_km == boundary_east_km:
        return "on_boundary"
    return "east" if east_km > boundary_east_km else "west"


def boundary_motion(east_values_km, boundary_east_km=0, tolerance_km=1):
    """Classify a resolvable distance trend across the supplied chronological frames."""
    if len(east_values_km) < 2:
        return "indeterminate"
    distances = [abs(east - boundary_east_km) for east in east_values_km]
    deltas = [nxt - prev for prev, nxt in zip(distances, distances[1:])]
    if max(distances) - min(distances) <= tolerance_km:
        return "unchanged"
    if all(delta <= 0 for delta in deltas):
        return "toward"
    if all(delta >= 0 for delta in deltas):
        return "away"
    return "indeterminate"
