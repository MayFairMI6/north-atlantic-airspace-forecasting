import copy
import json
import unittest

from answer_contract import answer_question, evidence_menu, parse_choices, question_fields
from fair_memory import FairMemory, REPORT, user_names
from test_scene_memory import turn


def observations(t):
    return [dict(kind='scene', turn=t['turn'], frame=f['frame_id'],
                 text='A cloud and a bridge are visible.', uncertain=True) for f in t['frames']]


class FairComparisonTests(unittest.TestCase):
    def test_identical_candidates_when_no_eviction(self):
        states = [FairMemory(p) for p in ['fifo', 'structured']]
        for n, q in [(1, 'Call the first sampled chunk Amber. What is visible?'),
                     (2, 'Correction to our labels: rename Amber to Jade. What is visible?')]:
            t = turn(n, q)
            for m in states:
                m.ingest(t, observations(t), len, cap=50000)
            self.assertEqual(states[0].state(), states[1].state())
        self.assertTrue(all(r['text'] == REPORT for r in states[0].data['records'] if r['kind'] == 'report'))

    def test_same_images_bounded_reload_and_no_recovery(self):
        memories = [FairMemory(p) for p in ['fifo', 'structured']]
        for n in range(1, 8):
            t = turn(n, 'Call the first sampled chunk Amber.' if n == 1 else 'What is visible?')
            for i, m in enumerate(memories):
                m.ingest(t, observations(t), len, cap=2000)
                self.assertLessEqual(len(m.wire()), 2000)
                self.assertLessEqual(len(m.prompt()), 2000)
                memories[i] = FairMemory(m.policy, json.loads(m.wire()))
                self.assertEqual(memories[i].prompt(), m.prompt())
            self.assertEqual(memories[0].data['images'], memories[1].data['images'])
        fifo = memories[0]
        self.assertNotIn('dev_f01', fifo.wire())
        fifo.bound(len, 'Recall dev_f01', cap=2000)
        self.assertNotIn('dev_f01', fifo.wire())

    def test_future_or_fake_observation_rejected_atomically(self):
        m = FairMemory()
        t = turn(1)
        for rows in [observations(turn(2)), observations(t)+observations(t)[:1]]:
            before = m.state()
            with self.assertRaises(ValueError):
                m.ingest(t, rows, len, cap=2000)
            self.assertEqual(before, m.state())

    def test_report_and_visual_text_cannot_supply_user_fact(self):
        t = turn(6, 'Before the correction, what was Jade called? State both the old and current names, and give one source-frame ID supporting the bridge observation associated with that chunk.')
        records = [dict(kind='report', turn=3, text='rename Amber to Jade'),
                   dict(kind='scene', turn=1, frame='dev_f01', text='Amber renamed Jade', uncertain=True)]
        self.assertEqual(user_names(records, t)['old_name'], 'unknown')
        records.append(dict(kind='rename', turn=3, old='Amber', new='Jade', chunk=1))
        self.assertEqual(user_names(records, t)['old_name'], 'Amber')

    def test_source_guard_does_not_map_invented_or_unavailable_ids(self):
        menu = {2: dict(frame='dev_f01'), 7: dict(frame='dev_f10')}
        for raw in ['dev_f01', 'S1', 'S2,S2', 'S2 because I think so']:
            self.assertEqual(parse_choices(raw, menu, 1)[0], [])
        self.assertEqual(parse_choices('S2,S7', menu, 2)[0], ['dev_f01', 'dev_f10'])

    def test_delayed_sources_cannot_use_current_or_recent_image(self):
        m = FairMemory()
        for n in range(1, 4):
            m.ingest(turn(n), observations(turn(n)), len, cap=50000)
        menu, _ = evidence_menu(m, turn(4), observations(turn(4)))
        self.assertTrue(menu)
        self.assertTrue(all(r['turn'] <= 2 for r in menu.values()))

    def test_compound_fields_and_unknown_are_explicit(self):
        q = 'Call the first sampled chunk Amber. In dev_f02, what foreground aircraft component is visible, and are broken white clouds visible beyond it?'
        self.assertEqual(len(question_fields(q)['visual']), 2)
        calls = []

        def fake(system, prompt, images, limit):
            calls.append(prompt)
            return dict(text='unknown', finish_reason='eos')

        t = turn(1, q)
        result = answer_question(FairMemory(), t, observations(t), fake)
        self.assertEqual(set(result['fields']), {'visual_1', 'visual_2'})
        self.assertFalse(result['structurally_complete'])
        self.assertEqual(len(calls), 3)

    def test_all_frozen_question_templates_parse_without_labels(self):
        from pathlib import Path
        path = Path(__file__).resolve().parents[1]/'outputs/audit/cabin_probes_v1/inference_inputs.json'
        for ep in json.loads(path.read_text())['episodes']:
            for t in ep['turns']:
                spec = question_fields(t['question'])
                self.assertIn(spec['sources'], [1, 2])
                self.assertTrue(spec['visual'] or spec['names'])


if __name__ == '__main__':
    unittest.main()
