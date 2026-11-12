#!/bin/bash
#SBATCH --job-name=airport-flow
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/video_memory_v5/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/video_memory_v5/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/video_memory_v5"
export TORCH_HOME="$ROOT/video_memory_v5/torch_cache"
"$ROOT/.venv/bin/python" scripts/gaivi_dense_flow.py --root . --output outputs/dataset_v2/video_memory_v5/raft_diagnostic.json
