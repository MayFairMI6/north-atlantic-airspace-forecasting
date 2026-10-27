#!/bin/bash
#SBATCH --job-name=cabin_frame_labels
#SBATCH --partition=ClsGenAI
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:10:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.err
set -euo pipefail
ROOT=/home/a/aravindav/generativeai_video_memory
cd "$ROOT/audit_20261016"
"$ROOT/.venv/bin/python" scripts/prepare_cabin_frames.py --manifest outputs/audit/airport_sample_manifest.json --data "$ROOT/data/private/airport_samples" --output "$ROOT/data/private/cabin_probes_v1"
