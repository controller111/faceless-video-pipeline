#!/usr/bin/env python3
"""Generate voiceover.mp3 + subtitles.srt from inputs/script.txt using edge-tts (free)."""
import argparse, asyncio, json
from pathlib import Path

import edge_tts


def build_srt_fallback(submaker):
    """Build SRT manually if the installed edge-tts has no get_srt()."""
    subs = getattr(submaker, "subs", None)
    offsets = getattr(submaker, "offset", None)
    if subs is None or offsets is None:
        raise RuntimeError(
            "This edge-tts version cannot export SRT; run: pip install -U 'edge-tts>=6.1.10'"
        )

    def fmt(ticks):  # offsets are in 100ns units
        ms = ticks // 10000
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    blocks = []
    for i, ((start, dur), text) in enumerate(zip(offsets, subs), 1):
        blocks.append(f"{i}\n{fmt(start)} --> {fmt(start + dur)}\n{text}\n")
    return "\n".join(blocks)


async def generate(script_path, config_path, out_dir):
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    voice = cfg.get("voice", "ar-EG-ShakirNeural")
    rate = cfg.get("voice_rate", "+0%")
    pitch = cfg.get("voice_pitch", "+0Hz")
    text = Path(script_path).read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"Script file is empty: {script_path}")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    mp3_path = out / "voiceover.mp3"
    srt_path = out / "subtitles.srt"

    submaker = edge_tts.SubMaker()
    communicate = edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch)
    with open(mp3_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                submaker.create_sub((chunk["offset"], chunk["duration"]), chunk["text"])

    srt_text = submaker.get_srt() if hasattr(submaker, "get_srt") else build_srt_fallback(submaker)
    srt_path.write_text(srt_text, encoding="utf-8")
    print(f"[ok] voice={voice}")
    print(f"[ok] wrote {mp3_path} ({mp3_path.stat().st_size} bytes)")
    print(f"[ok] wrote {srt_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", default="inputs/script.txt")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--out-dir", default="output")
    a = ap.parse_args()
    asyncio.run(generate(a.script, a.config, a.out_dir))
