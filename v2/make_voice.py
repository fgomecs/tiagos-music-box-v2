#!/usr/bin/env python3
"""Pre-record every word the box says with Piper (natural voice), so speech is instant on the Pi 3.
Run by install_learn.sh. Re-run any time words change: only missing clips are made."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from learn_data import phrases, slug  # noqa: E402

VOICE = os.path.join(HERE, "voice")
PIPER = os.path.join(VOICE, "piper", "piper")


def main():
    for lang, texts in phrases().items():
        model = os.path.join(VOICE, f"{lang}.onnx")
        if not os.path.exists(model):
            print(f"no {lang} voice, skipping")
            continue
        out = os.path.join(VOICE, lang)
        os.makedirs(out, exist_ok=True)
        todo = [t for t in sorted(texts) if not os.path.exists(os.path.join(out, slug(t) + ".wav"))]
        print(f"{lang}: {len(texts)} words, {len(todo)} to record", flush=True)
        if not todo:
            continue
        lines = "".join(json.dumps({"text": t, "output_file": os.path.join(out, slug(t) + ".wav")}, ensure_ascii=False) + "\n"
                        for t in todo)
        subprocess.run([PIPER, "--model", model, "--json-input", "--length_scale", "1.15", "--sentence_silence", "0.35"],
                       input=lines.encode(), check=True, stdout=subprocess.DEVNULL)
    print("voice ready", flush=True)


if __name__ == "__main__":
    main()
