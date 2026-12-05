"""SUBSTANTIVE: convert age-study forecasts into the fixed boundary projection."""

from math import cos, pi, radians

# Same spherical arc scale as audit_gander_shanwick_crossings, in kilometres.
ARC_KM_PER_DEGREE = pi * 6371 / 180


def lat_lon_to_boundary_xy(case, lat_lon):
    """Return (east, north) kilometres about the study's fixed meridian origin."""
    latitude, longitude = lat_lon
    return (
        (longitude - case['boundary_lon_deg']) * ARC_KM_PER_DEGREE * cos(radians(case['boundary_lat_deg'])),
        (latitude - case['boundary_lat_deg']) * ARC_KM_PER_DEGREE,
    )


def east_north_to_boundary_xy(case, center):
    """Invert the latest-report frame, then project at the boundary latitude."""
    east, north = center
    latitude, longitude = case['origin_lat_lon']
    return lat_lon_to_boundary_xy(case, (
        latitude + north / ARC_KM_PER_DEGREE,
        longitude + east / (ARC_KM_PER_DEGREE * cos(radians(latitude))),
    ))


def _rotate_heading(point, basis):
    along, left = point
    (east_forward, east_left), (north_forward, north_left) = basis
    return along * east_forward + left * east_left, along * north_forward + left * north_left


def heading_to_east_north(case, point):
    """Map an absolute point from (along, left) to the latest-report frame."""
    return _rotate_heading(point, case['heading_basis_east_north'])


def correction_center_to_east_north(case, along_km, left_km):
    """Apply an API forecast correction to its supplied constant-velocity center."""
    basis = case.get('request_heading_basis_east_north', case['heading_basis_east_north'])
    east, north = _rotate_heading((along_km, left_km), basis)
    cv_east, cv_north = case.get('request_cv_east_north_km', case['cv_east_north_km'])
    return cv_east + east, cv_north + north


def signed_distance(case, boundary_xy):
    """Return projected perpendicular distance in km, positive toward the destination."""
    return case['destination_sign'] * boundary_xy[0]
