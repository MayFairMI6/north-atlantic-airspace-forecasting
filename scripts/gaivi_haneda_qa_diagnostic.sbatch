#!/bin/bash
#SBATCH --job-name=haneda_evidence_qa
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=00:20:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/logs/%j.err
set -euo pipefail
TASK_ROOT=/home/a/aravindav/generativeai_video_memory
cd "$TASK_ROOT/visual_forecast_pilot"
export TORCH_HOME="$TASK_ROOT/visual_forecast_pilot/torch_cache"
export OMP_NUM_THREADS=2
export HF_HUB_OFFLINE=1
RUN="outputs/shared_memory_budget/haneda_qa_$SLURM_JOB_ID"
MODEL="$TASK_ROOT/model_cache/models--Qwen--Qwen2.5-VL-3B-Instruct/snapshots/66285546d2b821cf421d4f5eb2576359d3770cd3"
"$TASK_ROOT/.venv/bin/python" scripts/prepare_haneda_qa_diagnostic.py --root . --out "$RUN"
"$TASK_ROOT/.venv/bin/python" scripts/run_shared_budget_qa.py \
  --root . --inputs "$RUN/qa_inputs.jsonl" --model "$MODEL" --out "$RUN/inference"
