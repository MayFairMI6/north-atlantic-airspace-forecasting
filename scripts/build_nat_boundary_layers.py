"""SUBSTANTIVE: build versioned FIR, delegated-service and territorial research layers."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
from pyproj import Geod
import shapefile
from shapely import make_valid
from shapely.geometry import Point, Polygon, box, mapping, shape

from audit_atlantic_airspace import outline

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / 'docs/nat_boundary_sources.json'
EAST = ROOT / 'docs/atlantic_airspace_layers.json'
GEOD = Geod(ellps='WGS84')


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def coordinate(value):
    parts = re.findall(r'\d+(?:\.\d+)?', value)
    if len(parts) == 1:
        digits = parts[0]
        parts = [digits[:-4], digits[-4:-2], digits[-2:]]
    degrees, minutes, seconds = map(float, parts)
    return (degrees + minutes / 60 + seconds / 3600) * (-1 if value[-1] in 'SW' else 1)


def vertex(text):
    latitude, longitude = text.split()
    return coordinate(longitude), coordinate(latitude)


def polar_ring(centre, bearings, radius_nm):
    return [GEOD.fwd(*centre, b, radius_nm * 1852)[:2] for b in bearings]


def new_york(path, fields):
    if digest(path) != fields['sha256']:
        raise ValueError('FAA AIRAC archive does not match the verified snapshot')
    with ZipFile(path) as archive:
        rows = [r for r in archive.read('ARB.txt').decode().splitlines()
                if r[:4].strip() == 'ZWY' and r[52:62].strip() == 'FIR ONLY']
    rows.sort(key=lambda row: row[390:396])
    if len(rows) != 32 or 'BERMUDA VOR' not in rows[-1][90:390]:
        raise ValueError('Unexpected New York Oceanic FIR boundary specification')
    vertices = [vertex(row[62:90]) for row in rows]
    shell = outline([*vertices, vertices[0]])
    excluded = Polygon(polar_ring(fields['bermuda_centre_lon_lat'], np.arange(360), fields['bermuda_radius_nm']))
    return shell, excluded


def firs(config, faa_archive):
    boundaries = {}
    for code, vertices in config['fir_vertices_lat_lon_dms'].items():
        points = [vertex(s) for s in vertices.split(';')]
        if code == 'LPPO':
            details = config['santa_maria_arc']
            center = vertex(details['centre_lat_lon_dms'])
            i = details['start_index']
            start_bearing = GEOD.inv(*center, *points[i])[0]
            end_bearing = GEOD.inv(*center, *points[i+1])[0]
            anticlockwise = (start_bearing - end_bearing) % 360
            bearings = start_bearing - np.linspace(0, anticlockwise, 91)[1:-1]
            points[i+1:i+1] = polar_ring(center, bearings, details['radius_nm'])
        boundaries[code] = outline([*points, points[0]])
    shell, bermuda = new_york(faa_archive, config['new_york'])
    boundaries['KZWY'] = shell
    return boundaries, bermuda


def feature(geometry, **properties):
    return {'type': 'Feature', 'properties': properties, 'geometry': mapping(geometry)}


def write_map(path, features):
    path.write_text(json.dumps({'type': 'FeatureCollection', 'features': features}, separators=(',', ':')) + '\n')


def sea_shapes(path, bbox, zone):
    for row in json.loads(path.read_text())['features']:
        geom = shape(row['geometry'])
        if not geom.intersects(bbox):
            continue
        geom = make_valid(geom).intersection(bbox)
        if not geom.is_empty:
            props = row['properties']
            yield geom, zone, props.get('sovereign1'), props.get('territory1'), str(props['mrgid'])


def sovereign_geometries(directory, bbox):
    rows = []
    land = directory / 'ne_10m_admin_0_countries.zip'
    with ZipFile(land) as archive:
        with archive.open('ne_10m_admin_0_countries.shp') as shp, archive.open('ne_10m_admin_0_countries.dbf') as dbf:
            records = shapefile.Reader(shp=shp, dbf=dbf)
            for row in records.iterShapeRecords():
                if not box(*row.shape.bbox).intersects(bbox):
                    continue
                geom = make_valid(shape(row.shape.__geo_interface__)).intersection(bbox)
                if not geom.is_empty:
                    rows.append((geom, 'land', row.record['SOVEREIGNT'], row.record['ADMIN'], row.record['ADM0_A3']))
    rows.extend(sea_shapes(directory / 'eez_12nm.geojson', bbox, 'territorial_sea'))
    rows.extend(sea_shapes(directory / 'eez_internal_waters.geojson', bbox, 'internal_water'))
    return rows


def sovereign_tags(sovereign, lon, lat):
    point = Point(lon, lat)
    tags = {(zone, state, territory) for g, zone, state, territory, _ in sovereign if g.covers(point)}
    return sorted(tags, key=str)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--airspace', type=Path, required=True, help='Archived FAA ARB ZIP')
    p.add_argument('--territory-sources', type=Path, required=True)
    p.add_argument('--map-out', type=Path, required=True)
    p.add_argument('--audit-out', type=Path, required=True)
    p.add_argument('--held-out-positions', type=Path)
    args = p.parse_args()
    cfg = json.loads(SOURCES.read_text())
    east = json.loads(EAST.read_text())['east_subset']['regions_by_precedence']
    delegates = [(r['id'], r['service'], outline(r['outline'])) for r in east if r['service'] != 'Shanwick']
    geometries, bermuda = firs(cfg, args.airspace)
    exclusions = [g for name, _, g in delegates if name in ('shannon_oceanic_transition','brest_oceanic_transition')]
    high = {c: g for c, g in geometries.items() if c != 'BGGL'}
    for subarea in exclusions:
        high['EGGX'] = high['EGGX'].difference(subarea)
    min_lat = cfg['new_york']['north_atlantic_high_level_min_latitude']
    high['KZWY'] = high['KZWY'].intersection(box(-180, min_lat, 180, 90)).difference(bermuda)
    high_counts = Counter()
    tests = {'gander':(-31,52),'shanwick':(-29,52),'reykjavik':(-20,65),'bodo':(20,73),'santa_maria':(-25,36),
             'new_york_oceanic':(-55,32),'bermuda':(-64.69,32.37),'shannon_transition':(-11,50.5),
             'northern_transition':(-11,56),'shannon_upper':(-11,52.5),'ireland_land':(-6.26,53.35),
             'britain_land':(-.13,51.5),'jfk_land':(-73.78,40.64)}
    expected = {'gander':'CZQX','shanwick':'EGGX','reykjavik':'BIRD','bodo':'ENOB','santa_maria':'LPPO','new_york_oceanic':'KZWY'}
    sovereign = sovereign_geometries(args.territory_sources, box(*cfg['sovereignty']['bbox_wsen']))
    audits = {}
    for site, (lon, lat) in tests.items():
        point = Point(lon, lat)
        main_regions = [code for code, geom in high.items() if geom.covers(point)]
        high_counts.update(main_regions)
        if site in expected and main_regions != [expected[site]]:
            raise ValueError(f'Interior reference point failed for {site}: {main_regions}')
        applied = [name for name, _, g in delegates if g.covers(point)]
        authorities = [name for name, g in geometries.items() if g.covers(point)]
        audits[site] = {'position_lon_lat': [lon, lat], 'lateral_fir_context': authorities, 'high_level_areas': main_regions,
                        'delegated_or_domestic_context': applied, 'published_territory': sovereign_tags(sovereign, lon, lat)}
    if audits['gander']['published_territory'] or audits['shanwick']['published_territory']:
        raise ValueError('Mid-ocean reference sites unexpectedly intersect territory')
    if audits['bermuda']['high_level_areas'] or not audits['bermuda']['published_territory']:
        raise ValueError('Bermuda territorial layer or lower-altitude exclusion failed')
    origin_counts = Counter()
    if args.held_out_positions:
        with np.load(args.held_out_positions) as data:
            for side, (lat, lon, altitude) in zip(data['side'], data['origin_lat_lon_ft'], strict=True):
                area = 'CZQX' if side < 0 else 'EGGX'
                if not high[area].covers(Point(lon, lat)) or not 28500 <= altitude <= 42000:
                    raise ValueError('Observed flight origin disagrees with its expected high-level control area')
                origin_counts[area] += 1
    args.map_out.mkdir(parents=True, exist_ok=True)
    write_map(args.map_out / 'North_Atlantic_Control_Areas.geojson', [
        *[feature(g, layer='oceanic_flight_information_region', code=code, name=cfg['names'][code]) for code, g in geometries.items()],
        *[feature(g, layer='high_level_research_context', code=code, name=cfg['names'][code], flight_levels=cfg['high_level_flight_levels'])
          for code, g in high.items()],
        *[feature(g, layer='delegated_or_domestic_context', code=name, name=service) for name, service, g in delegates],
        feature(bermuda, layer='published_exception', name='Bermuda below or at flight level 500')])
    # This simplified derivative is a map overlay. Classification above uses
    # clipped unsimplified published geometry, with explicit overlapping claims.
    write_map(args.map_out / 'North_Atlantic_Territorial_Context.geojson', [
        feature(g.simplify(.02, preserve_topology=True), layer=zone, sovereign=state, territory=territory,
                source_id=identifier) for g, zone, state, territory, identifier in sovereign])
    args.audit_out.write_text(json.dumps({'source_config': str(SOURCES.relative_to(ROOT)),
        'territorial_sources_sha256': {p.name:digest(p) for p in sorted(args.territory_sources.iterdir()) if p.is_file()},
        'territory_feature_count': len(sovereign), 'oceanic_fir_polygons': list(geometries),
        'high_level_polygons': list(high), 'interior_points_checked_by_high_level_polygon': dict(high_counts),
        'held_out_forecast_origins_verified': dict(origin_counts),
        'reference_locations': audits, 'scope':'Research overlays. Service delegation and historical jurisdiction require applicable dates and altitude.'}, indent=2) + '\n')
    print('Audited:', ', '.join(list(high)), 'plus Nuuk, eastern delegation and', len(sovereign), 'territorial features.')


if __name__ == '__main__':
    main()
