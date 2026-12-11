"""PROCEDURAL: render the preselected boundary-age case from archived results."""

import argparse
from dataclasses import dataclass
from math import cos, radians
from pathlib import Path

import matplotlib

matplotlib.use('Agg')

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import ConnectionPatch, Ellipse, Rectangle
from matplotlib.ticker import MaxNLocator
import numpy as np

from boundary_age_geometry import east_north_to_boundary_xy, lat_lon_to_boundary_xy
from score_boundary_age import (
    DEFAULT_DIRECTORY,
    baseline_predictions,
    file_hash,
    file_json,
    load_attempt,
    load_response,
    request_problem,
    response_prediction,
)

CASE_ID = 'gander_shanwick__p3__steady__E1__age10'
BASENAME = 'gander_shanwick_forecast_endpoints'
INK = '#13243a'
TRACK = '#135caa'
CV = '#ae5415'
FLOW = '#117563'
LUNA = '#8c3f84'
BOUNDARY = '#43556c'
GRID = '#dde4eb'


@dataclass(frozen=True)
class Endpoint:
    label: str
    color: str
    marker: str
    dashes: tuple
    score: dict

    @property
    def xy(self):
        return self.score['center_boundary_xy_km']


def read_case(directory):
    cases = file_json(directory / 'cases.json')
    case, = (case for case in cases['cases'] if case['case_id'] == CASE_ID)
    track_path = directory / 'tracks.json'
    if file_hash(track_path) != cases['provenance']['tracks_sha256']:
        raise ValueError('Track digest differs from the frozen case archive')
    tracks = file_json(track_path)
    track, = (track for track in tracks['tracks'] if track['flight_id'] == case['flight_id'])
    return cases, case, np.array(tracks['time_s']), np.array(track['states_lat_lon_fl'])


def read_endpoints(directory, archive, case, score_path):
    cv, = baseline_predictions(case, 'two_report_constant_velocity')
    flow, = (score for score in baseline_predictions(case, 'source_heading_aligned_flow') if score['seed'] == 17)
    request_id = case['request_ids']['concise']
    response, checksum, read_error = load_response(directory, request_id)
    _, attempt_error = load_attempt(directory, request_id, archive['request_sha256'][request_id])
    error = read_error or attempt_error or request_problem(directory, request_id, response, archive)
    if error:
        raise ValueError(f'Cannot plot the fixed case {request_id}: {error}')
    luna, error = response_prediction(case, response)
    if error:
        raise ValueError(f'Cannot plot the fixed case {request_id}: {error}')

    if score_path.exists():
        scored, = (row for row in file_json(score_path) if row['case_id'] == CASE_ID)
        scored_response = scored['methods']['concise']
        if (scored_response['response_sha256'] != checksum or scored_response['request_id'] != request_id
                or len(scored_response['predictions']) != 1):
            raise ValueError('Figure and scoring archive refer to different responses')
        saved = scored_response['predictions'][0]
        if saved.keys() != luna.keys():
            raise ValueError('Figure and scoring archive have different forecast fields')
        for field, value in luna.items():
            # Transcendental and distance functions can differ by a few last bits
            # across Python builds. Preserve exact flags, IDs, and response digests.
            if isinstance(value, bool):
                matches = saved[field] is value
            else:
                matches = (np.shape(saved[field]) == np.shape(value)
                           and np.allclose(saved[field], value, rtol=1e-14, atol=1e-12))
            if not matches:
                raise ValueError(f'Plotted forecast differs from scored field: {field}')

    return (Endpoint('Constant velocity', CV, 's', (7, 3), cv),
            Endpoint('Heading-aligned flow (seed 17)', FLOW, '^', (3, 3), flow),
            Endpoint('GPT-6 Luna (concise)', LUNA, 'x', (1, 3), luna))


def style_axis(ax):
    ax.set_aspect('equal', adjustable='box')
    ax.set_axisbelow(True)
    ax.grid(color=GRID, linewidth=0.75)
    ax.tick_params(color=BOUNDARY, labelcolor=BOUNDARY, labelsize=9, length=3)
    for edge in ax.spines.values():
        edge.set_color(BOUNDARY)
        edge.set_linewidth(0.9)
    ax.set_xlabel('East of boundary meridian (km)', labelpad=6)
    ax.set_ylabel('North of 53° N (km)', labelpad=6)


