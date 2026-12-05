"""PROCEDURAL. Offline regression checks for the visual gate's decision rules."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import map_reading as mr

class GateTests(unittest.TestCase):
    def make_rows(self,counts):
        rows=[]
        for model,n in counts.items():
            for i in range(12):
                for mode in mr.CONDITIONS:
                    rows.append(dict(case_id=f"V{i+1:02}",model=model,condition=mode,status="completed",
                                     correct=i<n,output={"future_turn":"not_identifiable"},
                                     result_sha256=hashlib.sha256(f"{model}{mode}{i}".encode()).hexdigest()))
        return rows

    def check(self,a,l,flag=False):
        rows=self.make_rows(dict(zip(mr.MODELS,[a,l])))
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)
            mr.write(path/"protocol.json",{})
            mr.write(path/"scores.json",rows)
            flags={m:[] for m in mr.MODELS}
            if flag:
                flags["gpt-6.2-astra"]=[{"case_id":"V01","condition":"numeric","evidence":"future observed"}]
            mr.write(path/"evidence_review.json",{
                "scores_sha256":mr.digest(path/"scores.json"),"unsupported_future_claims":flags,
                "reviewed_responses":[{k:r[k] for k in ("case_id","model","condition","result_sha256")} for r in rows]})
            with patch.object(mr,"score",return_value=rows):
                return mr.apply_gate(path)["selected_model"]

    def test_one_model_passes(self):
        self.assertEqual(self.check(10,9),"gpt-6.2-astra")
        self.assertEqual(self.check(9,10),"gpt-6-luna")

    def test_tie_and_both_fail(self):
        self.assertEqual(self.check(12,12),"gpt-6-luna")
        self.assertIsNone(self.check(9,9))

    def test_future_claim_outside_sequence_disqualifies(self):
        self.assertEqual(self.check(12,10,True),"gpt-6-luna")
