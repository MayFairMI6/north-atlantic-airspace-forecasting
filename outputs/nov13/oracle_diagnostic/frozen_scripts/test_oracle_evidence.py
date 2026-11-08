import copy
import json
import unittest
from pathlib import Path
from answer_contract import answer_question
from oracle_evidence_diagnostic import build_case, source_plan, validate_observations

ROOT = Path(__file__).resolve().parents[1]


class OracleEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = json.loads((ROOT/'outputs/audit/cabin_probes_v1/inference_inputs.json').read_text())
        cls.labels = json.loads((ROOT/'outputs/audit/cabin_probes_v1/reference_labels_offline.json').read_text())
        cls.cache = json.loads((ROOT/'outputs/nov13/observation_cache.json').read_text())
        cls.plan = source_plan(cls.labels)
        cls.eid = cls.inputs['episodes'][0]['episode_id']

    def case(self, n, inputs=None, selected=None, obs=None):
        return build_case(inputs or self.inputs, self.eid, n,
                          self.plan[self.eid][n] if selected is None else selected,
                          self.cache['episodes'][self.eid][str(n)] if obs is None else obs,
                          lambda s: 0)

    def test_answer_text_labels_do_not_affect_source_plan_or_prompts(self):
        altered = copy.deepcopy(self.labels)
        for ep in altered['episodes']:
            for t in ep['turns']:
                t['reference_answer'] = 'ANSWER_LEAK_SENTINEL'
                t['answer_components'] = {'everything': 'ANSWER_LEAK_SENTINEL'}
        self.assertEqual(source_plan(altered), self.plan)
        t, m, _ = self.case(5)
        calls = []
        def fake(system, prompt, frames, limit):
            calls.append(system+prompt)
            return dict(text='unknown', finish_reason='eos')
        answer_question(m, t, self.cache['episodes'][self.eid]['5'], fake)
        self.assertTrue(calls)
        self.assertTrue(all('ANSWER_LEAK_SENTINEL' not in x for x in calls))
        self.assertTrue(all(r['kind'] in {'name', 'rename'} for r in m.data['records']))

    def test_current_observations_preserved_and_no_prior_caption(self):
        for ep in self.inputs['episodes']:
            eid = ep['episode_id']
            for turn in ep['turns']:
                n = turn['turn']
                obs = copy.deepcopy(self.cache['episodes'][eid][str(n)])
                original = copy.deepcopy(obs)
                _, m, _ = build_case(self.inputs, eid, n, self.plan[eid][n], obs, lambda s: 0)
                self.assertEqual(obs, original)
                self.assertFalse(any(r['kind'] == 'scene' for r in m.data['records']))
                self.assertLessEqual(len(m.data['images']), 2)

    def test_future_questions_cannot_change_case(self):
        altered = copy.deepcopy(self.inputs)
        for t in altered['episodes'][0]['turns']:
            if t['turn'] >= 4:
                t['question'] = 'FUTURE_SENTINEL'
                if t['turn'] > 4:
                    t['frames'][0]['file'] = 'future_fake.png'
        # Current question is available, but only earlier canonical facts enter memory.
        _, before, _ = self.case(4)
        _, after, _ = self.case(4, inputs=altered)
        self.assertEqual(before.state(), after.state())
        self.assertNotIn('FUTURE_SENTINEL', after.wire())
        _, early, _ = self.case(2)
        self.assertFalse(any(r['kind'] == 'rename' for r in early.data['records']))

    def test_source_availability_and_duplicate_current_guards(self):
        for invalid in [['zurich_f24'], ['nonexistent'], ['zurich_f10']]:
            with self.assertRaises(ValueError):
                self.case(4, selected=invalid)
        _, m, _ = self.case(1)
        self.assertEqual(m.data['images'], [])
        with self.assertRaises(ValueError):
            self.case(5, selected=['zurich_f01', 'zurich_f01'])

    def test_malformed_cache_rejected_before_model_call(self):
        original = self.cache['episodes'][self.eid]['4']
        bads = [[], original+original[:1]]
        for field, value in [('turn', 5), ('uncertain', False), ('frame', 'zurich_f01'), ('kind', 'report')]:
            bad = copy.deepcopy(original)
            bad[0][field] = value
            bads.append(bad)
        for bad in bads:
            with self.assertRaises(ValueError):
                self.case(4, obs=bad)

    def test_budget_must_fit_without_silent_fact_eviction(self):
        with self.assertRaises(ValueError):
            build_case(self.inputs, self.eid, 6, self.plan[self.eid][6],
                       self.cache['episodes'][self.eid]['6'], lambda s: 513)

    def test_alias_history_contains_only_canonical_prior_user_facts(self):
        t, m, _ = self.case(6)
        calls = []
        def fake(system, prompt, frames, limit):
            calls.append(prompt)
            return dict(text='unknown', finish_reason='eos')
        result = answer_question(m, t, self.cache['episodes'][self.eid]['6'], fake)
        self.assertEqual(result['fields'], {'old_name': 'Lark', 'current_name': 'Robin'})
        self.assertTrue(all(r['turn'] < 6 for r in m.data['records']))


if __name__ == '__main__':
    unittest.main()
