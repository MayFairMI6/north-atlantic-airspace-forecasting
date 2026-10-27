#!/bin/bash
#SBATCH --job-name=video_memory_struct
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
"$ROOT/.venv/bin/python" scripts/memory_diagnostic.py --input outputs/audit/memory_stress_inputs_v3.json --data data/private/AirTrackSim25/selected --model "$MODEL" --output "outputs/audit/review_$SLURM_JOB_ID" --skip-calibration --include-structured