def plot_endpoint(ax, estimate, zoom=False):
    x, y = estimate.xy
    size = {'s': 10, '^': 8, 'x': 7}[estimate.marker] if zoom else 5
    ax.plot(x, y, linestyle='none', marker=estimate.marker, color=estimate.color,
            markersize=size, markeredgewidth=1.6, markerfacecolor='none', zorder=6)


def render(case, times, states, estimates):
    indices = {t: idx for idx, t in enumerate(times)}
    report_indices = [indices[m * 60] for m in case['report_minutes']]
    report_end, issue, end = report_indices[-1], indices[case['issue_min'] * 60], indices[case['target_min'] * 60]
    np.testing.assert_allclose(states[report_indices, :2], case['report_lat_lon'], rtol=0, atol=1e-9)
    np.testing.assert_allclose(states[end, :2], case['truth_lat_lon'], rtol=0, atol=1e-9)
    flight_level = states[report_end, 2]

    # All map points are in the boundary equirectangular frame, while the
    # scored radius is circular in the frame at the last report's latitude.
    xy = np.array([lat_lon_to_boundary_xy(case, state[:2]) for state in states[:end + 1]])
    target = xy[end]
    np.testing.assert_allclose(target, case['truth_boundary_xy_km'], rtol=0, atol=1e-9)
    for estimate in estimates:
        np.testing.assert_allclose(estimate.xy, east_north_to_boundary_xy(case, estimate.score['center_east_north_km']),
                                   rtol=0, atol=1e-9)
    luna = estimates[-1]
    vertical_radius = luna.score['radius80_km']
    horizontal_radius = vertical_radius * cos(radians(case['boundary_lat_deg'])) / cos(radians(case['origin_lat_lon'][0]))
    east, north = luna.xy
    zoom_points = np.array([target, *(estimate.xy for estimate in estimates),
                            (east - horizontal_radius, north - vertical_radius),
                            (east + horizontal_radius, north + vertical_radius)])
    lower, upper = zoom_points.min(axis=0), zoom_points.max(axis=0)
    center = (lower + upper) / 2
    zoom_span = max(max(upper - lower) + 20, 76)
    zoom_left, zoom_bottom = center - zoom_span / 2
    zoom_right, zoom_top = center + zoom_span / 2

    settings = {'font.family': 'DejaVu Sans', 'font.size': 11, 'axes.labelcolor': INK,
                'text.color': INK, 'pdf.fonttype': 42}
    with plt.rc_context(settings):
        fig, (main, zoom) = plt.subplots(1, 2, figsize=(13.8, 6.2), gridspec_kw={'width_ratios': (2.55, 1)})
        fig.subplots_adjust(left=0.075, right=0.925, top=0.81, bottom=0.26, wspace=0.15)
        fig.text(0.5, 0.946, 'Forecasting across the Gander–Shanwick boundary',
                 ha='center', fontsize=22, fontweight='bold', family='DejaVu Serif')
        fig.text(0.5, 0.893,
                 f'Last report {flight_level * 100:,.0f} ft (FL{flight_level:03.0f})  ·  '
                 f'{case["age_min"]} min old at issue  ·  Target {case["target_min"] - case["issue_min"]} min after issue',
                 ha='center', fontsize=12.5, color=BOUNDARY)
        style_axis(main)
        style_axis(zoom)
        zoom.yaxis.tick_right()
        zoom.yaxis.set_label_position('right')
        main.set_title('Track and forecasts', loc='left', fontsize=12, fontweight='bold', pad=9)
        zoom.set_title('Endpoints (zoom)', loc='left', fontsize=12, fontweight='bold', pad=9)
        main.xaxis.set_major_locator(MaxNLocator(8))
        main.yaxis.set_major_locator(MaxNLocator(5))
        zoom.xaxis.set_major_locator(MaxNLocator(5))
        zoom.yaxis.set_major_locator(MaxNLocator(5))
        main.set(
            xlim=(min(xy[:, 0]) - 20, max(zoom_right, max(zoom_points[:, 0])) + 16),
            ylim=(min(zoom_bottom, min(xy[:, 1])) - 25, max(zoom_top, max(xy[:, 1])) + 66),
        )
        zoom.set(xlim=(zoom_left, zoom_right), ylim=(zoom_bottom, zoom_top))

        main.axvline(0, color=BOUNDARY, linewidth=1.5, linestyle=':', zorder=2)
        for x, name in [(0.5 * main.get_xlim()[0], 'Gander FIR'), (0.5 * main.get_xlim()[1], 'Shanwick FIR')]:
            main.text(x, 0.94, name, transform=main.get_xaxis_transform(),
                      va='top', ha='center', fontsize=11, fontweight='bold')
        main.plot(*xy[report_indices].T, 'o-', color=TRACK, linewidth=2, markersize=5, zorder=4)
        main.plot(*xy[report_end:].T, color=TRACK, linestyle=(0, (4, 3)), linewidth=1.8, zorder=3)
        main.plot(*xy[issue], marker='o', markersize=5, markerfacecolor='white', markeredgecolor=TRACK, zorder=4)
        report_labels = [f'{m} min' for m in case['report_minutes']]
        issue_label = f'Issue · {case["issue_min"]} min'
        for idx, label in zip((*report_indices, issue), (*report_labels, issue_label), strict=True):
            main.annotate(label, xy[idx], xytext=(0, -14), textcoords='offset points',
                          ha='center', va='top', color=TRACK, fontsize=9)
        for estimate in estimates:
            color, dashes = estimate.color, estimate.dashes
            main.plot(*np.array([xy[report_end], estimate.xy]).T,
                      color=color, linestyle=(0, dashes), linewidth=1.55, zorder=3)
            for ax in (main, zoom):
                plot_endpoint(ax, estimate, zoom=ax is zoom)

        for ax in (main, zoom):
            ax.plot(*target, linestyle='none', marker='D', markersize=6.5,
                    markerfacecolor=TRACK, markeredgecolor='white', markeredgewidth=0.8, zorder=7)
            ax.add_patch(Ellipse(luna.xy, horizontal_radius * 2, vertical_radius * 2,
                                 facecolor='none', edgecolor=LUNA, linestyle=(0, (4, 3)), linewidth=1.0, zorder=2))

        main.add_patch(Rectangle((zoom_left, zoom_bottom), zoom_span, zoom_span, fill=False,
                                 edgecolor='#8694a3', linewidth=0.9, zorder=2))
        for source_y, inset_y in [(zoom_bottom, 0), (zoom_top, 1)]:
            fig.add_artist(ConnectionPatch((zoom_right, source_y), (0, inset_y),
                                           coordsA=main.transData, coordsB=zoom.transAxes,
                                           color='#a0adba', linewidth=0.8, zorder=1))

        legend = [
            Line2D([], [], color=TRACK, marker='o', markersize=5, label='Available reports'),
            Line2D([], [], color=TRACK, linestyle=(0, (4, 3)), label='Simulator track after last report'),
            Line2D([], [], color=TRACK, marker='D', linestyle='none', markersize=6, label='Simulator target · 30 min'),
            Line2D([], [], color=BOUNDARY, linestyle=':', label='Boundary meridian'),
            *(Line2D([], [], color=item.color, marker=item.marker, markerfacecolor='none',
                     linestyle=(0, item.dashes), label=item.label) for item in estimates),
            Line2D([], [], color=LUNA, linestyle=(0, (4, 3)), label='Luna stated 80% disk'),
        ]
        # A column-major Matplotlib legend needs interleaving to preserve row order.
        handles = [legend[i] for i in (0, 4, 1, 5, 2, 6, 3, 7)]
        fig.legend(handles=handles,
                   loc='lower center', bbox_to_anchor=(0.5, 0.084), ncol=4, frameon=False, columnspacing=1.7,
                   handlelength=2.65, fontsize=10.1)
        fig.text(0.075, 0.052,
                 'Bluebird simulation · eastbound E1 · steady wind · profile 3   |   Dashed forecast lines connect the '
                 'last report to endpoint estimates.', fontsize=9, color=BOUNDARY)
        return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--scores', type=Path, help='Window scores from this reproduction')
    args = parser.parse_args()
    output = args.output or args.directory
    archive, case, times, states = read_case(args.directory)
    if args.scores is not None and not args.scores.is_file():
        raise ValueError('Requested score archive is missing')
    estimates = read_endpoints(args.directory, archive, case, args.scores or args.directory / 'scores.json')
    fig = render(case, times, states, estimates)
    output.mkdir(parents=True, exist_ok=True)
    fig.savefig(output / f'{BASENAME}.png', dpi=220)
    fig.savefig(output / f'{BASENAME}.pdf', metadata={'CreationDate': None, 'Title': 'Gander–Shanwick forecast endpoints'})
    plt.close(fig)
    print(f'{CASE_ID}: target boundary-frame xy {case["truth_boundary_xy_km"]}')
    for estimate in estimates:
        print(f'{estimate.label}: boundary-frame xy {estimate.xy}; radius {estimate.score["radius80_km"]} km')


if __name__ == '__main__':
    main()
