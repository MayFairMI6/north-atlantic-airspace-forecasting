"""Regression checks for dataset leakage and unsupported-reference rejection."""
import copy
import unittest

from validate_aircraft_training_v2 import validate

def row():
    return dict(id='case_a',split='train',source_date='2022-01-01',source_video='video_a',
        turn=2,current_frame='frame_now',
        input_frames=[dict(id='frame_now',seconds=10,sha256='hash_a',file='unused')],
        observed_views={'view_1':dict(id='frame_now',seconds=10)},
        dialogue_facts=[dict(id='user_turn_1',fact='Earlier naming fact')],
        target=dict(status='supported',evidence_frame_ids=['frame_now'],evidence_turn_ids=['user_turn_1']))

class DatasetIntegrityTests(unittest.TestCase):
    def test_causal_supported_case(self):
        self.assertEqual(validate([row()],{'train':1},False),[])

    def test_future_image_rejected(self):
        value=row();value['input_frames'].append(dict(id='future',seconds=11,sha256='hash_b',file='unused'))
        self.assertTrue(any('future image' in e for e in validate([value],{'train':1},False)))

    def test_future_metadata_rejected_even_without_image(self):
        value=row();value['observed_views']['future']=dict(id='unseen',seconds=11)
        self.assertTrue(any('future view metadata' in e for e in validate([value],{'train':1},False)))

    def test_recording_date_cannot_cross_splits(self):
        a=row();b=copy.deepcopy(a);b.update(id='case_b',split='test',source_video='video_b')
        b['input_frames'][0]['sha256']='different_image'
        self.assertTrue(any('cross-split date' in e for e in validate([a,b],{'train':1,'test':1},False)))

    def test_absent_source_cannot_be_cited(self):
        value=row();value['target']['evidence_frame_ids']=['old_but_not_supplied']
        self.assertTrue(any('absent cited image' in e for e in validate([value],{'train':1},False)))

    def test_identical_image_cannot_cross_splits(self):
        a=row();b=copy.deepcopy(a);b.update(id='case_b',split='test',source_date='2022-01-02',source_video='video_b')
        self.assertTrue(any('cross-split identical image' in e for e in validate([a,b],{'train':1,'test':1},False)))

    def test_unknown_cannot_claim_supporting_citations(self):
        value=row();value['target']['status']='unknown'
        self.assertTrue(any('abstention' in e for e in validate([value],{'train':1},False)))

if __name__=='__main__':unittest.main()
