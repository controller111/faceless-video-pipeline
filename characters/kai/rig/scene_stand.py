#!/usr/bin/env python3
"""Kai stands and says his line: one drawn pose, breathing, a blink, a talking mouth.

    python3 scene_stand.py --audio ../source/line.mp3 --out out.mp4

The figure is his reference drawing used whole, so no limb can float, gap or show
bare skin: nothing is assembled from parts. Only the eyes (for a blink) and the
mouth (for talking) are swapped, and both come from the face sheet.

Paths default to the character's own source folder next to this script, so the
same code runs for another character by pointing --reference, --face and --audio
at their files.
"""
import argparse, subprocess, sys, tempfile, wave
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kaibody import Figure

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "source"

LINE = "أهلاً، مساء الخير، أنا اسمي كاي."


def envelope(audio_path, fps, n_frames, offset_s):
    """Per-frame loudness of the line, 0..1, on the clip's own frame grid."""
    wav = Path(tempfile.gettempdir()) / "kai_stand_env.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio_path),
                    "-ac", "1", "-ar", "16000", str(wav)], check=True)
    with wave.open(str(wav)) as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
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
    ap.add_argument("--reference", default=str(SRC / "reference.png"),
                    help="full standing drawing; used whole as the body")
    ap.add_argument("--face", default=str(SRC / "face_sheet_v3.png"))
    ap.add_argument("--audio", default=str(SRC / "line.mp3"))
    ap.add_argument("--out", default="kai_stand.mp4")
    ap.add_argument("--frames-dir", default=str(Path(tempfile.gettempdir()) / "kai_stand_frames"))
    ap.add_argument("--width", type=int, default=942)
    ap.add_argument("--height", type=int, default=1672)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--figure-height", type=int, default=1400)
    ap.add_argument("--lead-seconds", type=float, default=0.35, help="silence before the line")
    ap.add_argument("--tail-seconds", type=float, default=0.45, help="hold after the line")
    ap.add_argument("--breath-seconds", type=float, default=3.6, help="one slow breath")
    ap.add_argument("--breath-px", type=float, default=3.0, help="how far the chest rises")
    ap.add_argument("--blinks", default="1.15,3.45", help="seconds, comma separated")
    ap.add_argument("--eye-box", action="append", default=None,
                    help="x0,y0,x1,y1 in the reference crop; repeat once per eye")
    ap.add_argument("--mouth-box", default=None, help="x0,y0,x1,y1 in the reference crop")
    ap.add_argument("--mouth-states", default=None,
                    help="state=piece_index:width_frac pairs, comma separated, e.g. "
                         "closed=3:0.58,mid=2:0.74,open=6:0.9; 'ref' keeps the drawing's own mouth")
    a = ap.parse_args()

    def box(v):
        return tuple(int(x) for x in v.split(",")) if v else None

    pieces = None
    if a.mouth_states:
        pieces = {}
        for part in a.mouth_states.split(","):
            k, v = part.split("=")
            k, v = k.strip(), v.strip()
            pieces[k] = "ref" if v == "ref" else (int(v.split(":")[0]), float(v.split(":")[1]))
    fig = Figure(a.reference, a.face, height_px=a.figure_height,
                 eyes=[box(b) for b in a.eye_box] if a.eye_box else None,
                 mouth=box(a.mouth_box), mouth_pieces=pieces)

    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "default=nw=1:nk=1", str(a.audio)],
                               capture_output=True, text=True, check=True).stdout.strip())
    total = a.lead_seconds + dur + a.tail_seconds
    n = int(round(total * a.fps))
    env = envelope(a.audio, a.fps, n, a.lead_seconds)
    blinks = [int(round(float(t) * a.fps)) for t in a.blinks.split(",") if t.strip()]

    out_dir = Path(a.frames_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("f*.png"):
        f.unlink()

    states = {}
    for i in range(n):
        t = i / a.fps
        e = env[i]
        mouth = "open" if e > 0.55 else ("mid" if e > 0.28 else "closed")
        blink = any(0 <= i - b < 2 for b in blinks)
        key = (mouth, blink)
        if key not in states:
            states[key] = fig.face_state(blink=blink, mouth=mouth)
        sprite = states[key]

        # breathing: the whole drawing stretches a few pixels taller from the soles up,
        # so the feet stay planted and the chest moves
        k = 1.0 + (a.breath_px / a.figure_height) * (0.5 - 0.5 * np.cos(2 * np.pi * t / a.breath_seconds))
        h = int(round(a.figure_height * k))
        w = int(round(h * sprite.size[0] / sprite.size[1]))
        fr = sprite.resize((w, h), Image.LANCZOS)

        canvas = Image.new("RGB", (a.width, a.height), (255, 255, 255))
        sole = int(a.height * 0.955)
        canvas.paste(fr, ((a.width - w) // 2, sole - h), fr)
        canvas.save(out_dir / ("f%04d.png" % i))

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps),
           "-i", str(out_dir / "f%04d.png"),
           "-itsoffset", "%.3f" % a.lead_seconds, "-i", str(a.audio),
           "-af", "apad=whole_dur=%.3f" % total,
           "-t", "%.3f" % total,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "160k", str(a.out)]
    subprocess.run(cmd, check=True)
    print("wrote", a.out, "frames", n, "duration %.3fs" % (n / a.fps),
          "eyes", fig.eye_boxes, "mouth", fig.mouth_box)


if __name__ == "__main__":
    main()
