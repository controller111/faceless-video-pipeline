#!/usr/bin/env python3
"""Kai walks: his eight drawn walk phases, cut from the sequence sheet and cycled.

    python3 scene_walk.py --out walk.mp4

Each phase is one of his own drawings, sliced out of the sheet by equal pitch,
scaled by one shared factor and registered on one sole line, so the body keeps
the up-and-down his drawings give it and the feet stay on the ground. Nothing is
redrawn and nothing is rotated: the stride is his.

Paths default to the character's own source folder next to this script.
"""
import argparse, subprocess, sys, tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "source"
INK_MIN = 245


def phases(sheet_path, count):
    """The drawn phases, in order, each cut from its own slot on the sheet."""
    rgb = np.asarray(Image.open(sheet_path).convert("RGB"))
    ink = rgb.min(axis=2) < INK_MIN
    ys, xs = np.where(ink)
    x0, x1 = xs.min(), xs.max() + 1
    pitch = (x1 - x0) / float(count)
    out = []
    for k in range(count):
        cx0, cx1 = int(round(x0 + k * pitch)), int(round(x0 + (k + 1) * pitch))
        cell = ink[:, cx0:cx1]
        rows = np.where(cell.any(axis=1))[0]
        cols = np.where(cell.any(axis=0))[0]
        y0, y1 = rows.min(), rows.max() + 1
        px0, px1 = cx0 + cols.min(), cx0 + cols.max() + 1
        crop = rgb[y0:y1, px0:px1]
        m = crop.min(axis=2) < INK_MIN
        m = ndi.binary_fill_holes(ndi.binary_closing(m, np.ones((5, 5))))
        out.append({"img": Image.fromarray(np.dstack([crop, (m * 255).astype(np.uint8)]), "RGBA"),
                    "h": y1 - y0, "w": px1 - px0, "top_rows": crop[: max(1, int((y1 - y0) * 0.40))]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default=str(SRC / "sequences" / "walk.png"))
    ap.add_argument("--count", type=int, default=8, help="phases drawn on the sheet")
    ap.add_argument("--out", default="kai_walk.mp4")
    ap.add_argument("--frames-dir", default=str(Path(tempfile.gettempdir()) / "kai_walk_frames"))
    ap.add_argument("--width", type=int, default=942)
    ap.add_argument("--height", type=int, default=1672)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--figure-height", type=int, default=1400)
    ap.add_argument("--frames-per-pose", type=int, default=3)
    ap.add_argument("--strides", type=float, default=3.0, help="how many full cycles")
    ap.add_argument("--travel", type=float, default=None,
                    help="how far he crosses the frame; default matches his stride")
    ap.add_argument("--start-x", type=float, default=None,
                    help="where he starts, in output pixels from the left edge of the figure")
    ap.add_argument("--end-cx", type=float, default=None,
                    help="where the middle of the figure sits on the last frame, so a cut "
                         "to the standing scene keeps him in place")
    a = ap.parse_args()

    ph = phases(a.sheet, a.count)
    med = float(np.median([p["h"] for p in ph]))

    def step_px(p):
        """How far apart the two shoes are drawn: that is his step length."""
        alpha = np.asarray(p["img"])[:, :, 3] > 0
        band = alpha[int(alpha.shape[0] * 0.88):, :]
        cols = band.any(axis=0)
        runs, s0 = [], None
        for i, v in enumerate(cols):
            if v and s0 is None:
                s0 = i
            if not v and s0 is not None:
                runs.append((s0, i))
                s0 = None
        if s0 is not None:
            runs.append((s0, len(cols)))
        runs = [r for r in runs if r[1] - r[0] > 8]
        if len(runs) < 2:
            return None
        return abs((runs[0][0] + runs[0][1]) / 2.0 - (runs[-1][0] + runs[-1][1]) / 2.0)

    steps = [v for v in (step_px(p) for p in ph) if v]
    step = float(np.median(steps)) if steps else med * 0.25
    scale = a.figure_height / med

    # one anchor per phase: the middle of the head-and-torso rows, so the body
    # stays put while the legs swing under it
    for p in ph:
        rows = p["top_rows"]
        m = rows.min(axis=2) < INK_MIN
        cols = np.where(m.any(axis=0))[0]
        p["anchor"] = (cols.min() + cols.max() + 1) / 2.0
        p["scaled"] = p["img"].resize((max(1, int(round(p["w"] * scale))),
                                       max(1, int(round(p["h"] * scale)))), Image.LANCZOS)

    n = int(round(a.strides * a.count * a.frames_per_pose))
    sole = int(a.height * 0.955)
    # one stride is two steps, so he covers 2 * step * scale per cycle: travel at
    # that rate and the planted foot does not skate
    if a.travel is None:
        a.travel = 2.0 * step * scale * a.strides
    fig_w = ph[0]["scaled"].size[0]
    start_x = a.start_x if a.start_x is not None else -(fig_w + a.width * 0.05)
    if a.end_cx is not None:
        p0 = ph[0]
        off = p0["anchor"] * (p0["scaled"].size[1] / float(p0["h"]))
        start_x = a.end_cx - fig_w / 2.0 - a.width / 2.0 + off - a.travel

    out_dir = Path(a.frames_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("f*.png"):
        f.unlink()

    for i in range(n):
        k = (i // a.frames_per_pose) % a.count
        p = ph[k]
        t = i / max(1, n - 1)
        x = start_x + a.travel * t
        canvas = Image.new("RGB", (a.width, a.height), (255, 255, 255))
        img = p["scaled"]
        px = int(round(x + (a.width / 2.0) - p["anchor"] * (p["scaled"].size[1] / float(p["h"]))))
        canvas.paste(img, (px, sole - img.size[1]), img)
        canvas.save(out_dir / ("f%04d.png" % i))

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps),
           "-i", str(out_dir / "f%04d.png"),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
           "-movflags", "+faststart", str(a.out)]
    subprocess.run(cmd, check=True)
    print("wrote", a.out, "frames", n, "%.3fs" % (n / a.fps),
          "sheet scale %.2fx" % scale, "figure h %d" % med,
          "step %.0f px" % step, "travel %.0f px" % a.travel)


if __name__ == "__main__":
    main()
