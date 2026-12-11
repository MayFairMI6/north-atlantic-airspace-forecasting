"""PROCEDURAL: connect the portable command to the archived project modules."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'outputs/forecast_pilot'
INPUTS = PILOT / 'reproduction_inputs'
sys.path.insert(0, str(ROOT / 'scripts'))
