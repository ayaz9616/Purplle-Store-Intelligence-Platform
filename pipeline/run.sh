#!/usr/bin/env bash
set -euo pipefail

CLIPS_DIR=${1:-}
OUTPUT=${2:-}

if [[ -z "$CLIPS_DIR" || -z "$OUTPUT" ]]; then
  echo "Usage: $0 <clips_dir> <output_jsonl>" >&2
  exit 1
fi

STORE_LAYOUT=${STORE_LAYOUT:-"data/store_layout.json"}
STORE_ID=${STORE_ID:-"ST1008"}
CAMERA_ID=${CAMERA_ID:-"CAM_ENTRY_01"}

python detect.py \
  --clips "$CLIPS_DIR" \
  --store-layout "$STORE_LAYOUT" \
  --output "$OUTPUT" \
  --store-id "$STORE_ID" \
  --camera-id "$CAMERA_ID"

