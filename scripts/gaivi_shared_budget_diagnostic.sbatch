#!/bin/bash
#SBATCH --job-name=visual_budget_diagnostic
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:10:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/logs/%j.err
set -euo pipefail
TASK_ROOT=/home/a/aravindav/generativeai_video_memory
cd "$TASK_ROOT/visual_forecast_pilot"
export OMP_NUM_THREADS=2
"$TASK_ROOT/.venv/bin/python" scripts/diagnose_shared_budget.py \
  --data outputs/shared_memory_budget --features outputs/run_584634/frozen_features.npz \
  --run outputs/shared_memory_budget/run_584920 \
  --out "outputs/shared_memory_budget/mitigation_$SLURM_JOB_ID"
