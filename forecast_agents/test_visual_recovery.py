"""PROCEDURAL. Check replacement authorization and preservation of interrupted receipts."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from .map_reading import reading_request_id, write, digest

class RecoveryTests(unittest.TestCase):
    def test_approved_pending_dispatch_preserves_original_and_rejects_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory); case,model,condition="V11","gpt-6.2-astra","numeric"
            key=f"visual-v1:{case}:{model}:{condition}"
            self.assertEqual(reading_request_id(p,case,model,condition),key)
            original=p/"runs"/case/model/condition/"api"/(hashlib.sha256(key.encode()).hexdigest()+".json")
            write(original,{"status":"pending","output":None,"provider_calls":[{"status":"pending"}]})
            record={"replacements":{key:{"original_receipt_sha256":digest(original),"replacement_id":key+":recovery1"}}}
            write(p/"interruption_recovery.json",record)
            self.assertEqual(reading_request_id(p,case,model,condition),key+":recovery1")
            self.assertEqual(reading_request_id(p,"V02",model,condition),"visual-v1:V02:"+model+":"+condition)
            write(original,{"status":"completed","output":{"result":"late original"},"provider_calls":[{"response_id":"resp_1"}]})
            with self.assertRaises(ValueError):reading_request_id(p,case,model,condition)

if __name__=="__main__":
    unittest.main()
