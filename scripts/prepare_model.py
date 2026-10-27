import json
from pathlib import Path
from huggingface_hub import HfApi, snapshot_download
root = Path('/home/a/aravindav/generativeai_video_memory')
model_id = 'Qwen/Qwen2.5-VL-3B-Instruct'
revision = HfApi().model_info(model_id).sha
path = snapshot_download(model_id, revision=revision, cache_dir=str(root/'model_cache'), allow_patterns=['*.json','*.safetensors','*.txt','*.model','LICENSE','README.md'])
(root/'model_snapshot.json').write_text(json.dumps({'model_id':model_id,'revision':revision,'snapshot_path':path}, indent=2)+'\n')
print(json.dumps({'model_id':model_id,'revision':revision,'snapshot_path':path}),flush=True)
