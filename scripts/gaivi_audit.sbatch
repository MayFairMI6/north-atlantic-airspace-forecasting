#!/bin/bash
#SBATCH --job-name=video_memory_audit
#SBATCH --partition=ClsGenAI
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:05:00
#SBATCH --output=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.out
#SBATCH --error=/home/a/aravindav/generativeai_video_memory/audit_20261016/logs/%j.err
set -euo pipefail
cd /home/a/aravindav/generativeai_video_memory/audit_20261016
python3 scripts/audit_annotations.py --data data/private/AirTrackSim25/selected --inventory outputs/audit/archive_inventory.json --output outputs/audit/gaivi_annotation_audit.json
