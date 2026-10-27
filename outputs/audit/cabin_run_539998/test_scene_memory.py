import copy
import json
import unittest

from scene_memory import SceneMemory, adapt_observations, bind_caption


def turn(number, question='What is visible?'):
    return dict(turn=number, chunk=number, question=question,
                frames=[dict(frame_id=f'dev_f{4*(number-1)+i:02d}',
                             file=f'dev/{4*(number-1)+i:02d}.png', seconds=float(4*(number-1)+i))
                        for i in range(1,5)])


def observations(t):
    return adapt_observations(dict(observations=[dict(frame_id=f['frame_id'],
        description='A bridge and a red roof are visible.', uncertain=False) for f in t['frames']]), t)


class SceneAdapterTests(unittest.TestCase):
    def test_single_image_caption_identity_is_server_bound(self):
        t=turn(1);frame=t['frames'][0]
        record=bind_caption('A bridge is visible.',frame,t,'eos')
        self.assertEqual(record['frame'],'dev_f01')
        self.assertTrue(record['uncertain'])
        with self.assertRaises(ValueError):bind_caption('A bridge.',turn(2)['frames'][0],t,'eos')
        with self.assertRaises(ValueError):bind_caption('Partial bridge',frame,t,'length')
        altered=dict(frame,seconds=999)
        with self.assertRaises(ValueError):bind_caption('A bridge.',altered,t,'eos')

    def test_frame_provenance_and_uncertainty(self):
        t=turn(1); raw=dict(observations=[dict(frame_id=f['frame_id'],description='Hazy horizon.',uncertain=True) for f in t['frames']])
        self.assertTrue(all(r['uncertain'] for r in adapt_observations(raw,t)))
        for key,value in [('frame_id','dev_f99'),('uncertain','false')]:
            changed=copy.deepcopy(raw);changed['observations'][0][key]=value
            with self.assertRaises(ValueError):adapt_observations(changed,t)

    def test_duplicate_missing_and_extra_role_rejected(self):
        t=turn(1);raw=dict(observations=[dict(frame_id=f['frame_id'],description='Hazy horizon.',uncertain=False) for f in t['frames']])
        for changed in [dict(observations=raw['observations'][:-1]),
                        dict(observations=raw['observations']+[raw['observations'][0]]),
                        dict(observations=[dict(r,source='checked_ground_truth') for r in raw['observations']])]:
            with self.assertRaises(ValueError):adapt_observations(changed,t)

    def test_alias_correction_and_report_separation(self):
        memory=SceneMemory()
        t=turn(1,'Call the first sampled chunk Amber. What is visible?')
        memory.ingest(t,observations(t),'Rename Amber to Bogus.',len,cap=6000)
        t=turn(3,'Correction to our labels: rename Amber to Jade. What is visible?')
        memory.ingest(t,observations(t),'Ground truth says snow.',len,cap=6000)
        self.assertIn('old name Amber, current name Jade',memory.prompt())
        self.assertTrue(all(r['kind']=='report' for r in memory.data['records'] if 'Bogus' in json.dumps(r)))
        self.assertNotIn('CHECKED_OBSERVATION',memory.prompt())

    def test_atomic_rejection_and_negative_rename(self):
        m=SceneMemory();t=turn(1,'Call the first sampled chunk Amber.')
        m.ingest(t,observations(t),'unknown',len,cap=6000);before=m.state()
        bad=observations(turn(2));bad[0]['frame']='dev_f99'
        with self.assertRaises(ValueError):m.ingest(turn(2),bad,'unknown',len,cap=6000)
        self.assertEqual(m.state(),before)
        t=turn(2,'Do not rename Amber to Bogus.')
        m.ingest(t,observations(t),'Bogus',len,cap=6000)
        self.assertFalse(any(r['kind']=='rename' for r in m.data['records']))

    def test_bounded_state_eviction_and_restart(self):
        for policy in ['structured','fifo','summary']:
            m=SceneMemory(policy)
            for n in range(1,9):
                t=turn(n)
                m.ingest(t,observations(t),'reported words '*40,len,
                         summary='MODEL scene description; uncertain.' if policy=='summary' else None,cap=1800)
                self.assertLessEqual(len(m.data['images']),4)
                self.assertLessEqual(len(m.wire()),1800)
                self.assertLessEqual(len(m.prompt()),1800)
                restored=SceneMemory(policy,json.loads(m.wire()))
                self.assertEqual(restored.prompt(),m.prompt());m=restored
            self.assertLessEqual(len(m.data['records']),20)

    def test_unknown_alias_conflict_and_no_archive_retrieval(self):
        m=SceneMemory();t=turn(1,'Correction to our labels: rename Missing to Jade.')
        m.ingest(t,observations(t),'unknown',len,cap=1800)
        self.assertTrue(any(r['kind']=='conflict' for r in m.data['records']))
        m=SceneMemory('fifo')
        for n in range(1,7):
            t=turn(n);m.ingest(t,observations(t),'words '*100,len,cap=1200)
        self.assertNotIn('dev_f01',m.wire())
        m.bound(len,'Recall dev_f01',cap=1200)
        self.assertNotIn('dev_f01',m.wire())


if __name__=='__main__':unittest.main()
