#!/bin/bash
#SBATCH --job-name=video_memory_matched
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --time=00:15:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/nov13_20261107/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/nov13_20261107/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/nov13_20261107"
MODEL=$("$ROOT/.venv/bin/python" -c 'import json; print(json.load(open("/home/a/aravindav/generativeai_video_memory/model_snapshot.json"))["snapshot_path"])')
export OMP_NUM_THREADS=2
export TOKENIZERS_PARALLELISM=false
export HF_HUB_OFFLINE=1
"$ROOT/.venv/bin/python" -m unittest discover -s scripts -p 'test_*.py' -v
"$ROOT/.venv/bin/python" scripts/fair_comparison.py --input outputs/audit/cabin_probes_v1/inference_inputs.json --frames outputs/audit/cabin_probes_v1/frame_manifest.json --cache outputs/nov13/observation_cache.json --config outputs/nov13/frozen_settings.json --data "$ROOT/data/private/cabin_probes_v1" --model "$MODEL" --output "outputs/nov13/run_$SLURM_JOB_ID"
