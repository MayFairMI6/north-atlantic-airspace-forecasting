import copy
import json
from pathlib import Path
import unittest

from validate_cabin_probes import causal_turn, validate

ROOT = Path(__file__).resolve().parents[1] / 'outputs/audit/cabin_probes_v1'


class CabinPacketTests(unittest.TestCase):
    def setUp(self):
        self.inputs = json.loads((ROOT/'inference_inputs.json').read_text())
        self.labels = json.loads((ROOT/'reference_labels_offline.json').read_text())
        self.frames = json.loads((ROOT/'frame_manifest.json').read_text())

    def check(self):
        return validate(self.inputs, self.labels, self.frames)

    def test_prepared_packets_valid(self):
        self.assertEqual(self.check(), [])

    def test_answer_leak_rejected(self):
        self.inputs['episodes'][0]['turns'][0]['reference_answer'] = 'leaked'
        self.assertTrue(self.check())

    def test_future_frame_rejected(self):
        ep = self.inputs['episodes'][0]
        ep['turns'][0]['frames'][0] = copy.deepcopy(ep['turns'][5]['frames'][0])
        self.assertTrue(self.check())

    def test_delay_violation_rejected(self):
        record = self.labels['episodes'][0]['turns'][3]
        record['approved_evidence'] = copy.deepcopy(self.labels['episodes'][0]['turns'][2]['approved_evidence'])
        self.assertTrue(self.check())

    def test_one_turn_loader_hides_future(self):
        ep = self.inputs['episodes'][0]
        ep['turns'][5]['question'] = 'FUTURE_QUESTION_SENTINEL'
        packet = causal_turn(self.inputs, ep['episode_id'], 1)
        self.assertNotIn('FUTURE_QUESTION_SENTINEL', json.dumps(packet))
        self.assertEqual(len(packet['turn']['frames']), 4)
        packet['turn']['question'] = 'mutated'
        self.assertNotEqual(ep['turns'][0]['question'], 'mutated')


if __name__ == '__main__':
    unittest.main()
