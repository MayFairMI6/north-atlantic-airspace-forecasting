"""SUBSTANTIVE: audit public mid-ocean ADS-C sampling against the coastal pilot's cadence."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import numpy as np

HEADER = re.compile(r'^Registration:\s*\S+\s+ICAO ID:\s*([a-fA-F0-9]+)\b')
SERVICE = re.compile(r'ATSU Adress:\s*(\S+)\s*-\s*(.*)$')
NAMED_AUTHORITIES = ('Gander Oceanic', 'Shanwick', 'Reykjavik Oceanic', 'Santa Maria Oceanic', 'Bodo Oceanic')


def positions(source):
    """Read actual basic position reports, excluding projected waypoints and event tags."""
    identity = None
    service = None
    fields = None
    with source.open(errors='replace') as archive:
        for row in archive:
            if row.startswith('Registration:'):
                header = HEADER.match(row)
                identity = header[1] if header else None
                match = SERVICE.search(row)
                service = match[2].strip() if match else None
            if row.startswith('Tag 07 Basic report:'):
                fields = {}
                continue
            if not row.startswith(' ') or fields is None:
                fields = None
                continue
            key, _, value = row.strip().partition(':')
            if key not in ('Latitude', 'Longitude', 'Altitude', 'Timestamp'):
                continue
            fields[key] = value.strip()
            if len(fields) == 4 and identity:
                lat, lon = (float(fields[name]) for name in ('Latitude', 'Longitude'))
                altitude = float(fields['Altitude'].split()[0])
                report_time = datetime.fromisoformat(fields['Timestamp']).replace(tzinfo=timezone.utc)
                yield identity, report_time.timestamp(), lat, lon, altitude, service
                fields = None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    cohorts = defaultdict(set)
    reports_by_address = Counter()
    band_reports_by_address = Counter()
    count = 0
    for plane, time, lat, lon, altitude, service in positions(args.source):
        count += 1
        if service in NAMED_AUTHORITIES:
            reports_by_address[service] += 1
        if 45 <= lat <= 60 and -50 <= lon <= -30 and altitude >= 27000:
            cohorts[plane].add(time)
            if service in NAMED_AUTHORITIES:
                band_reports_by_address[service] += 1
    # The public archive has airframe IDs. Split sessions at long gaps and make
    # no assumption that an individual session belongs to any endpoint pair.
    aircraft_series = [np.array(sorted(stamps)) for stamps in cohorts.values()]
    all_diffs = np.concatenate([np.diff(series) for series in aircraft_series])
    gaps = all_diffs[(all_diffs >= 1) & (all_diffs <= 3600)]
    eligible = 0
    for series in aircraft_series:
        streaks = np.split(series, np.flatnonzero(np.diff(series) > 10) + 1)
        eligible += sum(streak[-1] - streak[0] >= 230 for streak in streaks)
    with args.source.open('rb') as f:
        sha = hashlib.file_digest(f, 'sha256').hexdigest()
    result = {'dataset': 'https://doi.org/10.5281/zenodo.10041840', 'source_sha256': sha,
              'reports_parsed': count, 'filtered_unique_aircraft_timestamps': int(sum(map(len, aircraft_series))),
              'aircraft_in_ocean_band': len(aircraft_series), 'bounds': {'latitude': [45, 60], 'longitude': [-50, -30],
                  'minimum_pressure_altitude_ft': 27000},
              'positive_gaps_1_to_3600_s': int(len(gaps)), 'gap_percentile_10_50_90_s': np.quantile(gaps, [.1,.5,.9]).tolist(),
              'gap_fraction_at_most_10_s': float(np.mean(gaps <= 10)),
              'runs_at_least_230_s_with_no_gap_above_10_s': int(eligible),
              'basic_reports_by_named_station_archive_and_mid_ocean': {
                  name: [reports_by_address[name], band_reports_by_address[name]] for name in NAMED_AUTHORITIES},
              'station_semantics': 'Reporting address, not geographical containment. No verified New York Oceanic East address match.',
              'route_status': 'Airframes were not matched to endpoint flights. This is only a cadence audit.'}
    args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
