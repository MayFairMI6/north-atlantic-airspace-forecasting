"""Recorded ADS-C forecast windows in one flat frame per site.

Each window is one aircraft from the repository's frozen cohorts: three
measured position reports (the newest at the window's cutoff), its pressure
altitude and the first later report, used as the truth endpoint.

Sources inside a directory prepared by ``helper_scripts/prepare_study.py``:

* in-region: ``outputs/forecast_pilot/nat_boundaries_v1/held_out_positions.npz``
  (Gander-Shanwick, 2023; never used for fitting or calibration);
* shifted: ``outputs/forecast_pilot/oceanic_confirmation_2025/target_positions.npz``
  (Santa Maria-Shanwick, 2025);
* calibration: ``outputs/forecast_pilot/nat_boundaries_v1/calibration_positions.npz``
  (Gander-Shanwick, the repository's source calibration split).

Positions in the cohorts are east/north metres about each window's own cutoff
report (``origin_lat_lon_ft``).  Comparing aircraft needs one shared frame, so
every window is moved into an equirectangular frame centred on the site's mean
latitude.  Over the few hundred kilometres between aircraft in one snapshot
the scale error of that frame is well under one percent.
"""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

EARTH_RADIUS_M = 6371008.8
FT_PER_LEVEL = 1000.0

SITES = {
    "gander_shanwick": "outputs/forecast_pilot/nat_boundaries_v1/held_out_positions.npz",
    "santa_maria_shanwick": "outputs/forecast_pilot/oceanic_confirmation_2025/target_positions.npz",
}
CALIBRATION = "outputs/forecast_pilot/nat_boundaries_v1/calibration_positions.npz"


@dataclass(frozen=True)
class Windows:
    """Arrays for n windows in one site frame (metres, seconds, feet)."""

    site: str
    report_t: np.ndarray      # (n, 3) report times, cutoff report at 0
    report_xy: np.ndarray     # (n, 3, 2) report positions in the site frame
    altitude_ft: np.ndarray   # (n,)
    horizon_s: np.ndarray     # (n,) time from cutoff to the next recorded report
    truth_xy: np.ndarray      # (n, 2) next recorded report
    cutoff_utc_s: np.ndarray  # (n,)
    index: np.ndarray = None  # (n,) row in the source cohort file; keys saved forecast draws
    scale: np.ndarray = None  # (n, 2) local east/north metres to site-frame metres

    def __len__(self):
        return len(self.horizon_s)

    @property
    def utc_day(self):
        return np.floor(self.cutoff_utc_s / 86400).astype(int)

    @property
    def hour_of_day(self):
        return (self.cutoff_utc_s % 86400) / 3600.0

    def subset(self, index):
        index = np.asarray(index)
        return Windows(self.site, self.report_t[index], self.report_xy[index],
                       self.altitude_ft[index], self.horizon_s[index],
                       self.truth_xy[index], self.cutoff_utc_s[index], self.index[index], self.scale[index])


def to_site_frame(origin_lat_lon, local_en, lat0_deg):
    """Move east/north metres about each origin into one equirectangular frame."""
    lat = np.radians(origin_lat_lon[:, 0])
    lon = np.radians(origin_lat_lon[:, 1])
    k = np.cos(np.radians(lat0_deg))
    base = np.stack([lon * EARTH_RADIUS_M * k, lat * EARTH_RADIUS_M], axis=-1)
    # Local east metres shrink with cos(latitude); rescale to the frame's cos(lat0).
    scale = np.stack([k / np.cos(lat), np.ones_like(lat)], axis=-1)
    shape = (len(base),) + (1,) * (local_en.ndim - 2) + (2,)
    return base.reshape(shape) + local_en[..., :2] * scale.reshape(shape)


def load_npz(path, site, lat0_deg=None):
    data = {key: value for key, value in np.load(path, allow_pickle=False).items()}
    origin = data["origin_lat_lon_ft"]
    if lat0_deg is None:
        lat0_deg = float(np.mean(origin[:, 0]))
    reports = to_site_frame(origin, data["positions_m"], lat0_deg)
    truth = to_site_frame(origin, data["target_m"][:, None, :], lat0_deg)[:, 0]
    east = np.cos(np.radians(lat0_deg)) / np.cos(np.radians(origin[:, 0]))
    scale = np.stack([east, np.ones_like(east)], axis=-1)
    return Windows(site, data["history_time_s"].astype(float), reports,
                   origin[:, 2].astype(float), data["horizon_s"].astype(float),
                   truth, data["cutoff"].astype(float), np.arange(len(truth)), scale)


def load_site(study, site):
    return load_npz(Path(study) / SITES[site], site)


def load_calibration(study):
    return load_npz(Path(study) / CALIBRATION, "gander_shanwick_calibration")
