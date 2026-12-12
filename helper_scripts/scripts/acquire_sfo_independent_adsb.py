"""PROCEDURAL. Acquire the frozen Bay Area ADS-B extract and record its provenance."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


# FlowATC geofence; readsb uses unsigned 32-bit Web Mercator coordinates.
GEOFENCE_RADIUS_NAUTICAL_MILES = 60
METRES_PER_NAUTICAL_MILE = 1852
MERCATOR_COORDINATE_BITS = 32
FETCH_ATTEMPTS = 3
FETCH_TIMEOUT_SECONDS = 120
GZIP_COMPRESSION_LEVEL = 4
DEFAULT_FETCH_WORKERS = 3

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/forecast_pilot/sfo_independent_v1"
HOST = "https://kvzqttvc2n.eu-west-1.aws.clickhouse-staging.com/"
ARCHIVE = "https://github.com/adsblol/globe_history_2026"
MIRROR = "https://github.com/ClickHouse/adsb.exposed"
PAPER = "https://arxiv.org/html/2609.16528v1"
CENTER = (37.75, -122.25)
RADIUS_M = GEOFENCE_RADIUS_NAUTICAL_MILES * METRES_PER_NAUTICAL_MILE
BOUNDS = (36.74, 38.76, -123.54, -120.96)
SPLITS = {
    "train": ("2026-05-04", "2026-05-07"),
    "val": ("2026-05-09",),
    "test": ("2026-05-12", "2026-05-13", "2026-05-14", "2026-05-15"),
}
BUCKETS = {"train": (0, 64), "val": (65, 79), "test": (80, 99)}
COLUMNS = (
    "icao", "t_ms", "lat", "lon", "altitude", "ground_speed", "track_degrees",
    "vertical_rate", "flags", "aircraft_flight", "t",
)


def mercator(latitude, longitude):
    scale = 2**MERCATOR_COORDINATE_BITS - 1
    x = scale * (longitude + 180) / 360
    y = scale * (0.5 - math.log(math.tan(math.radians((latitude + 90) / 2))) / (2 * math.pi))
    return x, y


def query_sql(split, day):
    south, north, west, east = BOUNDS
    x_min, y_max = mercator(south, west)
    x_max, y_min = mercator(north, east)
    first, end = BUCKETS[split]
    lat, lon = CENTER
    tomorrow = date.fromisoformat(day) + timedelta(days=1)
    # The indexed Mercator rectangle prunes the read. The circle is the geographic inclusion rule.
    return f"""SELECT icao, toUnixTimestamp64Milli(time) AS t_ms, lat, lon, altitude,
    ground_speed, track_degrees, vertical_rate, flags, trimBoth(aircraft_flight) AS aircraft_flight, t
FROM planes_mercator
WHERE mercator_x BETWEEN {math.floor(x_min)-1} AND {math.ceil(x_max)+1}
  AND mercator_y BETWEEN {math.floor(y_min)-1} AND {math.ceil(y_max)+1}
  AND lat BETWEEN {south} AND {north} AND lon BETWEEN {west} AND {east}
  AND greatCircleDistance(lon, lat, {lon}, {lat}) <= {RADIUS_M}
  AND date = '{day}'
  AND time >= toDateTime64('{day} 00:00:00', 3, 'UTC')
  AND time < toDateTime64('{tomorrow} 00:00:00', 3, 'UTC')
  AND data_source = 'adsb.lol' AND source = 'adsb_icao'
  AND cityHash64(concat('sfo-independent-v1/', icao)) % 100 BETWEEN {first} AND {end}
ORDER BY icao, t_ms, flags, aircraft_flight, lat, lon, altitude, ground_speed, track_degrees, vertical_rate, t
SETTINGS output_format_json_quote_64bit_integers = 0
FORMAT JSONCompact"""


def sha256_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, data):
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.replace(path)


def fetch(output, split, day):
    extracts = output / "source_extracts"
    data_path = extracts / f"{day}.json.gz"
    record_path = extracts / f"{day}.receipt.json"
    sql = query_sql(split, day)
    if record_path.exists() and data_path.exists():
        record = json.loads(record_path.read_text())
        if record["query"] == sql and record["compressed_sha256"] == sha256_file(data_path):
            return record
    temporary = data_path.with_suffix(".partial")
    request = Request(
        HOST + "?" + urlencode({"user": "website", "enable_http_compression": 1}),
        data=sql.encode(),
        headers={"Accept-Encoding": "gzip", "User-Agent": "SFO-academic-trajectory-evaluation/1"},
    )
    for attempt in range(FETCH_ATTEMPTS):
        try:
            with urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
                payload = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(payload)
                else:
                    raw = payload
            parsed = json.loads(raw)
            if "exception" in parsed or [col["name"] for col in parsed["meta"]] != list(COLUMNS):
                raise ValueError(f"Invalid result schema for {day}: {parsed.keys()}")
            if parsed["rows"] != len(parsed["data"]) or parsed.get("rows_before_limit_at_least", parsed["rows"]) > parsed["rows"]:
                raise ValueError(f"Incomplete source extract for {day}")
            with temporary.open("wb") as destination:
                with gzip.GzipFile(filename="", mode="wb", compresslevel=GZIP_COMPRESSION_LEVEL, fileobj=destination, mtime=0) as zipped:
                    zipped.write(raw)
            temporary.replace(data_path)
            record = {
                "dataset_slice_utc": day, "split": split, "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                "endpoint": HOST, "query": sql, "path": str(data_path.relative_to(output)),
                "reports": parsed["rows"], "statistics": parsed["statistics"], "source_sha256": hashlib.sha256(raw).hexdigest(),
                "compressed_sha256": sha256_file(data_path),
            }
            write_json(record_path, record)
            print(day, split, parsed["rows"], flush=True)
            return record
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as error:
            if attempt == FETCH_ATTEMPTS - 1:
                raise
            print(f"{day} request retry after {type(error).__name__}", flush=True)
            time.sleep(2 ** attempt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--workers", type=int, default=DEFAULT_FETCH_WORKERS)
    args = parser.parse_args()
    (args.output / "source_extracts").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        tasks = [executor.submit(fetch, args.output, split, day)
                 for split, days in SPLITS.items() for day in days]
        receipts = [task.result() for task in tasks]
    if not all(any(r["split"] == split and r["reports"] > 0 for r in receipts) for split in SPLITS):
        raise ValueError("At least one source partition contains no reports")
    manifest = {
        "archive": ARCHIVE, "historical_data_documentation": "https://www.adsb.lol/docs/open-data/historical",
        "license": "https://opendatacommons.org/licenses/odbl/1-0/",
        "mirror": MIRROR, "paper": PAPER, "center_deg": CENTER, "radius_m": RADIUS_M,
        "split_utc_dates": SPLITS, "aircraft_bucket_bounds": BUCKETS, "columns": COLUMNS,
        "slices": receipts,
    }
    write_json(args.output / "acquisition_manifest.json", manifest)


if __name__ == "__main__":
    main()
