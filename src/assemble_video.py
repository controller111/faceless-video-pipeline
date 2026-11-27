#!/usr/bin/env python3
"""Auto-edit: combine stock clips + voiceover.mp3 into output/final.mp4.

Uses MoviePy (FFmpeg bundled via imageio-ffmpeg). Clips are trimmed/looped
to cover the voiceover length, joined with a crossfade, resized to the
config resolution, and subtitles are burned in when burn_subtitles=true.
"""
import argparse, json, subprocess, sys
from pathlib import Path

try:
    from moviepy import (
        AudioFileClip, VideoFileClip, concatenate_videoclips, vfx,
    )
except ImportError:  # moviepy < 2.0
    from moviepy.editor import (
        AudioFileClip, VideoFileClip, concatenate_videoclips,
    )
    import moviepy.video.fx.all as _fxall  # noqa


def load_clips(footage_dir, duration, cfg, rng_seed=42):
    import random
    files = sorted(p for p in Path(footage_dir).glob("*.mp4"))
    if not files:
        raise SystemExit(
            f"No clips in {footage_dir}. Run fetch_footage.py with an API key, "
            "or drop your own .mp4 files there."
        )
    random.seed(rng_seed)
    random.shuffle(files)
    w, h = cfg["resolution"]["width"], cfg["resolution"]["height"]
    fade = float(cfg.get("crossfade_seconds", 0.5))
    min_s, max_s = float(cfg.get("clip_min_seconds", 3)), float(cfg.get("clip_max_seconds", 8))

    picked, total, idx = [], 0.0, 0
    while total < duration + fade:
        f = files[idx % len(files)]
        idx += 1
        try:
            clip = VideoFileClip(str(f))
        except Exception as e:
            print(f"[warn] skipping {f}: {e}", file=sys.stderr)
            if idx > 4 * len(files):
                raise
            continue
        target = min(max(min_s, duration - total), max_s)
        if clip.duration < target:  # loop short clips
            n = int(target // clip.duration) + 1
            clip = concatenate_videoclips([clip] * n)
        clip = clip.subclipped(0, min(target, clip.duration)) if hasattr(clip, "subclipped") \
            else clip.subclip(0, min(target, clip.duration))
        clip = clip.resized(width=w) if hasattr(clip, "resized") else clip.resize(width=w)
        # center-crop to exact height if needed
        cw, ch = clip.size
        if abs(ch - h) > 2:
            clip = clip.cropped(y1=max(0, (ch - h) / 2), height=min(h, ch)) if hasattr(clip, "cropped") \
                else clip.crop(y1=max(0, (ch - h) / 2), height=min(h, ch))
        if fade > 0 and picked:
            try:
                clip = clip.with_effects([vfx.CrossFadeIn(fade)])
            except Exception:
                pass
        picked.append(clip)
        total += clip.duration - (fade if len(picked) > 1 else 0)
    return picked, fade


def burn_subtitles(video_path, srt_path, cfg):
    """Burn SRT into the video using the ffmpeg binary bundled by imageio-ffmpeg."""
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    size = int(cfg.get("subtitle_fontsize", 14))
    color = cfg.get("accent_color", "#FFD166").lstrip("#")
    ass_color = f"&H{color[4:6]}{color[2:4]}{color[0:2]}&"  # BBGGRR for libass
    style = f"FontSize={size},PrimaryColour={ass_color},OutlineColour=&H80000000,BorderStyle=1,Outline=1,Alignment=2,MarginV=40"
    out = str(video_path).replace(".mp4", "_subtitled.mp4")
    cmd = [
        ff, "-y", "-i", str(video_path),
        "-vf", f"subtitles={srt_path}:force_style='{style}'",
        "-c:a", "copy", out,
    ]
    subprocess.run(cmd, check=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--footage-dir", default="assets/footage")
    ap.add_argument("--audio", default="output/voiceover.mp3")
    ap.add_argument("--srt", default="output/subtitles.srt")
    ap.add_argument("--out", default="output/final.mp4")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))

    audio = AudioFileClip(a.audio)
    print(f"[info] voiceover duration: {audio.duration:.1f}s")
    clips, fade = load_clips(a.footage_dir, audio.duration, cfg)
    video = concatenate_videoclips(clips, method="compose", padding=-fade if fade > 0 else 0)
    video = video.with_audio(audio) if hasattr(video, "with_audio") else video.set_audio(audio)

    music = Path(cfg.get("music_file", ""))
    if music.is_file():
        m = AudioFileClip(str(music))
        vol = float(cfg.get("music_volume", 0.12))
        try:
            m = m.with_effects([__import__("moviepy").afx.MultiplyVolume(vol)])
        except Exception:
            m = m.volumex(vol)
        if m.duration < audio.duration:
            n = int(audio.duration // m.duration) + 1
            from moviepy import concatenate_audioclips
            m = concatenate_audioclips([m] * n)
        m = m.subclipped(0, audio.duration) if hasattr(m, "subclipped") else m.subclip(0, audio.duration)
        try:
            from moviepy import CompositeAudioClip
            video = video.with_audio(CompositeAudioClip([audio, m]))
        except Exception as e:
            print(f"[warn] music mix skipped: {e}", file=sys.stderr)

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    video.write_videofile(a.out, fps=int(cfg.get("fps", 30)), codec="libx264", audio_codec="aac")
    print(f"[ok] wrote {a.out}")

    if cfg.get("burn_subtitles") and Path(a.srt).is_file():
        final = burn_subtitles(a.out, a.srt, cfg)
        print(f"[ok] wrote {final}")
    else:
        print(f"[info] subtitles kept as separate file: {a.srt}")


if __name__ == "__main__":
    main()
