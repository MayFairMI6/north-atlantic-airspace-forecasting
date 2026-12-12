"""PROCEDURAL. Reproduce the saved equal-side detour scores and verify paired prefixes."""
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forecast_agents.storm_bypass import read, score, NORTH, SOUTH


class TestBypass(unittest.TestCase):
    def test_common_histories_and_geometry(self):
        for weather, branches in read('targets.json').items():
            self.assertTrue(branches['filed']['intersects'])
            for side in (NORTH,SOUTH):
                self.assertEqual(branches[side]['prefix_sha256'], read('prefix.json')[weather]['prefix_sha256'])
                self.assertFalse(branches[side]['intersects'])
                self.assertGreater(branches[side]['min_clearance_km'],0)
                self.assertGreater(branches[side]['segments_checked'],0)

    def test_offline_scores(self):
        rows=score(read('targets.json'),read('predictions.json'),read('protocol.json'))
        self.assertEqual(rows,read('results.json')['rows'])
        self.assertEqual(len(rows),8)
        for row in rows:
            self.assertGreaterEqual(row['hazard_only_energy_m'],0)


if __name__=='__main__':
    unittest.main()
