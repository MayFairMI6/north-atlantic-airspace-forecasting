#!/bin/bash
#SBATCH --job-name=video_memory_prepare
#SBATCH --partition=ClsGenAI
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/audit_20261016"
/home/a/aravindav/cis4930_a4/pybase/bin/python -m venv "$ROOT/.venv"
SITE=$($ROOT/.venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
printf '%s\n' /home/a/aravindav/cis4930_a4/.venv/lib/python3.11/site-packages > "$SITE/read_only_torch_base.pth"
"$ROOT/.venv/bin/python" -m pip install --no-deps transformers==4.51.3 huggingface-hub==0.30.2 tokenizers==0.21.4
"$ROOT/.venv/bin/python" scripts/prepare_model.py
"$ROOT/.venv/bin/python" -m pip freeze > outputs/audit/inference_environment.txt
"$ROOT/.venv/bin/python" scripts/pilot_runner.py --input outputs/audit/pilot_inputs.json --data data/private/AirTrackSim25/selected --validate-only
