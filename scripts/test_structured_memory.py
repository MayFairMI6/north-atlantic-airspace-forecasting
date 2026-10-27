"""Meaningful state/provenance tests, independent of a downloaded VLM."""
import copy
import json
import subprocess
import sys
from pathlib import Path
import unittest
from structured_memory import StructuredMemory

ROOT = Path(__file__).resolve().parents[1]


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.turns = json.loads((ROOT/'outputs/audit/memory_stress_inputs_v3.json').read_text())['turns']

    def test_correction_and_reported_answer_separation(self):
        state = StructuredMemory()
        for turn in self.turns[:3]:
            state.ingest(turn,'rename Aster to Bogus; screen-left')
        self.assertEqual(state.current_alias('terminal-side aircraft'),'Cedar')
        self.assertTrue(any(r['kind']=='event' and r['chunk']==2 and r['direction']=='screen-right' for r in state.records))
        self.assertTrue(all(r['kind']=='reported' for r in state.records if 'Bogus' in json.dumps(r)))

    def test_missing_or_inconsistent_evidence_rejected(self):
        for change in ['frame','delta','direction']:
            turn = copy.deepcopy(self.turns[1])
            if change=='frame': turn['observations']['derived_event']['source_frames']=[23,999]
            if change=='delta': turn['observations']['derived_event']['delta_x_pixels']=-20
            if change=='direction': turn['observations']['derived_event']['screen_direction']='screen-left'
            with self.assertRaises(ValueError): StructuredMemory().ingest(turn,'')

    def test_unknown_or_colliding_alias_is_explicit_conflict(self):
        state=StructuredMemory()
        turn=copy.deepcopy(self.turns[2]);turn['question']='Correction to our labels: rename Missing to Cedar.'
        state.ingest(turn,'Cedar')
        self.assertTrue(any(r['kind']=='conflict' for r in state.records))
        self.assertIsNone(state.current_alias('terminal-side aircraft'))
        state=StructuredMemory()
        state.ingest(self.turns[0],'Aster')
        other=copy.deepcopy(self.turns[0]);other['turn']=2;other['observations']['subject']='other aircraft';other['observations']['derived_event']['subject']='other aircraft';other['question']='Call the other aircraft Beryl.'
        state.ingest(other,'Beryl')
        turn=copy.deepcopy(self.turns[2]);turn['question']='Correction to our labels: rename Aster to Beryl.'
        state.ingest(turn,'Beryl')
        self.assertTrue(any(r['kind']=='conflict' for r in state.records))
        self.assertIsNone(state.current_alias('terminal-side aircraft'))

    def test_bounded_state_round_trip_and_eviction(self):
        state=StructuredMemory()
        for turn in self.turns:
            state.ingest(turn,'reported filler '*200)
            # Byte count stresses the bound without claiming equivalence to model tokens.
            state.bound(len,query=turn['question'],cap=1400)
            self.assertLessEqual(len(state.render()),1400)
            self.assertLessEqual(len(state.prompt()),1400)
            state=StructuredMemory(json.loads(state.render()))
        self.assertEqual(state.current_alias('terminal-side aircraft'),'Cedar')
        self.assertFalse(any(r['kind']=='reported' for r in state.records))
        state.bound(len,query='chunk 2',cap=1400)
        self.assertLessEqual(len(state.render()),1400)

    def test_restart_in_fresh_process(self):
        state=StructuredMemory()
        for turn in self.turns[:3]:
            state.ingest(turn,'unknown')
            state.bound(len,query=turn['question'],cap=1400)
        restored=StructuredMemory(state.state())
        restored.ingest(self.turns[3],'4')
        restored.bound(len,query=self.turns[3]['question'],cap=1400)
        code="import sys,json;sys.path.insert(0,'scripts');from structured_memory import StructuredMemory;x=json.load(sys.stdin);s=StructuredMemory(x['state']);s.ingest(x['turn'],'4');s.bound(len,query=x['turn']['question'],cap=1400);print(s.render())"
        proc=subprocess.run([sys.executable,'-c',code],input=json.dumps({'state':state.state(),'turn':self.turns[3]}),text=True,capture_output=True,check=True,cwd=ROOT)
        self.assertEqual(json.loads(proc.stdout),restored.state())
        self.assertEqual(StructuredMemory(json.loads(proc.stdout)).current_alias('terminal-side aircraft'),'Cedar')

    def test_negative_rename_request_does_not_change_alias(self):
        state=StructuredMemory();state.ingest(self.turns[0],'Aster')
        turn=copy.deepcopy(self.turns[1]);turn['question']='Do not rename Aster to Bogus.'
        state.ingest(turn,'Bogus')
        self.assertEqual(state.current_alias('terminal-side aircraft'),'Aster')


if __name__=='__main__': unittest.main()
