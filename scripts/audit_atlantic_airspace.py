"""SUBSTANTIVE: audit research cuts against published eastern Atlantic airspace outlines."""

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from pyproj import Geod
from shapely.geometry import Point, Polygon

SOURCE = Path(__file__).resolve().parents[1] / 'docs/atlantic_airspace_layers.json'
METRES_PER_DEGREE = np.pi * 6_371_000 / 180
GEOD = Geod(ellps='WGS84')


def outline(vertices):
    expanded = [vertices[0]]
    for start, end in zip(vertices[:-1], vertices[1:], strict=True):
        # Declared parallels and meridians stay on those lines. Densify the
        # other edges geodesically before testing the points in longitude/latitude.
        if start[0] != end[0] and start[1] != end[1]:
            expanded.extend(GEOD.npts(*start, *end, 20))
        expanded.append(end)
    result = Polygon(expanded)
    if not result.is_valid:
        raise ValueError('An airspace outline is not a valid polygon')
    return result


def classify(regions, lon, lat, flight_level):
    point = Point(lon, lat)
    for row, geometry in regions:
        if row['limit_fl'][0] <= flight_level <= row['limit_fl'][1] and geometry.covers(point):
            # This deliberately conservative screen flags points within roughly
            # 1–2 km of the outline, depending on side and latitude.
            if geometry.boundary.distance(point) <= .02:
                return 'near_published_boundary', None
            return row['id'], row['service']
    return 'outside_east_audit_layers', None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    a = p.parse_args()
    regions = [(row, outline(row['outline'])) for row in json.loads(SOURCE.read_text())['east_subset']['regions_by_precedence']]
    checked = {}
    for split in ('development', 'calibration', 'test'):
        cut_counts, endpoint_counts, service_counts, transitions = (Counter() for _ in range(4))
        with np.load(a.directory / f'{split}.npz') as d:
            for (lat, lon, elev), (east, north, up) in zip(d['origin_lat_lon_ft'], d['truth'][:, -1], strict=True):
                step_e = METRES_PER_DEGREE * np.cos(np.deg2rad(lat))
                lat_end, lon_end = lat + north / METRES_PER_DEGREE, lon + east / step_e
                start, _ = classify(regions, lon, lat, elev / 100)
                end, service = classify(regions, lon_end, lat_end, (elev + up / .3048) / 100)
                cut_counts[start] += 1
                endpoint_counts[end] += 1
                service_counts[service or 'unassigned'] += 1
                if start != end:
                    transitions[f'{start} to {end}'] += 1
        checked[split] = {'cutoff_geometries': dict(cut_counts), 'endpoint_geometries': dict(endpoint_counts),
                          'endpoint_service_context': dict(service_counts), 'label_changes': dict(transitions)}
    (a.directory / 'authority_geometry_audit.json').write_text(json.dumps({
        'scope': 'Research outline membership only. No clearances, controller handoffs or sovereign assignment.',
        'boundary_screen_degrees': .02, 'groups': checked}, indent=2) + '\n')
    print(checked['test'])


if __name__ == '__main__':
    main()
