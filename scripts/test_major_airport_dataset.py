"""Regression checks: corrupted evidence, exports and split assignments must fail."""
import contextlib,io,json,shutil,tempfile
from pathlib import Path
from validate_major_airport_dataset import OUT,validate

def test_corruptions():
 results={}
 for case,expected in [('citation','Missing evidence'),('export','Export target mismatch'),('split','Recording crosses splits')]:
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp)
   for p in OUT.glob('*.json*'):shutil.copy(p,folder/p.name)
   path=folder/'train.examples.jsonl';rows=[json.loads(x) for x in path.read_text().splitlines()]
   if case=='citation':rows[0]['target']['evidence_frame_ids']=['nonexistent']
   if case=='split':rows[0]['source_groups']=[next(x['source_group'] for x in json.loads((folder/'source_manifest.json').read_text()) if x['split']=='test')]
   if case=='export':rows[0]['target']['answer']='corrupted reference'
   path.write_text(''.join(json.dumps(x)+'\n' for x in rows))
   try:
    with contextlib.redirect_stdout(io.StringIO()):validate(folder)
   except ValueError as e:
    assert expected in str(e),(case,str(e));results[case]='correctly rejected'
   else:raise AssertionError(case+' unexpectedly accepted')
 (OUT/'regression_report.json').write_text(json.dumps(results,indent=2)+'\n');print(results)
if __name__=='__main__':test_corruptions()
