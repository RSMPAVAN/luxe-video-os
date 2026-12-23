#!/bin/bash
# Installs the free voice models on this Mac. No account, no key, no cost. About 7 GB. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/../.."
M="$PWD/data/models"; V="$M/venv-voice/bin/python"
mkdir -p "$M"
[ -x "$V" ] || python3.11 -m venv "$M/venv-voice"
"$V" -m pip install -q "torch==2.8.0" "torchaudio==2.8.0" "transformers==5.27.1" "vachik[all]==0.2.2" "piper-tts==1.9.2" "faster-whisper==1.2.1" \
  soundfile pyloudnorm scipy pillow num2words pyyaml huggingface_hub
"$V" -c "import en_core_web_sm" 2>/dev/null || "$V" -m spacy download en_core_web_sm
"$V" - "$M" <<'PY'
import sys
from huggingface_hub import snapshot_download
root, small = sys.argv[1], ["onnx/*", "assets/*", "samples/*"]
for repo, folder, kw in [
    ("sulabhkatiyar/indic-tiny-tts-telugu", "tiny-te", {"ignore_patterns": small}),
    ("sulabhkatiyar/indic-tiny-tts-english", "tiny-en", {"ignore_patterns": small}),
    ("viswamaicoe/vachik-bhava-indic-82M", "bhava", {}),
    ("viswamaicoe/vachik-spanda-telugu-callcentre-5M", "spanda-te", {}),
    ("rhasspy/piper-voices", "piper", {"allow_patterns": ["te/te_IN/venkatesh/*", "te/te_IN/padmavathi/*"]}),
    ("hexgrad/Kokoro-82M", "kokoro", {"allow_patterns": ["*.json", "kokoro-v1_0.pth", "voices/am_*", "voices/af_heart.pt", "voices/bm_george.pt", "voices/hm_*", "voices/hf_*"]}),
    ("anuragshas/wav2vec2-large-xlsr-53-telugu", "align-te", {"ignore_patterns": ["*.msgpack"]}),
    ("facebook/wav2vec2-base-960h", "align-en", {"ignore_patterns": ["*.h5", "pytorch_model.bin"]}),
    ("kavithajohn/whisper-telugu-medium-ct2", "whisper-te", {}),
]:
    snapshot_download(repo, local_dir=f"{root}/{folder}", token=False, **kw)
    print("ready:", folder)
PY
echo "Voices are ready. Mouth shapes need Rhubarb: see engines/voice/mouth.py"
