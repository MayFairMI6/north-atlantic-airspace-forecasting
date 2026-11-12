#!/bin/bash
#SBATCH --job-name=memory_components
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --time=01:00:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/video_memory_v5/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/video_memory_v5/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/video_memory_v5"
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=2
MODEL=$("$ROOT/.venv/bin/python" -c 'import json;print(json.load(open("/home/a/aravindav/generativeai_video_memory/model_snapshot.json"))["snapshot_path"])')
"$ROOT/.venv/bin/python" scripts/memory_factorial.py --root "$PWD" --model "$MODEL" --output "outputs/memory_factorial/$SLURM_JOB_ID"
