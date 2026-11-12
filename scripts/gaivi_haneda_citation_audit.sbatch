#!/bin/bash
#SBATCH --job-name=haneda_citation_audit
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=00:10:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/visual_forecast_pilot/logs/%j.err
set -euo pipefail
TASK_ROOT=/home/a/aravindav/generativeai_video_memory
cd "$TASK_ROOT/visual_forecast_pilot"
export HF_HUB_OFFLINE=1
export OMP_NUM_THREADS=2
DATA=outputs/shared_memory_budget
MODEL="$TASK_ROOT/model_cache/models--Qwen--Qwen2.5-VL-3B-Instruct/snapshots/66285546d2b821cf421d4f5eb2576359d3770cd3"
"$TASK_ROOT/.venv/bin/python" scripts/run_shared_budget_qa.py \
  --root . --inputs "$DATA/haneda_qa_587327/qa_inputs.jsonl" --model "$MODEL" \
  --prior-predictions "$DATA/haneda_qa_587327/inference/predictions.jsonl" \
  --out "$DATA/haneda_citation_$SLURM_JOB_ID"
