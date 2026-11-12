"""Export narrow OpenSky coverage probes after private browser sign-in."""
import csv
import os
import sys
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from trino.auth import OAuth2Authentication, WebBrowserRedirectHandler
from trino.dbapi import connect

OUTPUT = Path(__file__).resolve().parents[1] / "data/private/eu_taxi_alignment"
PROBES = (
    ("schiphol_candidate", "06a13c", "2025-05-09T13:45", "2025-05-09T14:45",
     (52.26, 52.37), (4.67, 4.85)),
    ("frankfurt_coverage_control", "3c6514", "2025-03-27T09:30", "2025-03-27T13:30",
     (49.98, 50.07), (8.48, 8.62)),
)


def coverage_query(icao24, start, stop, latitude, longitude):
    start_epoch = int(datetime.fromisoformat(start + "+00:00").timestamp())
    stop_epoch = int(datetime.fromisoformat(stop + "+00:00").timestamp())
    return f"""
        SELECT time AS unix_seconds, from_unixtime(time, 'UTC') AS observed_at_utc,
               icao24, trim(callsign) AS callsign, lat, lon, onground,
               velocity AS ground_speed_mps, heading, baroaltitude,
               lastposupdate, lastcontact
        FROM minio.osky.state_vectors_data4
        WHERE hour BETWEEN {start_epoch // 3600 * 3600} AND {(stop_epoch - 1) // 3600 * 3600}
          AND time >= {start_epoch} AND time < {stop_epoch}
          AND icao24 = '{icao24}'
          AND lat BETWEEN {latitude[0]} AND {latitude[1]}
          AND lon BETWEEN {longitude[0]} AND {longitude[1]}
          AND time - lastposupdate BETWEEN 0 AND 15
          AND time - lastcontact BETWEEN 0 AND 15
        ORDER BY time
    """


def export_probe(cursor, name, sql):
    print(f"Checking {name.replace('_', ' ')}…", flush=True)
    cursor.execute(sql)
    target = OUTPUT / f"{name}.csv"
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=OUTPUT,
                            delete=False) as handle:
        temporary_path = Path(handle.name)
        try:
            writer = csv.writer(handle)
            writer.writerow([column[0] for column in cursor.description])
            count = 0
            for row in cursor:
                writer.writerow(row)
                count += 1
            handle.flush()
            os.replace(temporary_path, target)
        finally:
            temporary_path.unlink(missing_ok=True)
    print(f"{count} positioned observations saved to {target}", flush=True)


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Run this in your Mac Terminal for private browser sign-in.")
    username = input("OpenSky username: ").strip().lower()
    if not username:
        raise SystemExit("An OpenSky username is needed to open your browser session.")
    os.umask(0o077)
    OUTPUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    print("Complete OpenSky sign-in in the browser window if prompted.", flush=True)
    try:
        with connect(host="trino.opensky-network.org", port=443, http_scheme="https",
                     user=username, auth=OAuth2Authentication(WebBrowserRedirectHandler()),
                     catalog="minio", schema="osky", request_timeout=60) as connection:
            cursor = connection.cursor()
            for name, *params in PROBES:
                export_probe(cursor, name, coverage_query(*params))
    except Exception as error:
        reason = getattr(error, "error_name", None) or type(error).__name__
        raise SystemExit(f"OpenSky lookup stopped ({reason}). No login information was printed.") from None


if __name__ == "__main__":
    main()
