#!/bin/bash
#SBATCH --job-name=airport_sample_audit
#SBATCH --partition=ClsGenAI
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:10:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/audit_20261016"
"$ROOT/.venv/bin/python" -m pip install --no-deps --only-binary=:all: av==14.2.0
"$ROOT/.venv/bin/python" scripts/audit_airport_samples.py --manifest outputs/audit/airport_sample_manifest.json --data "$ROOT/data/private/airport_samples" --output outputs/audit/airport_samples
