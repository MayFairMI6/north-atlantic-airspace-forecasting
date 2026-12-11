"""PROCEDURAL: render North Atlantic replay evidence in the approved sector display."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator
import numpy as np

from .visual_frames import visible_frame


NAVY = "#0c1523"
GRID = "#27374a"
EDGE = "#68778b"
INK = "#e5eaf1"
MUTED = "#bec7d4"
MERIDIAN = "#b6bfcd"
FONT = "DejaVu Sans Mono"
SCALE_KM = 25
METHOD_STYLES = {
    "two_report_constant_velocity": ("#ffb000", (0, (7, 4)), "s"),
    "source_residual_resampling": ("#efb9f4", (0, (1.15, 2.15)), "x"),
    "source_heading_aligned_flow": ("#42e6cb", "solid", "^"),
}
CANDIDATE_STYLES = (*METHOD_STYLES.values(), ("#8cc8ff", (0, (6, 2.5, 1.5, 2.5)), "d"))


def _clock(s):
    minutes, seconds = divmod(s, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def _checked_extent(view):
    left, right, bottom, top = view["camera_km"]
    points = [(a["east_km"], a["north_km"]) for a in view["aircraft"]]
    for item in view["regions"]:
        x, y = item["center_east_km"], item["center_north_km"]
        points.extend([(x - item["east_radius_km"], y - item["radius_km"]),
                       (x + item["east_radius_km"], y + item["radius_km"])])
    if not all(left < x < right and bottom < y < top for x, y in points):
        raise ValueError(f"Replay marks exceed the fixed camera in {view['case_id']}/{view['frame_id']}")
    return left, right, bottom, top


def _add_sector_annotations(ax, view, extent):
    left, right, bottom, top = extent
    meridian = view["boundary_east_km"]
    for side, x in (("west", (left + meridian) / 2), ("east", (meridian + right) / 2)):
        ax.text(x, top - 15, view["boundary_labels"][side].upper(), color=MUTED,
                fontsize=12, ha="center", va="top", zorder=4)
    ax.annotate("N", xy=(0.026, 0.897), xytext=(0.026, 0.968), xycoords="axes fraction",
                ha="center", va="top", color=INK, fontsize=12,
                arrowprops={"arrowstyle": "<-", "color": INK, "lw": 1.2}, zorder=4)

    scale_right = right - 11
    scale_y = bottom + 11
    ax.plot([scale_right - SCALE_KM, scale_right], [scale_y, scale_y], color=INK, linewidth=1.25, zorder=4)
    for x in (scale_right - SCALE_KM, scale_right):
        ax.plot([x, x], [scale_y - 2.5, scale_y + 2.5], color=INK, linewidth=1.25, zorder=4)
    ax.text(scale_right - SCALE_KM / 2, scale_y + 4, f"{SCALE_KM} km", ha="center", va="bottom",
            color=INK, fontsize=10, zorder=4)


def _add_regions(ax, view):
    handles = []
    # Anchor each dash pattern on the end nearest the meridian. A dash gap
    # should not hide the decisive part of a close but readable intersection.
    theta = np.linspace(0, 2 * np.pi, 721)
    for index, item in enumerate(view["regions"]):
        color, dash, marker = METHOD_STYLES.get(item["region_id"], CANDIDATE_STYLES[index % len(CANDIDATE_STYLES)])
        x, y = item["center_east_km"], item["center_north_km"]
        meridian_direction = -1 if x >= view["boundary_east_km"] else 1
        ring_x = x + meridian_direction * item["east_radius_km"] * np.cos(theta)
        ring_y = y + item["radius_km"] * np.sin(theta)
        ax.plot(ring_x, ring_y, color=color, linestyle=dash, linewidth=1.35, zorder=5)
        ax.plot(x, y, color=color, marker=marker, markerfacecolor="none", markeredgewidth=1.3,
                markersize=5.4, linestyle="none", zorder=6)
        handles.append(Line2D([], [], color=color, linestyle=dash, linewidth=1.4, label=item["label"]))
    if handles:
        legend = ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.011, 0.017), borderaxespad=0,
                           fontsize=9.6, labelcolor=INK, facecolor=NAVY, edgecolor=EDGE, framealpha=1,
                           fancybox=False, handlelength=3.0, handletextpad=0.9, labelspacing=0.30, borderpad=0.55)
        legend.get_frame().set_linewidth(0.7)


def _add_aircraft(ax, view):
    _, right, _, top = view["camera_km"]
    for aircraft in view["aircraft"]:
        x, y = aircraft["east_km"], aircraft["north_km"]
        dx = -13 if x > right - 45 else 13
        dy = -12 if y > top - 20 else 12
        ax.plot(x, y, color=INK, marker="s", markerfacecolor=NAVY, markeredgewidth=1.35,
                markersize=5.6, linestyle="none", zorder=8)
        ax.annotate(aircraft["aircraft_id"], xy=(x, y), xytext=(dx, dy), textcoords="offset points",
                    ha="left" if dx > 0 else "right", va="bottom" if dy > 0 else "top", fontsize=10, color=INK, zorder=9,
                    arrowprops={"arrowstyle": "-", "lw": 0.8, "color": INK, "shrinkA": 1, "shrinkB": 4},
                    bbox={"facecolor": NAVY, "edgecolor": "none", "pad": 1.25})


def render_frame(case, frame_id, path):
    """Write one control-safe PNG with no observations outside the selected frame."""
    view = visible_frame(case, frame_id)
    extent = _checked_extent(view)
    path = Path(path)
    if path.suffix.lower() != ".png":
        raise ValueError("Replay frames are PNG images")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".pending")
    theme = {"font.family": FONT, "text.color": INK, "axes.labelcolor": INK, "axes.titlecolor": INK,
             "figure.facecolor": NAVY, "savefig.facecolor": NAVY, "axes.facecolor": NAVY,
             "xtick.color": INK, "ytick.color": INK, "axes.edgecolor": EDGE, "savefig.transparent": False,
             "lines.solid_capstyle": "butt"}
    with plt.rc_context(theme):
        fig = plt.figure(figsize=(13, 8.8), dpi=132)
        try:
            ax = fig.add_axes((0.084, 0.120, 0.891, 0.793))
            left, right, bottom, top = extent
            ax.set(xlim=(left, right), ylim=(bottom, top), aspect="equal", adjustable="box")
            ax.xaxis.set_major_locator(MultipleLocator(40))
            ax.yaxis.set_major_locator(MultipleLocator(40))
            ax.tick_params(labelsize=10.8, length=4.5, width=0.85, pad=5)
            ax.set_xlabel("Easting (km)", fontsize=12, labelpad=8)
            ax.set_ylabel("Northing (km)", fontsize=12, labelpad=11)
            ax.grid(color=GRID, linewidth=0.68, zorder=0)
            ax.set_axisbelow(True)
            for edge in ax.spines.values():
                edge.set_linewidth(0.9)
            ax.axvline(view["boundary_east_km"], color=MERIDIAN, linestyle=(0, (5, 3)), linewidth=1.15, zorder=3)
            _add_sector_annotations(ax, view, extent)
            _add_regions(ax, view)
            _add_aircraft(ax, view)

            boundary = " / ".join(view["boundary_labels"][side].upper() for side in ("west", "east"))
            fig.text(0.020, 0.966, boundary, fontsize=13, ha="left", va="top")
            fig.text(0.983, 0.966, _clock(view["clock_s"]), fontsize=13, ha="right", va="top")
            fig.savefig(temporary, format="png", dpi=fig.dpi, metadata={"Software": "FlowATC"})
            temporary.replace(path)
        finally:
            plt.close(fig)
    return path
