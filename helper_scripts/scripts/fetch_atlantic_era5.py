"""PROCEDURAL: acquire small reproducible wind-field subsets for Atlantic windows."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from numcodecs import Blosc

BASE = ('https://storage.googleapis.com/weatherbench2/datasets/era5/'
        '1959-2023_01_10-6h-240x121_equiangular_with_poles_conservative.zarr/')
STEP = 6 * 3600
EPOCH = int(np.datetime64('1959-01-01T00:00:00', 's').astype('int64'))
CONTEXT = ThreadPoolExecutor(max_workers=6)


def download(key):
    with urlopen(BASE + key, timeout=35) as stream:
        return stream.read()


def axis(name):
    metadata = json.loads(download(name + '/.zarray'))
    return np.frombuffer(Blosc().decode(download(name + '/0')), dtype=metadata['dtype'])


def read_chunk(part):
    component, chunk, chosen, pressure, longitude, latitude, time_width = part
    name = f'{component}_component_of_wind/{chunk}.0.0.0'
    packed = download(name)
    decoded = np.frombuffer(Blosc().decode(packed), dtype='<f4').reshape(time_width, 13, 240, 121)
    sliced = decoded[np.ix_(chosen % time_width, pressure, longitude, latitude)].transpose(0, 1, 3, 2)
    return component, chosen, sliced, (name, hashlib.sha256(packed).hexdigest())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    args = p.parse_args()
    cutoffs = []
    for name in ('development', 'calibration', 'test'):
        with np.load(args.directory / f'{name}.npz') as d:
            cutoffs.append(d['cutoff'])
    # Take the previous 6-hour frame before the current 6-hour bin. Even
    # with this lag, reanalysis is treated as retrospective weather context.
    frames = np.unique(((np.concatenate(cutoffs).astype('int64') - EPOCH) // STEP) - 1)
    time_block = 23386
    for chunk in np.unique(frames // time_block):
        selected = frames[frames // time_block == chunk]
        hours = np.frombuffer(Blosc().decode(download(f'time/{chunk}')), dtype='<i8')
        if not np.all(hours[selected % time_block] == selected * 6):
            raise ValueError('Archive time axis does not match the intended six-hour frames')
    raw_lat, raw_lon, raw_level = CONTEXT.map(axis, ('latitude', 'longitude', 'level'))
    raw_lon = (raw_lon + 180) % 360 - 180
    lat = np.flatnonzero((raw_lat >= 39) & (raw_lat <= 64))
    lon = np.flatnonzero((raw_lon >= -30) & (raw_lon <= 2))
    pressure = np.flatnonzero((raw_level >= 100) & (raw_level <= 500))
    lat = lat[np.argsort(raw_lat[lat])]
    lon = lon[np.argsort(raw_lon[lon])]
    pressure = pressure[np.argsort(raw_level[pressure])]
    time_width = 8
    chunks = frames // time_width
    plan = [(comp, chunk, frames[chunks == chunk], pressure, lon, lat, time_width)
            for comp in ('u', 'v') for chunk in np.unique(chunks)]
    wind = {k: np.empty((len(frames), len(pressure), len(lat), len(lon)), dtype='float32') for k in ('u', 'v')}
    sources = []
    for component, chosen, sliced, source in CONTEXT.map(read_chunk, plan):
        wind[component][np.searchsorted(frames, chosen)] = sliced
        sources.append(source)
    if any(not np.isfinite(data).all() for data in wind.values()):
        raise ValueError('Missing meteorological values in Atlantic subset')
    np.savez_compressed(args.directory / 'weather.npz', time_s=frames * STEP + EPOCH, latitude=raw_lat[lat],
                        longitude=raw_lon[lon], pressure_pa=raw_level[pressure] * 100, **wind)
    manifest = {'source': BASE, 'source_chunks_sha256': dict(sources), 'frames': len(frames),
                'weather_sha256': hashlib.sha256((args.directory / 'weather.npz').read_bytes()).hexdigest()}
    (args.directory / 'weather_sources.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'Joined {len(frames)} lagged ERA5 frames from {len(sources)} wind chunks.')


if __name__ == '__main__':
    main()
