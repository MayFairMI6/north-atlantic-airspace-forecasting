"""PROCEDURAL: bundle the local replay into an HTML document that opens offline."""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'outputs/forecast_pilot/airspace_replay_v1'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    document = (SOURCE / 'index.html').read_text()
    stylesheet = (SOURCE / 'style.css').read_text()
    controller = (SOURCE / 'app.js').read_text()
    renderer = (SOURCE / 'plots.js').read_text()
    module_import = "import { drawMap, drawAltitude, drawSeparation } from './plots.js';\n"
    if not controller.startswith(module_import):
        raise ValueError('Unexpected replay module structure')
    controller = controller.removeprefix(module_import)
    # Escape less-than signs so JSON cannot terminate its own script element.
    data = (SOURCE / 'data.json').read_text().replace('<', r'\u003c')
    document = document.replace('<link rel="stylesheet" href="style.css">', f'<style>\n{stylesheet}</style>')
    document = document.replace(
        '<script type="module" src="app.js"></script>',
        f'<script id="replay-data" type="application/json">{data}</script>\n'
        f'  <script type="module">\n{renderer}\n{controller}</script>',
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(document)


if __name__ == '__main__':
    main()
