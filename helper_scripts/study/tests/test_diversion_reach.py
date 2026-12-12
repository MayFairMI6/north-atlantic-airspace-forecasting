"""PROCEDURAL. Unit and route checks for the still-air reachability diagnostic."""
from pathlib import Path
import sys
import unittest

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from score_diversion_reach import ELLIPSOID, nearest, track_bounds


class DiversionGeometry(unittest.TestCase):
    def test_airport_and_known_distance(self):
        site=dict(lat=50.,lon=-35.)
        lon,lat,_=ELLIPSOID.fwd(site['lon'],site['lat'],90,100_000)
        actual=nearest(np.array([[site['lat'],site['lon']],[lat,lon]]),[site])
        np.testing.assert_allclose(actual,[0,100_000],atol=1e-6,rtol=0)

    def test_switching_nearest_site(self):
        sites=[dict(lat=0.,lon=-1.),dict(lat=0.,lon=1.)]
        # Each endpoint is at an airport, yet their midpoint is outside a 50 km disk.
        positions=np.array([[0.,-1.],[0.,1.]]).reshape(1,2,1,2)
        lower,upper=track_bounds(positions,sites)
        midpoint=nearest(np.array([[0.,0.]]),sites).item()
        self.assertEqual(lower.item(),0)
        self.assertGreater(midpoint,50_000)
        self.assertAlmostEqual(upper.item(),midpoint,places=5)

    def test_stationary_track_on_closed_disk(self):
        positions=np.array([[0.,1.],[0.,1.]]).reshape(1,2,1,2)
        lo,hi=track_bounds(positions,[dict(lat=0.,lon=0.)])
        self.assertEqual(lo.item(),hi.item())
        self.assertTrue((hi<=lo).all())


if __name__=='__main__':
    unittest.main()
