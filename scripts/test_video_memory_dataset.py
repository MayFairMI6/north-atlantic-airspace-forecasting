"""Regression checks for split, temporal and evidence safeguards."""
import contextlib,io,json,shutil,tempfile,unittest
from pathlib import Path
from validate_video_memory_dataset import OUT,validate
from compare_video_frame_selection import admit
class Tests(unittest.TestCase):
 def test_corrupted_artifacts_rejected(self):
  for case,expected in [('future','Future alternative evidence'),('split','Source/creator crosses split'),('cut','Episode crosses detected cut')]:
   with self.subTest(case=case),tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    for pattern in ['*.examples.jsonl','*.replay_inputs.jsonl','episodes.review.json','episode_annotations.json']:
     for p in OUT.glob(pattern):shutil.copy(p,folder/p.name)
    ep=json.loads((folder/'episodes.review.json').read_text())
    if case=='future':
     p=folder/'train.examples.jsonl';rows=[json.loads(x) for x in p.read_text().splitlines()];rows[0]['acceptable_evidence_groups']=[[ep[0]['frames'][-1]['frame_id']]];p.write_text(''.join(json.dumps(x)+'\n' for x in rows))
    elif case=='split':
     v=next(e for e in ep if e['split']=='validation');v['source_group']=ep[0]['source_group']
    else:ep[0]['cut_candidates']=[1.0]
    (folder/'episodes.review.json').write_text(json.dumps(ep))
    with self.assertRaisesRegex(ValueError,expected),contextlib.redirect_stdout(io.StringIO()):validate(folder)
 def test_selector_four_slots_and_no_future_influence(self):
  ep=dict(start=0,chunk_seconds=8)
  prefix=[dict(seconds=float(t),frame_id=str(t),score=.0 if t%2==0 else .1,valid_tracks=99) for t in range(8)]
  selected=admit(ep,prefix,threshold=.05);self.assertEqual([r['seconds'] for r in selected],[1.,3.,5.,7.])
  future=prefix+[dict(seconds=float(t),frame_id=str(t),score=100,valid_tracks=99) for t in range(8,16)]
  self.assertEqual(selected,admit(ep,future,threshold=.05)[:4])
  self.assertEqual(len(admit(ep,prefix,threshold=100)),4)
 def test_alias_mapping_not_fixed(self):
  d=json.loads((OUT/'dialogue_assignments.json').read_text());pairs=[(x['old_name'],x['new_name']) for x in d.values()];self.assertEqual(len(pairs),len(set(pairs)));self.assertEqual({x['introduced_turn'] for x in d.values()},{1,2})
if __name__=='__main__':unittest.main()
