#!/usr/bin/env python3
"""Render a Kai intro scene end to end: walk in, settle, say the line.

    python3 scene_intro.py --parts ../source/parts_sheet_v3.png \
                           --face  ../source/face_sheet_v3.png \
                           --audio line.mp3 --out out.mp4

Everything is drawn from the character's own sheets. Paths default to the character's
source folder next to this script, so the same code runs for another character by
pointing --parts and --face at their sheets.
"""
import argparse, os, subprocess, sys, tempfile, wave
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kaibody import Parts, Body

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "source"

LINE = "أهلاً، مساء الخير، أنا اسمي كاي."


def envelope(audio_path, fps, n_frames, offset_s):
    """Per-frame loudness of the line, 0..1, in the clip's own frame grid."""
    import tempfile
    wav = Path(tempfile.gettempdir()) / "kai_env.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio_path),
                    "-ac", "1", "-ar", "16000", str(wav)], check=True)
    with wave.open(str(wav)) as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    hop = sr / fps
    env = np.zeros(n_frames)
    for i in range(n_frames):
        t = i / fps - offset_s
        a, b = int(t * sr), int((t + 1.0 / fps) * sr)
        if b <= 0 or a >= len(data):
            continue
        seg = data[max(0, a):min(len(data), b)]
        if len(seg):
            env[i] = float(np.sqrt(np.mean(seg ** 2)))
    peak = env.max() or 1.0
    return env / peak


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", default=str(SRC / "parts_sheet_v3.png"))
    ap.add_argument("--face", default=str(SRC / "face_sheet_v3.png"))
    ap.add_argument("--reference", default=str(SRC / "reference.png"),
                    help="full-body drawing the head is taken from, hair included")
    ap.add_argument("--audio", default=None, help="line to mime; the mouth follows its loudness")
    ap.add_argument("--out", default="kai_intro.mp4")
    ap.add_argument("--frames-dir", default=str(Path(tempfile.gettempdir()) / "kai_frames"))
    ap.add_argument("--width", type=int, default=942)
    ap.add_argument("--height", type=int, default=1672)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--walk-seconds", type=float, default=2.0)
    ap.add_argument("--settle-seconds", type=float, default=0.5)
    ap.add_argument("--talk-seconds", type=float, default=4.6)
    ap.add_argument("--figure-height", type=int, default=1180)
    a = ap.parse_args()

    parts = Parts(a.parts, a.face, a.reference)
    body = Body(parts, height_px=a.figure_height)

    walk_n = int(round(a.walk_seconds * a.fps))
    settle_n = int(round(a.settle_seconds * a.fps))
    talk_n = int(round(a.talk_seconds * a.fps))
    n = walk_n + settle_n + talk_n
    talk_start = (walk_n + settle_n) / a.fps

    env = envelope(a.audio, a.fps, n, talk_start) if a.audio else np.zeros(n)

    out_dir = Path(a.frames_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("f*.png"):
        f.unlink()

    blinks = {int(talk_start * a.fps) + 22, int(talk_start * a.fps) + 71}
    cycle = 24.0                      # frames per full stride (two steps)
    for i in range(n):
        if i < walk_n:
            phase = 2 * np.pi * (i / cycle)
            bob = -abs(np.sin(phase)) * 5.0
            lean = 1.2 * np.sin(phase)
            mouth, blink, lift = "closed", False, 0.0
        elif i < walk_n + settle_n:
            k = (i - walk_n) / max(1, settle_n)
            phase = (1 - k) * 2 * np.pi * ((walk_n - 1) / cycle)
            bob = -(1 - k) * 4.0
            lean = (1 - k) * 0.6
            mouth, blink, lift = "closed", False, 0.0
        else:
            phase = 0.0
            bob = -0.8 * np.sin((i - walk_n - settle_n) / a.fps * 2 * np.pi * 0.5)
            lean = 0.4 * np.sin((i - walk_n - settle_n) / a.fps * 2 * np.pi * 0.25)
            e = env[i]
            mouth = "open" if e > 0.55 else ("mid" if e > 0.30 else "closed")
            blink = any(0 <= i - b < 3 for b in blinks)
            lift = e
        frame = body.pose(leg_phase=phase, arm_phase=phase, bob=bob, lean=lean,
                          mouth=mouth, blink=blink, talk_lift=lift)
        canvas = Image.new("RGB", (a.width, a.height), (255, 255, 255))
        fw, fh = frame.size
        scale = min(1.0, (a.height * 0.92) / fh)
        if scale < 1.0:
            frame = frame.resize((int(fw * scale), int(fh * scale)), Image.LANCZOS)
            fw, fh = frame.size
        canvas.paste(frame, ((a.width - fw) // 2, int(a.height * 0.955) - fh), frame)
        canvas.save(out_dir / ("f%04d.png" % i))

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps),
           "-i", str(out_dir / "f%04d.png")]
    if a.audio:
        cmd += ["-ss", "0", "-i", str(a.audio), "-af", "adelay=%d|%d" % (int(talk_start * 1000), int(talk_start * 1000))]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart"]
    if a.audio:
        cmd += ["-c:a", "aac", "-b:a", "160k", "-shortest"]
    cmd += [str(a.out)]
    subprocess.run(cmd, check=True)
    print("wrote", a.out, "frames", n, "duration %.3fs" % (n / a.fps))


if __name__ == "__main__":
    main()
