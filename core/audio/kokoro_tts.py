#!/usr/bin/env python3
"""
explainer-video · core/audio/kokoro_tts.py
Local Kokoro-82M neural TTS with word timestamps. Runs inside the Kokoro Python
environment (Python 3.10-3.12, `pip install kokoro soundfile`), called by tts_align.py.

Writes a 24 kHz mono WAV and a JSON file: {"duration": s, "words": [{"text", "start", "end"}]}.
"""

import argparse
import json
import os
import string
import warnings

# Fetch voice files over plain HTTPS: Hugging Face's Xet transfer uses hosts that
# restricted networks often block, and then a first-time voice download hangs.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
warnings.filterwarnings("ignore")

SAMPLE_RATE = 24000
PUNCT = set(string.punctuation) | {"…", "—", "–", "“", "”", "‘", "’"}


def main():
    p = argparse.ArgumentParser(description="Kokoro TTS with word timestamps")
    p.add_argument("--text-file", required=True)
    p.add_argument("--voice", default="af_heart")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--out-wav", required=True)
    p.add_argument("--out-json", required=True)
    args = p.parse_args()

    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    with open(args.text_file, "r", encoding="utf-8") as f:
        text = f.read().strip()

    # The first letter of a Kokoro voice name is its language: a = American English, b = British English.
    pipeline = KPipeline(lang_code=args.voice[0], repo_id="hexgrad/Kokoro-82M")

    chunks = []
    words = []
    offset = 0.0
    for result in pipeline(text, voice=args.voice, speed=args.speed):
        if result.audio is None:
            continue
        audio = result.audio.numpy()
        chunks.append(audio)
        for tk in result.tokens or []:
            if tk.start_ts is None or tk.end_ts is None:
                continue
            start, end = round(offset + tk.start_ts, 3), round(offset + tk.end_ts, 3)
            if words and tk.text and all(ch in PUNCT for ch in tk.text):
                # Attach punctuation to the word before it ("cells" + "." -> "cells.") so captions read naturally.
                words[-1]["text"] += tk.text
            elif tk.text.strip():
                words.append({"text": tk.text, "start": start, "end": end})
        offset += len(audio) / SAMPLE_RATE

    if not chunks:
        raise SystemExit("Kokoro produced no audio")
    sf.write(args.out_wav, np.concatenate(chunks), SAMPLE_RATE)
    with open(args.out_json, "w", encoding="utf-8") as f:
        json.dump({"duration": round(offset, 3), "words": words}, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
