#!/bin/bash
# Installs the free anchor models. No account, no key, no cost. About 2.5 GB.
set -euo pipefail
cd "$(dirname "$0")/../.."
M="$PWD/data/models"; V="$M/venv-talk/bin/python"; mkdir -p "$M/face"
[ -x "$V" ] || python3.11 -m venv "$M/venv-talk"
"$V" -m pip install -q "mediapipe==1.5.0" "mlx==0.33.0" soundfile scipy huggingface_hub
"$V" -m pip install -q --no-deps "git+https://github.com/xocialize/musetalk-mlx@c6eb30ebd1ed4d043983209813370153de9346bf"
curl -sfL https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task -o "$M/face/face_landmarker.task"
"$V" -c "import sys; from huggingface_hub import snapshot_download as s; s('mlx-community/MuseTalk-1.5-q4', local_dir=sys.argv[1], token=False)" "$M/musetalk-q4"
echo "The anchor is ready"
