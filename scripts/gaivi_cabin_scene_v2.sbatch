#!/bin/bash
#SBATCH --job-name=cabin_scene_memory
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --time=00:20:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/audit_20261016"
MODEL=$("$ROOT/.venv/bin/python" -c 'import json; print(json.load(open("/home/a/aravindav/generativeai_video_memory/model_snapshot.json"))["snapshot_path"])')
export OMP_NUM_THREADS=2
export TOKENIZERS_PARALLELISM=false
export HF_HUB_OFFLINE=1
"$ROOT/.venv/bin/python" -m unittest discover -s scripts -p test_scene_memory.py -v
"$ROOT/.venv/bin/python" scripts/cabin_scene_runner.py --input outputs/audit/cabin_probes_v1/inference_inputs.json --frames outputs/audit/cabin_probes_v1/frame_manifest.json --data "$ROOT/data/private/cabin_probes_v1" --model "$MODEL" --config outputs/audit/cabin_adapter_run_v2.json --output "outputs/audit/cabin_run_$SLURM_JOB_ID"
