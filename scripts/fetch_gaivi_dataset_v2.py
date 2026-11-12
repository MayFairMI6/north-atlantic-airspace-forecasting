"""Retrieve completed frame artifacts through the verified existing SSH master."""
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

ROOT=Path(__file__).resolve().parents[1]
REMOTE='/home/a/aravindav/generativeai_video_memory/dataset_v2_20261108'
HELPER=Path.home()/'.local/bin/codex-ssh-gaivi'

def main():
    check=subprocess.run([str(HELPER),'check'],check=True,capture_output=True,text=True)
    socket=next(line.split(': ',1)[1] for line in check.stdout.splitlines() if line.startswith('Reusing socket: '))
    code='''import json,pathlib,tarfile
root=pathlib.Path(REMOTE)
records=[]
with tarfile.open(root/'completed_frames.tmp.tar','w') as archive:
 for path in sorted((root/'outputs/dataset_v2/preprocessing').glob('*.json')):
  record=json.loads(path.read_text())
  if record['status']!='extracted_needs_review':continue
  archive.add(path,arcname=str(path.relative_to(root)))
  for frame in record['frames']:
   source=root/frame['file']
   archive.add(source,arcname=frame['file'])
  records.append(record['video'])
(root/'completed_frames.tmp.tar').replace(root/'completed_frames.tar')
print(json.dumps(records))
'''.replace('REMOTE',repr(REMOTE))
    command='/home/a/aravindav/generativeai_video_memory/.venv/bin/python -c '+shlex.quote(code)
    result=subprocess.run([str(HELPER),'run',command],check=True,capture_output=True,text=True)
    videos=json.loads(result.stdout)
    local=ROOT/'tmp/completed_gaivi_frames.tar';local.parent.mkdir(exist_ok=True)
    subprocess.run(['scp','-o','ControlPath='+socket,'-o','ControlMaster=no',
        '-o','ProxyCommand=false','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
        'gaivi:'+REMOTE+'/completed_frames.tar',str(local)],check=True)
    prefixes=('outputs/dataset_v2/preprocessing/','data/private/dataset_v2/frames/')
    with tarfile.open(local) as archive:
        for member in archive.getmembers():
            if not member.isfile() or not member.name.startswith(prefixes) or '..' in Path(member.name).parts:
                raise ValueError('Unexpected snapshot member')
        archive.extractall(ROOT,filter='data')
    print(json.dumps({'completed_remote_sources':len(videos),'videos':videos},indent=2))

if __name__=='__main__':main()
