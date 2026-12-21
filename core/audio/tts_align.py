#!/usr/bin/env python3
"""
explainer-video · core/audio/tts_align.py
Free Neural TTS & Word/Sentence Timestamp Alignment:
1. Primary: edge-tts (zero API key, neural English & Chinese voices + exact boundary cues -> captions.json + .srt).
2. Kokoro (`--engine kokoro`): local Kokoro-82M via kokoro-onnx, word timings from the model's own
   phoneme durations. Runs offline on CPU once the model files are cached (see ensure_kokoro_model).
3. Offline Fallback: macOS `say` + FFmpeg (guarantees local offline tests & previews always succeed).
"""

import argparse
import asyncio
import json
import os
import platform
import shutil
import subprocess
import re
import tempfile
import urllib.request


DEFAULT_VOICES = {
    "en": "en-US-ChristopherNeural",
    "en-female": "en-US-AriaNeural",
    "zh": "zh-CN-YunxiNeural",
    "zh-female": "zh-CN-XiaoxiaoNeural",
}


def format_srt_time(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    hrs = ms_total // 3600000
    rem = ms_total % 3600000
    mins = rem // 60000
    rem %= 60000
    secs = rem // 1000
    ms = rem % 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def write_srt(cues: list, srt_path: str):
    lines = []
    for idx, c in enumerate(cues, 1):
        lines.append(str(idx))
        lines.append(f"{format_srt_time(c['start'])} --> {format_srt_time(c['end'])}")
        lines.append(c["text"])
        lines.append("")
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


async def synthesize_edge_tts(text: str, voice: str, rate: str, out_mp3: str):
    import edge_tts

    communicate = edge_tts.Communicate(text, voice=voice, rate=rate, boundary="WordBoundary")
    words = []
    sentences = []
    with open(out_mp3, "wb") as audio_f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_f.write(chunk["data"])
            elif ctype == "WordBoundary":
                offset_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                words.append({"text": chunk["text"], "start": round(offset_s, 3), "end": round(offset_s + dur_s, 3)})
            elif ctype == "SentenceBoundary":
                offset_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                sentences.append({"text": chunk["text"], "start": round(offset_s, 3), "end": round(offset_s + dur_s, 3)})
    return words, sentences


# ---------------------------------------------------------------- Kokoro (kokoro-onnx)

KOKORO_DIR = os.environ.get("KOKORO_MODEL_DIR", os.path.expanduser("~/.cache/kokoro-onnx"))
KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_MODEL = "kokoro-v1.0.onnx"
KOKORO_TIMED = "kokoro-v1.0-timed.onnx"
KOKORO_VOICES = "voices-v1.0.bin"
KOKORO_DEFAULT_VOICE = "am_adam"
_kokoro = None


def _download(url: str, dest: str):
    tmp = dest + ".part"
    with urllib.request.urlopen(url) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(tmp, dest)


def ensure_kokoro_model() -> tuple:
    """Fetch the Kokoro v1.0 ONNX model and voice pack (GitHub release, all 54 voices in one file),
    then add a `duration` output (per-phoneme frame counts) so words can be timed."""
    os.makedirs(KOKORO_DIR, exist_ok=True)
    timed = os.path.join(KOKORO_DIR, KOKORO_TIMED)
    voices = os.path.join(KOKORO_DIR, KOKORO_VOICES)
    if not os.path.exists(voices):
        _download(KOKORO_RELEASE + KOKORO_VOICES, voices)
    if not os.path.exists(timed):
        base = os.path.join(KOKORO_DIR, KOKORO_MODEL)
        if not os.path.exists(base):
            _download(KOKORO_RELEASE + KOKORO_MODEL, base)
        import onnx
        from onnx import TensorProto, helper

        m = onnx.load(base)
        names = {o.name for o in m.graph.output}
        if "duration" not in names:
            # pred_dur = round(sigmoid(d).sum(-1) / speed).clamp(min=1), batch 0: the Gather after the Clip/Cast
            src = None
            for i, n in enumerate(m.graph.node):
                if n.op_type == "Clip" and i + 2 < len(m.graph.node) and m.graph.node[i - 1].op_type == "Round":
                    cast, gather = m.graph.node[i + 1], m.graph.node[i + 2]
                    if cast.op_type == "Cast" and gather.op_type == "Gather":
                        src = gather.output[0]
                        break
            if not src:
                raise RuntimeError("Could not find the duration tensor in the Kokoro model")
            m.graph.node.append(helper.make_node("Identity", [src], ["duration"]))
            m.graph.output.append(helper.make_tensor_value_info("duration", TensorProto.INT64, ["tokens"]))
        onnx.save(m, timed + ".part")
        os.replace(timed + ".part", timed)
    return timed, voices


def rate_to_speed(rate: str) -> float:
    m = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*%\s*", rate or "")
    return 1.0 + float(m.group(1)) / 100.0 if m else 1.0


def _phoneme_words(spoken: list) -> list:
    """Group Kokoro phoneme timings into words (split on spaces), skipping punctuation-only groups."""
    groups, cur = [], []
    for t in spoken:
        if t.phoneme == " ":
            if cur:
                groups.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        sounds = [t for t in g if t.phoneme.isalpha() or t.phoneme in "ˈˌːʰ"]
        if sounds:
            out.append((sounds[0].start, g[-1].end))
    return out


def synthesize_kokoro(text: str, voice: str, rate: str, out_wav: str) -> tuple:
    global _kokoro
    import numpy as np
    from kokoro_onnx import Kokoro

    if _kokoro is None:
        _kokoro = Kokoro(*ensure_kokoro_model())
    lang = "en-gb" if voice[:1] == "b" else "en-us"
    audio, sr, spoken = _kokoro.create_timed(text, voice, speed=rate_to_speed(rate), lang=lang)
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as tf:
        tf.write(pcm.tobytes())
        raw = tf.name
    try:
        subprocess.run(["ffmpeg", "-y", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", raw,
                        "-ar", "48000", "-ac", "2", out_wav], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        os.unlink(raw)
    dur = len(audio) / sr

    text_words = text.split()
    spans = _phoneme_words(spoken)
    words = []
    if spans and len(spans) == len(text_words):
        words = [{"text": w, "start": round(a, 3), "end": round(b, 3)} for w, (a, b) in zip(text_words, spans)]
    elif spans:
        # espeak expanded or merged something (numbers, abbreviations): spread the words over the speech by length
        a0, b0 = spans[0][0], spans[-1][1]
        total = sum(len(w) + 1 for w in text_words) or 1
        cur = a0
        for w in text_words:
            d = (b0 - a0) * (len(w) + 1) / total
            words.append({"text": w, "start": round(cur, 3), "end": round(cur + d - 0.02, 3)})
            cur += d
    return dur, words


def group_words_to_cues(words: list, max_words: int = 7) -> list:
    if not words:
        return []
    cues = []
    buf = []
    for w in words:
        buf.append(w)
        punct = w["text"].endswith((".", "!", "?", ",", ";", ":", "。", "！", "？"))
        if len(buf) >= max_words or (punct and len(buf) >= 3):
            cues.append({
                "start": buf[0]["start"],
                "end": max(buf[-1]["end"], round(buf[0]["start"] + 0.45, 3)),
                "text": " ".join(x["text"] for x in buf),
                "words": buf[:],
            })
            buf.clear()
    if buf:
        cues.append({
            "start": buf[0]["start"],
            "end": max(buf[-1]["end"], round(buf[0]["start"] + 0.45, 3)),
            "text": " ".join(x["text"] for x in buf),
            "words": buf[:],
        })
    return cues


def probe_duration(media_path: str) -> float:
    out = subprocess.check_output([
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        media_path,
    ], text=True).strip()
    return float(out)


def fallback_offline_tts(text: str, out_wav: str, lang: str) -> tuple:
    """Offline fallback using macOS `say` if available, else clean silence paced at natural WPM."""
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    clauses = [s.strip() for s in text.replace("。", ".").replace("！", "!").split(".") if s.strip()]
    if not clauses:
        clauses = [text.strip() or "Explainer video"]

    if platform.system() == "darwin" and shutil.which("say"):
        with tempfile.NamedTemporaryFile(suffix=".aiff", delete=False) as tf:
            tmp_aiff = tf.name
        try:
            voice_arg = ["-v", "Tingting"] if lang.startswith("zh") else ["-v", "Samantha"]
            subprocess.run(["say", *voice_arg, "-o", tmp_aiff, text], check=True)
            subprocess.run([
                "ffmpeg", "-y", "-i", tmp_aiff, "-ar", "48000", "-ac", "2", out_wav
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            dur = probe_duration(out_wav)
        finally:
            if os.path.exists(tmp_aiff):
                os.unlink(tmp_aiff)
    else:
        # Pure deterministic silent timing track (155 WPM)
        word_count = max(4, len(text.split()))
        dur = max(2.5, word_count / 2.6)
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={dur:.2f}", out_wav
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    total_chars = sum(len(c) for c in clauses) or 1
    cursor = 0.08
    cues = []
    usable = max(1.0, dur - 0.2)
    for cl in clauses:
        seg_d = usable * (len(cl) / total_chars)
        cues.append({
            "start": round(cursor, 3),
            "end": round(cursor + seg_d - 0.04, 3),
            "text": cl,
        })
        cursor += seg_d
    return dur, cues


def generate_voiceover(text: str, out_wav: str, out_json: str = None, out_srt: str = None, lang: str = "en", voice: str = None, rate: str = "+0%", force_offline: bool = False, engine: str = "edge") -> dict:
    if engine == "kokoro":
        chosen_voice = voice or KOKORO_DEFAULT_VOICE
    else:
        chosen_voice = voice or DEFAULT_VOICES.get(lang, DEFAULT_VOICES["en"])
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)

    engine_used = "edge-tts"
    cues = []
    words = []

    if engine == "kokoro" and not force_offline:
        # No silent fallback: callers that ask for Kokoro check the "engine" field and must see a failure
        engine_used = "kokoro"
        dur, words = synthesize_kokoro(text, chosen_voice, rate, out_wav)
        cues = group_words_to_cues(words)
    elif not force_offline:
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf:
            tmp_mp3 = tf.name
        try:
            words, sentences = asyncio.run(synthesize_edge_tts(text, chosen_voice, rate, tmp_mp3))
            if os.path.getsize(tmp_mp3) > 512:
                subprocess.run([
                    "ffmpeg", "-y", "-i", tmp_mp3, "-ar", "48000", "-ac", "2", out_wav
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                dur = probe_duration(out_wav)
                cues = group_words_to_cues(words) if words else sentences
            else:
                raise RuntimeError("Empty edge-tts stream")
        except Exception:
            engine_used = "offline-fallback"
            dur, cues = fallback_offline_tts(text, out_wav, lang)
        finally:
            if os.path.exists(tmp_mp3):
                os.unlink(tmp_mp3)
    else:
        engine_used = "offline-fallback"
        dur, cues = fallback_offline_tts(text, out_wav, lang)

    payload = {
        "engine": engine_used,
        "voice": chosen_voice,
        "duration": round(dur, 3),
        "cues": cues,
        "words": words,
    }
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    if out_srt and cues:
        write_srt(cues, out_srt)
    return payload


def main():
    p = argparse.ArgumentParser(description="Generate neural TTS voiceover + word-aligned captions")
    p.add_argument("--text", help="Narration script text")
    p.add_argument("--script-file", help="Path to text file containing narration")
    p.add_argument("--lang", default="en", help="Language preset: en, en-female, zh, zh-female")
    p.add_argument("--engine", default="edge", choices=["edge", "kokoro"],
                   help="edge = edge-tts (online); kokoro = local Kokoro-82M (kokoro-onnx), e.g. --voice am_adam")
    p.add_argument("--voice", default=None, help="Explicit voice name (edge-tts or Kokoro, per --engine)")
    p.add_argument("--rate", default="+0%", help="Speech rate adjustment, e.g. +5%%")
    p.add_argument("--offline", action="store_true", help="Force local offline TTS fallback")
    p.add_argument("--out-wav", required=True, help="Output 48kHz stereo WAV path")
    p.add_argument("--out-json", default=None, help="Output aligned captions JSON path")
    p.add_argument("--out-srt", default=None, help="Output SRT subtitle path")
    args = p.parse_args()

    text = args.text
    if args.script_file:
        with open(args.script_file, "r", encoding="utf-8") as f:
            text = f.read().strip()
    if not text:
        raise SystemExit("Provide --text or --script-file")

    res = generate_voiceover(
        text=text,
        out_wav=args.out_wav,
        out_json=args.out_json,
        out_srt=args.out_srt,
        lang=args.lang,
        voice=args.voice,
        rate=args.rate,
        force_offline=args.offline,
        engine=args.engine,
    )
    print(json.dumps({"ok": True, "engine": res["engine"], "duration": res["duration"], "cues": len(res["cues"])}))


if __name__ == "__main__":
    main()
