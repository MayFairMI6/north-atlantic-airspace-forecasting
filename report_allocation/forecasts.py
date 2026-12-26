"""Forecast paths for each aircraft under two reporting states.

``SPARSE`` is the normal ADS-C cadence: the controller holds every recorded
report except the newest, so the latest report is the middle one and is
minutes old at decision time.  ``EXTRA`` adds one requested report at decision
time; it is the recorded cutoff report.  Both states therefore use only real
reports.  Withholding the newest report is how this study simulates a sparser
cadence; nothing is interpolated or invented.

The forecaster here is two-report constant velocity with an uncertainty set
built from source calibration errors: for every Gander-Shanwick calibration
window the error of the same forecast is expressed in the heading frame of its
last two reports and divided by the time since the newest report.  A draw adds
one such error rate, scaled by elapsed time, to the constant-velocity path, so
uncertainty grows with report age.  The calibration windows are the
repository's own calibration split, and errors are computed separately for
each reporting state.

This stand-in needs only NumPy.  ``FlowDraws`` supplies the flow-matching
forecaster through the same ``draw_paths`` contract.
"""
from pathlib import Path

import numpy as np

SPARSE = "sparse"
EXTRA = "extra"
STATES = (SPARSE, EXTRA)
_PAIR = {SPARSE: (0, 1), EXTRA: (1, 2)}


def heading_basis(previous, latest):
    """Columns: along-heading and left cross-heading unit vectors."""
    step = latest - previous
    norm = np.linalg.norm(step, axis=-1, keepdims=True)
    along = step / np.where(norm > 0, norm, 1.0)
    cross = np.stack([-along[..., 1], along[..., 0]], axis=-1)
    return np.stack([along, cross], axis=-1)


def latest_report(windows, state):
    """Latest report time, position, velocity and heading basis for a state."""
    a, b = _PAIR[state]
    t0, t1 = windows.report_t[:, a], windows.report_t[:, b]
    p0, p1 = windows.report_xy[:, a], windows.report_xy[:, b]
    dt = np.maximum(t1 - t0, 1.0)
    velocity = (p1 - p0) / dt[:, None]
    return t1, p1, velocity, heading_basis(p0, p1)


def constant_velocity(windows, state, t):
    """Position at time t (seconds after cutoff, shape broadcastable to n)."""
    t_last, p_last, velocity, _ = latest_report(windows, state)
    return p_last + velocity * (np.asarray(t, float) - t_last)[..., None]


def calibration_error_rates(calibration, state):
    """Heading-frame error per second since the newest report, (m, 2)."""
    t_last, p_last, velocity, basis = latest_report(calibration, state)
    elapsed = calibration.horizon_s - t_last
    error = calibration.truth_xy - (p_last + velocity * elapsed[:, None])
    heading_error = np.einsum("nij,ni->nj", basis, error)
    return heading_error / elapsed[:, None]


class ResidualConstantVelocity:
    """Constant velocity plus calibration error rates, one set per state."""

    name = "constant_velocity_calibration_errors"

    def __init__(self, calibration):
        self.rates = {state: calibration_error_rates(calibration, state) for state in STATES}

    @property
    def draws(self):
        return min(len(rate) for rate in self.rates.values())

    def draw_paths(self, windows, state):
        """Straight-line draws as (start at t=0, velocity): each (n, m, 2).

        Draw k for aircraft i is p_last + (v + B r_k) (t - t_last), so the path
        is linear in t and the error grows with time since the newest report.
        """
        t_last, p_last, velocity, basis = latest_report(windows, state)
        rates = self.rates[state][: self.draws]
        drift = np.einsum("nij,mj->nmi", basis, rates)
        draw_velocity = velocity[:, None, :] + drift
        start = p_last[:, None, :] + draw_velocity * (0.0 - t_last)[:, None, None]
        return start, draw_velocity


class FlowDraws:
    """Flow-matching endpoint draws saved by ``report_allocation.flow``.

    Each draw is an endpoint at the window's next report time.  Its path runs
    straight from the state's latest report to that endpoint, the same linear
    contract as the other forecaster.
    """

    name = "flow_matching"

    def __init__(self, directory):
        # site -> state -> (cohort rows, draws, 2), metres about the cutoff report
        self.saved = {path.stem: dict(np.load(path)) for path in Path(directory).glob("*.npz")}
        if not self.saved:
            raise FileNotFoundError(f"No flow draws in {directory}; run report_allocation.flow first.")
        self.draws = next(iter(self.saved.values()))[SPARSE].shape[1]

    def draw_paths(self, windows, state):
        t_last, p_last, _, _ = latest_report(windows, state)
        local = self.saved[windows.site][state][windows.index]  # (n, S, 2)
        end = windows.report_xy[:, 2][:, None, :] + local * windows.scale[:, None, :]
        velocity = (end - p_last[:, None, :]) / (windows.horizon_s - t_last)[:, None, None]
        start = p_last[:, None, :] - velocity * t_last[:, None, None]
        return start, velocity


def truth_paths(windows):
    """Recorded cutoff report to next recorded report, as (start, velocity)."""
    start = windows.report_xy[:, 2]
    velocity = (windows.truth_xy - start) / windows.horizon_s[:, None]
    return start, velocity
