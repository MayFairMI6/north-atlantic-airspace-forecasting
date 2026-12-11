"""PROCEDURAL. Check role transitions and evidence availability without API calls."""
import unittest
from .experiment import Experiment

class GateTest(unittest.TestCase):
    def test_team_only_sees_truth_after_both_predictions(self):
        e=Experiment("new_york_santa_maria","team")
        with self.assertRaises(ValueError):
            e.call("reveal_outcome",{})
        e.call("load_scenario",{})
        self.assertEqual(e.available(),["handoff"])
        e.call("handoff",{"message":"Check the two timestamps."})
        for age in (10,0):
            e.call("observe",{"age":age})
        e.call("handoff",{"message":"Both views have three reports."})
        result=e.call("forecast",{"age":0})
        self.assertEqual(set(result["methods"]),{"two_report_constant_velocity","source_residual_resampling","source_heading_aligned_flow"})
        with self.assertRaises(ValueError):
            e.call("reveal_outcome",{})
        e.call("forecast",{"age":10})
        e.call("reveal_outcome",{})
        scored=e.call("score",{"age":10})
        self.assertGreater(scored["methods"]["source_heading_aligned_flow"]["metrics"]["energy_score_km"],0)
        self.assertEqual(len(e.transfers),2)
        with self.assertRaises(ValueError):
            e.call("score",{"age":10})

if __name__=="__main__":
    unittest.main()
