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


def phases(sheet_path, count, band=(0.22, 0.62)):
    """The drawn phases, in order, each cut out of the sheet."""
    rgb = np.asarray(Image.open(sheet_path).convert("RGB"))
    loose = rgb.min(axis=2) < INK_MIN          # every pixel that is drawing
    strict = rgb.min(axis=2) < 200             # solid drawing, no jpeg haze
    ys, xs = np.where(loose)
    y0all, y1all = ys.min(), ys.max() + 1

    # The figures are packed, and their arms cross into the next figure's cell, so
    # find each one by a band that stays clear of the others and cut midway.
    rows = loose[y0all + int((y1all - y0all) * band[0]):y0all + int((y1all - y0all) * band[1]), :]
    prof = rows.sum(axis=0)
    runs, start = [], None
    for c, v in enumerate(prof > 0):
        if v and start is None:
            start = c
        if not v and start is not None:
            if c - start > 40:
                runs.append((start, c))
            start = None
    if start is not None and len(prof) - start > 40:
        runs.append((start, len(prof)))
    if len(runs) != count:
        raise SystemExit("found %d figures on the sheet, expected %d" % (len(runs), count))
    centres = [(a + b) / 2.0 for a, b in runs]
    # cut where the sheet is emptiest between two figures, not at the midpoint: a
    # pointing hand reaches across the midpoint and would be sliced off
    full = loose.sum(axis=0)
    cuts = [0.0]
    for k in range(1, count):
        lo, hi = int(centres[k - 1] + 60), int(centres[k] - 30)
        if hi - lo >= 10:
            j = int(np.argmin(full[lo:hi]))
            cuts.append(float(lo + j) if full[lo + j] < 60 else (centres[k - 1] + centres[k]) / 2.0)
        else:
            cuts.append((centres[k - 1] + centres[k]) / 2.0)
    cuts.append(float(rgb.shape[1]))

    out = []
    for k in range(count):
        cx0, cx1 = int(round(cuts[k])), int(round(cuts[k + 1]))
        cell = strict[:, cx0:cx1].copy()
        # a neighbour's hand reaches into this cell and touches ours; erode to break
        # the bridge, then drop any edge-touching fragment that is not our body
        e = ndi.binary_erosion(cell, np.ones((3, 3)))
        el, en = ndi.label(ndi.binary_closing(e, np.ones((3, 3))))
        if en > 1:
            esz = ndi.sum(e, el, range(1, en + 1))
            big = int(np.argmax(esz)) + 1
            drop = np.zeros_like(cell)
            for i in range(1, en + 1):
                if i == big or esz[i - 1] > 0.25 * esz[big - 1]:
                    continue
                piece = (el == i)
                if piece[:, 0].any() or piece[:, -1].any():
                    drop |= ndi.binary_dilation(piece, np.ones((3, 3)), iterations=3)
            cell &= ~drop
        lab, n_lab = ndi.label(ndi.binary_closing(cell, np.ones((3, 3))))
        if n_lab == 0:
            raise SystemExit("empty cell %d" % k)
        if n_lab > 1:
            # the body this cell is centred on, not the neighbour's arm left behind
            col = lab[:, cell.shape[1] // 2]
            col = col[col > 0]
            keep = int(np.bincount(col).argmax()) if len(col) else \
                   int(np.argmax(ndi.sum(cell, lab, range(1, n_lab + 1)))) + 1
        else:
            keep = 1
        body = (lab == keep)
        rows2 = np.where(body.any(axis=1))[0]
        cols2 = np.where(body.any(axis=0))[0]
        y0, y1 = rows2.min(), rows2.max() + 1
        px0, px1 = cx0 + cols2.min(), cx0 + cols2.max() + 1
        crop = rgb[y0:y1, px0:px1]
        # the mask is the body itself, filled inside, plus the soft edge of its own ink
        m = ndi.binary_fill_holes(body[y0:y1, cols2.min():cols2.max() + 1])
        m = m & (loose[y0:y1, px0:px1] | ndi.binary_erosion(m, np.ones((3, 3))))
        out.append({"img": Image.fromarray(np.dstack([crop, (m * 255).astype(np.uint8)]), "RGBA"),
                    "h": y1 - y0, "w": px1 - px0,
                    "anchor": centres[k] - px0})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default=str(SRC / "sequences" / "walk.png"))
    ap.add_argument("--count", type=int, default=8, help="phases drawn on the sheet")
    ap.add_argument("--band", default="0.22,0.62",
                    help="slice of the figure height used to find each figure; pick a band where "
                         "the figures do not touch, heads or legs")
    ap.add_argument("--out", default="kai_walk.mp4")
    ap.add_argument("--frames-dir", default=str(Path(tempfile.gettempdir()) / "kai_walk_frames"))
    ap.add_argument("--width", type=int, default=942)
    ap.add_argument("--height", type=int, default=1672)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--figure-height", type=int, default=1400)
    ap.add_argument("--frames-per-pose", type=int, default=3)
    ap.add_argument("--strides", type=float, default=3.0, help="how many full cycles")
    ap.add_argument("--frames", type=int, default=None,
                    help="cut the clip to this many frames at the true stride rate")
    ap.add_argument("--travel", type=float, default=None,
                    help="how far he crosses the frame; default matches his stride")
    ap.add_argument("--start-x", type=float, default=None,
                    help="raw offset: 0 puts his torso on the centre line")
    ap.add_argument("--left-edge", type=float, default=None,
                    help="keep his leftmost pixel at least this far inside the frame, so the "
                         "first frame is a whole figure and not a cut edge against white")
    ap.add_argument("--end-cx", type=float, default=None,
                    help="where his torso sits on the last frame, so a cut to the standing "
                         "scene keeps him in place")
    a = ap.parse_args()

    ph = phases(a.sheet, a.count, tuple(float(x) for x in a.band.split(",")))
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

    # the anchor is the cell centre, so the body stays put while the legs swing
    for p in ph:
        p["scaled"] = p["img"].resize((max(1, int(round(p["w"] * scale))),
                                       max(1, int(round(p["h"] * scale)))), Image.LANCZOS)

    n = a.frames if a.frames else int(round(a.strides * a.count * a.frames_per_pose))
    sole = int(a.height * 0.955)
    # one stride is two steps, so he covers 2 * step * scale per cycle: travel at
    # that rate and the planted foot does not skate
    per_frame = 2.0 * step * scale / (a.count * a.frames_per_pose)
    if a.travel is not None:
        per_frame = a.travel / max(1, n - 1)
    a.travel = per_frame * (n - 1)
    fig_w = max(p["scaled"].size[0] for p in ph)
    offs = [p["anchor"] * (p["scaled"].size[1] / float(p["h"])) for p in ph]
    half = a.width / 2.0
    if a.start_x is not None:
        start_x = a.start_x
    elif a.left_edge is not None:
        start_x = a.left_edge - half + max(offs)
    else:
        start_x = -(fig_w + a.width * 0.05)
    if a.end_cx is not None:
        start_x = a.end_cx - half - per_frame * (n - 1)

    out_dir = Path(a.frames_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("f*.png"):
        f.unlink()

    for i in range(n):
        k = (i // a.frames_per_pose) % a.count
        p = ph[k]
        x = start_x + per_frame * i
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
