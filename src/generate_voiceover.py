#!/usr/bin/env python3
"""Generate voiceover.mp3 + subtitles.srt from inputs/script.txt using edge-tts (free).

edge-tts 7.x note: boundary chunks default to SentenceBoundary; this script asks for
WordBoundary and groups words into readable cues (breaks at sentence punctuation,
else max ~8 words / ~3 seconds per subtitle line).
"""
import argparse, asyncio, json
from pathlib import Path

import edge_tts

MAX_WORDS_PER_CUE = 8
MAX_CUE_MS = 3000
SENTENCE_END = (".", "!", "?")


def collect_words(chunk, words):
    offset_ms = chunk["offset"] / 10000
    duration_ms = chunk["duration"] / 10000
    words.append({
        "start": offset_ms,
        "end": offset_ms + duration_ms,
        "text": chunk["text"],
    })


def group_cues(words):
    cues, cur = [], []
    for w in words:
        cur.append(w)
        text = w["text"].strip()
        if (len(cur) >= MAX_WORDS_PER_CUE
                or cur[-1]["end"] - cur[0]["start"] >= MAX_CUE_MS
                or text.endswith(SENTENCE_END)):
            cues.append(cur)
            cur = []
    if cur:
        cues.append(cur)
    return cues


def fmt_ms(ms):
    ms = int(round(ms))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(cues):
    blocks = []
    for i, cue in enumerate(cues, 1):
        text = " ".join(w["text"] for w in cue)
        blocks.append(f"{i}\n{fmt_ms(cue[0]['start'])} --> {fmt_ms(cue[-1]['end'])}\n{text}\n")
    return "\n".join(blocks)


async def generate(script_path, config_path, out_dir):
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    voice = cfg.get("voice", "en-US-AndrewNeural")
    rate = cfg.get("voice_rate", "+0%")
    pitch = cfg.get("voice_pitch", "+0Hz")
    text = Path(script_path).read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"Script file is empty: {script_path}")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    mp3_path = out / "voiceover.mp3"
    srt_path = out / "subtitles.srt"

    try:
        communicate = edge_tts.Communicate(
            text, voice=voice, rate=rate, pitch=pitch, boundary="WordBoundary"
        )
    except TypeError:  # edge-tts < 7 has no boundary kwarg
        communicate = edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch)

    submaker = edge_tts.SubMaker()
    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                collect_words(chunk, words)
            elif chunk["type"] == "SentenceBoundary" and hasattr(submaker, "feed"):
                submaker.feed(chunk)  # fallback if WordBoundary unavailable

    if words:
        srt_text = to_srt(group_cues(words))
    elif getattr(submaker, "cues", None):
        srt_text = submaker.get_srt()
    else:
        raise SystemExit("No subtitle timing data returned by edge-tts; cannot build SRT.")
    srt_path.write_text(srt_text, encoding="utf-8")
    print(f"[ok] voice={voice}")
    print(f"[ok] wrote {mp3_path} ({mp3_path.stat().st_size} bytes)")
    print(f"[ok] wrote {srt_path} ({len(srt_text.splitlines())} lines)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", default="inputs/script.txt")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--out-dir", default="output")
    a = ap.parse_args()
    asyncio.run(generate(a.script, a.config, a.out_dir))
