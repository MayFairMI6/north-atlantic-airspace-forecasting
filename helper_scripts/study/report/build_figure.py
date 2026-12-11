"""PROCEDURAL: render departure coverage directly from the frozen region audit."""

import argparse
import json
from pathlib import Path

from reportlab.pdfgen import canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = json.loads(args.results.read_text())
    width, height = 253, 137
    plot = canvas.Canvas(str(args.output), pagesize=(width, height))
    left, bottom, plot_width, plot_height = 34, 36, 207, 93

    def position(seconds, fraction):
        return left + plot_width * (seconds - 5) / 25, bottom + plot_height * fraction

    plot.setFont('Helvetica', 8)
    for percent in (0, 20, 40, 60, 80, 100):
        y = position(5, percent / 100)[1]
        plot.setStrokeColorRGB(.4, .44, .46) if percent == 80 else plot.setStrokeColorRGB(.86, .88, .89)
        plot.setLineWidth(.8 if percent == 80 else .5)
        plot.setDash(2, 2) if percent == 80 else plot.setDash()
        plot.line(left, y, left + plot_width, y)
        plot.setFillColorRGB(.16, .21, .24)
        plot.drawRightString(left - 4, y - 2, str(percent))
    plot.setDash()
    for seconds in result['horizons_seconds']:
        x, _ = position(seconds, 0)
        plot.drawCentredString(x, bottom - 11, str(seconds))
    plot.drawCentredString(left + plot_width / 2, bottom - 22, 'Forecast horizon (s)')
    plot.saveState()
    plot.translate(9, bottom + plot_height / 2)
    plot.rotate(90)
    plot.drawCentredString(0, 0, 'Observed coverage (%)')
    plot.restoreState()

    for airport, name, color, dash, x_legend in [
        ('jfk', 'JFK departures', (.03, .31, .48), (), 34),
        ('heathrow', 'Heathrow departures', (.58, .22, .09), (3, 2), 131),
    ]:
        series = result['airports'][airport]['phases']['departure_proxy']['methods']['jfk_flow_disk']['coverage']
        points = [position(seconds, fraction) for seconds, fraction in zip(result['horizons_seconds'], series)]
        plot.setStrokeColorRGB(*color)
        plot.setFillColorRGB(*color)
        plot.setLineWidth(1.25)
        plot.setDash(*dash)
        trace = plot.beginPath()
        trace.moveTo(*points[0])
        for x, y in points[1:]:
            trace.lineTo(x, y)
        plot.drawPath(trace)
        plot.line(x_legend, 6, x_legend + 13, 6)
        plot.setDash()
        for x, y in points:
            plot.circle(x, y, 1.6, stroke=0, fill=1)
        plot.setFillColorRGB(.16, .21, .24)
        plot.drawString(x_legend + 17, 3, name)
    plot.showPage()
    plot.save()


if __name__ == '__main__':
    main()
