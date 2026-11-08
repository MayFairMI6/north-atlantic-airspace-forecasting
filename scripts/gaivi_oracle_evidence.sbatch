#!/bin/bash
#SBATCH --job-name=oracle_evidence
#SBATCH --partition=ClsGenAI
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --time=00:15:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/oracle_20261107/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/oracle_20261107/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/oracle_20261107"
MODEL=$("$ROOT/.venv/bin/python" -c 'import json; print(json.load(open("/home/a/aravindav/generativeai_video_memory/model_snapshot.json"))["snapshot_path"])')
export OMP_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1
"$ROOT/.venv/bin/python" -m unittest discover -s scripts -p 'test_oracle_evidence.py' -v
"$ROOT/.venv/bin/python" scripts/oracle_evidence_diagnostic.py --input outputs/audit/cabin_probes_v1/inference_inputs.json --frames outputs/audit/cabin_probes_v1/frame_manifest.json --cache outputs/nov13/observation_cache.json --labels outputs/audit/cabin_probes_v1/reference_labels_offline.json --config outputs/nov13/oracle_diagnostic/frozen_settings.json --data "$ROOT/data/private/cabin_probes_v1" --model "$MODEL" --output "outputs/nov13/oracle_diagnostic/run_$SLURM_JOB_ID"
