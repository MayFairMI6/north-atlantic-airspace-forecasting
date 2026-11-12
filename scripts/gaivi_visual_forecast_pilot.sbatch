#!/bin/bash
#SBATCH --job-name=visual_flow_pilot
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/logs/%j.err
set -euo pipefail
TASK_ROOT=/home/a/aravindav/generativeai_video_memory
cd "$TASK_ROOT/visual_forecast_pilot"
export TORCH_HOME="$TASK_ROOT/visual_forecast_pilot/torch_cache"
export OMP_NUM_THREADS=2
"$TASK_ROOT/.venv/bin/python" scripts/visual_forecast_pilot.py --root . --out "outputs/run_$SLURM_JOB_ID"
