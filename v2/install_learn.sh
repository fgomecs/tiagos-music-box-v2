#!/bin/bash
# Learn extras for Tiago's Music Box V2 (run once on the Pi, ~5-10 min):
#   1) a natural voice (Piper, offline) in English + Latin-American Spanish, pre-recorded
#   2) picture-card packs: sea animals, bugs, building (real photos from Wikipedia)
#   bash ~/kidbox/v2/install_learn.sh
set -e
cd "$(dirname "$0")"
V=voice
mkdir -p $V
ARCH=$(uname -m)                                     # aarch64 (64-bit OS) or armv7l (32-bit)
if [ ! -x $V/piper/piper ]; then
  echo "== Piper ($ARCH)"
  curl -fL --retry 3 -o /tmp/piper.tgz "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_${ARCH}.tar.gz"
  tar -xzf /tmp/piper.tgz -C $V && rm /tmp/piper.tgz
fi
HF=https://huggingface.co/rhasspy/piper-voices/resolve/main
GH=https://github.com/rhasspy/piper/releases/download/v0.0.2
voice() {   # lang hf-path fallback-tarball
  [ -s $V/$1.onnx ] && return
  echo "== $1 voice"
  if curl -fL --retry 3 -o $V/$1.onnx "$HF/$2.onnx" && curl -fL --retry 3 -o $V/$1.onnx.json "$HF/$2.onnx.json"; then
    return
  fi
  echo "   (huggingface failed, using the smaller voice from GitHub)"
  curl -fL --retry 3 -o /tmp/v.tgz "$GH/$3.tar.gz"
  mkdir -p /tmp/v && tar -xzf /tmp/v.tgz -C /tmp/v
  mv /tmp/v/*.onnx $V/$1.onnx && mv /tmp/v/*.onnx.json $V/$1.onnx.json && rm -rf /tmp/v /tmp/v.tgz
}
voice en en/en_US/amy/medium/en_US-amy-medium voice-en-us-amy-low
voice es es/es_MX/claude/high/es_MX-claude-high voice-es-mls_10246-low
echo "== recording the words (takes a few minutes on a Pi 3)"
python3 make_voice.py
echo "== test"
aplay -q -D plughw:CARD=Headphones,DEV=0 "$(ls $V/en/*.wav | head -1)" || true
echo "== picture cards"
PY=python3; [ -x ../.venv/bin/python ] && PY=../.venv/bin/python
$PY get_cards.py
echo "done - restart the box: sudo systemctl restart kidbox"
