#!/bin/bash
#SBATCH --job-name=jfk_flow_pilot
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/forecast_pilot/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/forecast_pilot/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/forecast_pilot"
export OMP_NUM_THREADS=2
"$ROOT/.venv/bin/python" scripts/forecast_flow_pilot.py --data data/private/forecast_pilot/windows.npz --out "outputs/run_$SLURM_JOB_ID"
