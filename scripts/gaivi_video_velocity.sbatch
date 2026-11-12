#!/bin/bash
#SBATCH --job-name=video_variable_velocity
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
export OMP_NUM_THREADS=2
DATA=outputs/shared_memory_budget/variable_velocity_v1
for reference in smoothed_constant_velocity regularized_constant_acceleration; do
  "$TASK_ROOT/.venv/bin/python" scripts/shared_budget_forecast.py \
    --data "$DATA/$reference" --features outputs/run_584634/frozen_features.npz \
    --out "$DATA/run_$SLURM_JOB_ID/$reference"
done
