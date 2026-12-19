#!/usr/bin/env python3
"""Whole-figure renderer: one drawing per pose, no parts.

The drawing is cut off its white background, scaled so its ink is the character's
figure height, planted on the clip frame, and rendered through a camera move. A
drawing that carries its own face needs nothing else; a blank-face talking drawing
gets the character's eye pair and mouth set placed from a face box that is fitted
and printed before anything is rendered.

    python3 rig/wholefigure.py still --drawing pose.png --out still.png
    python3 rig/wholefigure.py still --drawing pose.png --out still.png --camera 1.3,0.5,0.34
    python3 rig/wholefigure.py face  --drawing talk.png --face sheet.png
    python3 rig/wholefigure.py clip  --shots shots.json --out clip.mp4

Shot list:

    {"frame": [942, 1672], "fps": 24, "figure_height": 1386,
     "shots": [
       {"drawing": "poses/stand.png", "seconds": 2.0,
        "camera": [{"t": 0, "zoom": 1.0, "x": 0.5, "y": 0.5},
                   {"t": 2.0, "zoom": 1.12, "x": 0.5, "y": 0.38}]},
       {"drawing": "poses/wave.png", "seconds": 1.5}
     ]}

A shot with no camera holds still. Zoom is a crop factor on the composed frame
(1.0 = the whole frame, 1.3 = a third closer), x and y are the crop's centre as
fractions of the frame, and keys are eased between with a smoothstep.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
from partcard import FaceSheet, draw_face, _fit  # noqa: E402  (shared face kit)

FRAME = (942, 1672)          # the clip frame
FIGURE_PX = 960              # the figure's ink height on the frame, per the pose-drawing spec
SOLE = 0.955                 # the sole line, as a fraction of the frame height
WHITE = 242                  # a channel at or above this is background white
FACE_DEFAULTS = dict(eye_cx=0.48, eye_cy=0.40, eye_w=0.60,
                     mouth_cx=0.64, mouth_cy=0.71, mouth_w=0.22)


# ----------------------------------------------------------------- the figure

def background(rgb: np.ndarray) -> np.ndarray:
    """White that reaches the border. Interior white (a tee, a shoe) stays figure."""
    seed = (rgb >= WHITE).all(axis=2)
    lab, n = ndi.label(seed, structure=np.ones((3, 3)))
    if n == 0:
        return np.zeros(seed.shape, bool)
    edge = np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]])
    touching = set(int(v) for v in np.unique(edge) if v)
    return np.isin(lab, list(touching))


def cut(path: Path, region=None, drop_small: float = 0.0):
    """The drawing as RGBA with its white background removed, plus its ink box.

    drop_small removes ink masses smaller than that fraction of the largest, for a
    cell label or a speck that is not part of the figure. 0 keeps everything.
    """
    img = Image.open(path).convert("RGB")
    if region:
        img = img.crop(tuple(int(v) for v in region))
    rgb = np.asarray(img).astype(int)
    bg = background(rgb)
    ink = ~bg
    if drop_small > 0:
        lab, n = ndi.label(ink, structure=np.ones((3, 3)))
        if n > 1:
            sizes = ndi.sum(ink, lab, range(1, n + 1))
            keep = [i + 1 for i, s in enumerate(sizes) if s >= drop_small * sizes.max()]
            ink = np.isin(lab, keep)
    alpha = np.where(ink, 255, 0).astype(np.uint8)
    out = Image.fromarray(np.dstack([np.asarray(img), alpha]), "RGBA")
    ys, xs = np.where(alpha > 0)
    if len(ys) == 0:
        raise SystemExit("%s: no ink on the drawing" % path)
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    return out, box


def ink_parts(fig: Image.Image, box):
    """How many separate masses the ink is, biggest first. One drawing should be one."""
    a = np.asarray(fig)[:, :, 3] > 0
    lab, n = ndi.label(a, structure=np.ones((3, 3)))
    if n <= 1:
        return [int(a.sum())]
    sizes = ndi.sum(a, lab, range(1, n + 1))
    sizes = sorted((int(s) for s in sizes if s >= 200), reverse=True)
    return sizes or [int(a.sum())]


def scaled(fig: Image.Image, box, figure_px: int) -> Image.Image:
    """Scale so the ink is figure_px tall, keeping its own aspect."""
    x0, y0, x1, y1 = box
    ink = fig.crop((x0, y0, x1, y1))
    sc = figure_px / float(y1 - y0)
    return ink.resize((max(1, int(round(ink.size[0] * sc))),
                       max(1, int(round(ink.size[1] * sc)))), Image.LANCZOS)


def compose(fig: Image.Image, frame, margin: int = 8):
    """Plant the scaled figure on a white canvas. Returns (canvas, anchor, cy).

    An upright figure stands on the sole line, so every standing shot shares a floor.
    A figure wider than it is tall is a lying or horizontal pose: pinning it to the sole
    line would leave most of a vertical frame empty above it, so it is centred in the
    canvas instead and cy says where that is. margin is the white space kept around the
    figure, which is what a pan travels through at zoom 1.0.
    """
    W, H = frame
    horizontal = fig.size[0] > fig.size[1]
    need_w = max(W, fig.size[0] + 2 * margin)
    if horizontal:
        need_h = max(H, fig.size[1] + 2 * margin)
        out = Image.new("RGB", (need_w, need_h), (255, 255, 255))
        top = (need_h - fig.size[1]) // 2
        out.paste(fig, ((need_w - fig.size[0]) // 2, top), fig)
        cy = (top + fig.size[1] / 2.0) / need_h
        return out, "centre", cy
    need_h = max(H, int(np.ceil(fig.size[1] / SOLE)) + 1)
    sole = int(need_h * SOLE)
    out = Image.new("RGB", (need_w, need_h), (255, 255, 255))
    out.paste(fig, ((need_w - fig.size[0]) // 2, sole - fig.size[1]), fig)
    cy = (sole - fig.size[1] / 2.0) / need_h
    return out, "sole", cy


def ease(u: float) -> float:
    return u * u * (3.0 - 2.0 * u)


def camera_at(keys, t: float):
    """Zoom and centre at time t, eased between keys."""
    if not keys:
        return 1.0, 0.5, 0.5
    if len(keys) == 1 or t <= keys[0]["t"]:
        k = keys[0]
        return k.get("zoom", 1.0), k.get("x", 0.5), k.get("y", 0.5)
    for a, b in zip(keys, keys[1:]):
        if t <= b["t"]:
            span = max(1e-6, b["t"] - a["t"])
            u = ease(min(1.0, max(0.0, (t - a["t"]) / span)))
            return (a.get("zoom", 1.0) + (b.get("zoom", 1.0) - a.get("zoom", 1.0)) * u,
                    a.get("x", 0.5) + (b.get("x", 0.5) - a.get("x", 0.5)) * u,
                    a.get("y", 0.5) + (b.get("y", 0.5) - a.get("y", 0.5)) * u)
    k = keys[-1]
    return k.get("zoom", 1.0), k.get("x", 0.5), k.get("y", 0.5)


def through(canvas: Image.Image, zoom: float, cx: float, cy: float, frame) -> Image.Image:
    """The canvas seen through a camera: crop, then back to the frame size.

    cx and cy are the crop's centre as fractions of the canvas, so a canvas wider than
    the frame is what gives a pan somewhere to travel.
    """
    W, H = frame
    CW, CH = canvas.size
    cw, ch = W / max(1.0, zoom), H / max(1.0, zoom)
    x0 = min(max(0.0, cx * CW - cw / 2.0), CW - cw)
    y0 = min(max(0.0, cy * CH - ch / 2.0), CH - ch)
    crop = canvas.crop((int(round(x0)), int(round(y0)),
                        int(round(x0 + cw)), int(round(y0 + ch))))
    return crop.resize((W, H), Image.LANCZOS)


# ----------------------------------------------------------------- the face

def skin_mask(fig: Image.Image) -> np.ndarray:
    a = np.asarray(fig).astype(int)
    r, g, b, al = a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3]
    return (r > 200) & (g > 150) & (r - b > 25) & (r - b < 110) & (r - g < 60) & (al > 40)


def head_box(fig: Image.Image):
    """The head on a drawn figure: the biggest hair mass plus the face skin it touches.

    Works whatever the pose, because it never looks at where the figure is or which way
    up it is. Returns (x0, y0, x1, y1, area) or None.
    """
    a = np.asarray(fig).astype(int)
    r, g, b, al = a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3]
    ink = al > 0
    hair = (r > 150) & (r - b > 80) & (g < 175) & (g > 40) & ink
    hl, hn = ndi.label(hair, structure=np.ones((3, 3)))
    if hn == 0:
        return None
    sizes = ndi.sum(hair, hl, range(1, hn + 1))
    mass = hl == (int(np.argmax(sizes)) + 1)
    skin = skin_mask(fig)
    sl, sn = ndi.label(skin, structure=np.ones((3, 3)))
    if sn:
        near = ndi.binary_dilation(mass, iterations=6)
        ssz = ndi.sum(skin, sl, range(1, sn + 1))
        cands = [i + 1 for i in range(sn) if (sl == i + 1)[near].any()]
        face = sl == (max(cands, key=lambda i: ssz[i - 1]) if cands else int(np.argmax(ssz)) + 1)
    else:
        face = np.zeros(ink.shape, bool)
    head = ndi.binary_fill_holes(mass | face)
    ys, xs = np.where(head)
    if len(ys) == 0:
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1, int(head.sum()))


def fit_face_box(fig: Image.Image, ink_box):
    """The face on a whole drawing: the largest skin area in the head's own band.

    Returns (x0, y0, x1, y1) in the drawing's pixels, the skin above the chin.
    """
    x0, y0, x1, y1 = ink_box
    h = y1 - y0
    skin = skin_mask(fig)
    lab, n = ndi.label(skin, structure=np.ones((3, 3)))
    if n == 0:
        raise SystemExit("no skin in the top of the drawing to fit a face to")
    # a face is the largest skin area that starts in the head's own band; the band
    # only picks the blob, it never cuts one, or a forehead sliver wins
    sizes = ndi.sum(skin, lab, range(1, n + 1))
    objs = ndi.find_objects(lab)
    cands = []
    for i in range(n):
        sl = objs[i]
        if sl is None or sizes[i] < 0.02 * sizes.max():
            continue
        if sl[0].start < y0 + 0.45 * h:
            cands.append((int(sizes[i]), i + 1, sl))
    if not cands:
        raise SystemExit("no skin in the top of the drawing to fit a face to")
    cands.sort(reverse=True)
    _, big, sl = cands[0]
    bx0, by0, bx1, by1 = sl[1].start, sl[0].start, sl[1].stop, sl[0].stop
    # reuse the parts rig's chin rule on the face blob alone
    blob = np.zeros(skin.shape, np.uint8)
    blob[lab == big] = 255
    head = Image.fromarray(np.dstack([np.asarray(fig.convert("RGB")), blob]), "RGBA")
    head = head.crop((bx0, by0, bx1, by1))
    from partcard import face_box as parts_face_box
    fx0, fy0, fx1, fy1 = parts_face_box(head)
    return bx0 + fx0, by0 + fy0, bx0 + fx1, by0 + fy1


def face_numbers(box, fracs):
    x0, y0, x1, y1 = box
    fw, fh = x1 - x0, y1 - y0
    eye_c = (x0 + fracs["eye_cx"] * fw, y0 + fracs["eye_cy"] * fh)
    mouth_c = (x0 + fracs["mouth_cx"] * fw, y0 + fracs["mouth_cy"] * fh)
    return eye_c, fracs["eye_w"] * fw, mouth_c, fracs["mouth_w"] * fw


def place_face(fig: Image.Image, sheet: FaceSheet, box, fracs,
               blink=False, mouth="closed") -> Image.Image:
    """Composite the sheet's eyes and one mouth onto the figure, in its own pixels."""
    eye_c, eye_w, mouth_c, mouth_w = face_numbers(box, fracs)
    x0, y0 = max(0, int(box[0]) - 6), max(0, int(box[1]) - 6)
    x1, y1 = min(fig.size[0], int(box[2]) + 6), min(fig.size[1], int(box[3]) + 6)
    crop = fig.crop((x0, y0, x1, y1))
    local = draw_face(crop, sheet,
                      (eye_c[0] - x0, eye_c[1] - y0), eye_w,
                      (mouth_c[0] - x0, mouth_c[1] - y0), mouth_w,
                      blink, mouth)
    out = fig.copy()
    out.paste(local, (x0, y0))
    return out


# ----------------------------------------------------------------- commands

def build(drawing: Path, figure_px: int, frame, region=None, face=None,
          face_box=None, fracs=None, blink=False, mouth="closed", report=None,
          drop_small=0.0, head_px=None, margin=8):
    """One drawing to one composed canvas. Returns (canvas, info).

    head_px scales the figure so its head is that tall instead of setting the figure
    height, which is how a pose that is not standing is kept at the same scale.
    """
    fig, box = cut(drawing, region, drop_small)
    if head_px:
        hb = head_box(fig)
        if hb is None:
            raise SystemExit("%s: no head found to match" % drawing)
        figure_px = int(round((box[3] - box[1]) * head_px / float(hb[3] - hb[1])))
    parts = ink_parts(fig, box)
    info = {"drawing": str(drawing), "drawing_px": list(fig.size), "ink_box": list(box),
            "ink_px": [box[2] - box[0], box[3] - box[1]], "masses": parts[:5],
            "figure_px": figure_px}
    if len(parts) > 1 and parts[0] and parts[1] > 0.05 * parts[0]:
        info["warning"] = ("the ink is %d separate masses, the second is %.0f%% of the first; "
                           "if the drawing holds more than one figure, pass --region"
                           % (len(parts), 100.0 * parts[1] / parts[0]))
    if face is not None:
        sheet = FaceSheet(Path(face))
        fbox = tuple(int(v) for v in face_box) if face_box else fit_face_box(fig, box)
        eye_c, eye_w, mouth_c, mouth_w = face_numbers(fbox, fracs)
        info["face_box"] = list(fbox)
        info["face_box_px"] = [fbox[2] - fbox[0], fbox[3] - fbox[1]]
        info["eyes"] = {"centre": [round(v, 1) for v in eye_c], "width": round(eye_w, 1)}
        info["mouth"] = {"centre": [round(v, 1) for v in mouth_c], "width": round(mouth_w, 1)}
        fig = place_face(fig, sheet, fbox, fracs, blink, mouth)
    hb = head_box(fig)
    if hb:
        sc = figure_px / float(box[3] - box[1])
        info["head_box"] = list(hb[:4])
        info["head_px"] = [int(round((hb[2] - hb[0]) * sc)), int(round((hb[3] - hb[1]) * sc))]
    small = scaled(fig, box, figure_px)
    canvas, anchor, cy = compose(small, frame, margin)
    info["canvas"] = list(canvas.size)
    info["anchor"] = anchor
    info["cy"] = round(cy, 3)
    info["pan_travel_px"] = max(0, canvas.size[0] - frame[0])
    info["figure_on_canvas"] = list(small.size)
    if report:
        Path(report).write_text(json.dumps(info, indent=1))
    return canvas, info


def cmd_still(a):
    fracs = dict(FACE_DEFAULTS)
    for k in fracs:
        if getattr(a, k) is not None:
            fracs[k] = getattr(a, k)
    frame = (a.width, a.height)
    canvas, info = build(Path(a.drawing), a.figure_height, frame,
                         region=a.region, face=a.face, face_box=a.face_box,
                         fracs=fracs, blink=a.blink, mouth=a.mouth, report=a.report,
                         drop_small=a.drop_small, head_px=a.head_px, margin=a.margin)
    out = canvas
    if a.camera:
        z, cx, cy = (float(v) for v in a.camera.split(","))
        out = through(canvas, z, cx, cy, frame)
    out.save(a.out)
    print("anchor %s, cy %.3f  canvas %dx%d"
          % (info["anchor"], info["cy"], info["canvas"][0], info["canvas"][1]))
    print("wrote %s  frame %dx%d  figure %dx%d px  drawing %dx%d  ink box %s"
          % (a.out, out.size[0], out.size[1], info["figure_on_canvas"][0],
             info["figure_on_canvas"][1], info["drawing_px"][0], info["drawing_px"][1],
             info["ink_box"]))
    if "warning" in info:
        print("note: " + info["warning"])
    if "head_px" in info:
        print("head %d x %d px on the frame (from a %dx%d head in the drawing)"
              % (info["head_px"][0], info["head_px"][1],
                 info["head_box"][2] - info["head_box"][0], info["head_box"][3] - info["head_box"][1]))
    if "face_box" in info:
        print("face box %s (%dx%d px)  eyes centre %s width %.1f  mouth centre %s width %.1f"
              % (info["face_box"], info["face_box_px"][0], info["face_box_px"][1],
                 info["eyes"]["centre"], info["eyes"]["width"],
                 info["mouth"]["centre"], info["mouth"]["width"]))


def cmd_face(a):
    fig, box = cut(Path(a.drawing), a.region, a.drop_small)
    fbox = (tuple(int(v) for v in a.face_box) if a.face_box else fit_face_box(fig, box))
    fracs = dict(FACE_DEFAULTS)
    eye_c, eye_w, mouth_c, mouth_w = face_numbers(fbox, fracs)
    print("drawing %s  %dx%d" % (a.drawing, fig.size[0], fig.size[1]))
    print("ink box %s  ink %dx%d px" % (list(box), box[2] - box[0], box[3] - box[1]))
    print("face box %s  %dx%d px  %s"
          % (list(fbox), fbox[2] - fbox[0], fbox[3] - fbox[1],
             "fitted" if not a.face_box else "given"))
    print("eyes  centre (%.1f, %.1f)  width %.1f px  -> %.2f%% of the face width"
          % (eye_c[0], eye_c[1], eye_w, 100.0 * fracs["eye_w"]))
    print("mouth centre (%.1f, %.1f)  width %.1f px  -> %.2f%% of the face width"
          % (mouth_c[0], mouth_c[1], mouth_w, 100.0 * fracs["mouth_w"]))
    if a.out:
        fig.save(a.out)
        print("wrote %s" % a.out)


def cmd_spec(a):
    """Check one pose drawing against the character's figure spec."""
    cfg = json.loads(Path(a.figure).read_text()) if a.figure else {}
    fig, box = cut(Path(a.drawing), a.region, a.drop_small)
    W, H = fig.size
    ink_w, ink_h = box[2] - box[0], box[3] - box[1]
    sole_row = box[3] - 1
    cx = (box[0] + box[2]) / 2.0
    print("drawing %s  canvas %dx%d" % (a.drawing, W, H))
    print("figure ink %dx%d px  hair top y=%d  sole row y=%d  centre x=%.1f"
          % (ink_w, ink_h, box[1], sole_row, cx))

    def chk(name, got, want, tol):
        d = got - want
        print("  %-14s %-9s want %-9s %s"
              % (name, round(got, 1), want, "ok" if abs(d) <= tol else "off by %+.1f" % d))

    if cfg:
        chk("canvas w", W, cfg["canvas"][0], 0)
        chk("canvas h", H, cfg["canvas"][1], 0)
        chk("hair top", box[1], cfg["top_of_hair_y"], 8)
        chk("sole row", sole_row, cfg["sole_y"], 8)
        chk("centre x", cx, cfg["centre_x"], 12)
        hb = head_box(fig)
        if hb and cfg.get("head_px"):
            head_h = hb[3] - hb[1]
            sc = cfg["head_px"] / float(head_h)
            fig_h = ink_h * sc
            print("  head %dx%d drawn  -> %.2fx  -> head %d px on the frame, figure %d px tall"
                  % (hb[2] - hb[0], head_h, sc, cfg["head_px"], int(round(fig_h))))
            print("  %-14s %-9s want %-9s %s" % ("figure at head", int(round(fig_h)),
                                                 cfg["figure_px"],
                                                 "ok" if abs(fig_h - cfg["figure_px"]) <= 40
                                                 else "off by %+.0f" % (fig_h - cfg["figure_px"])))
            print("  %-14s %-9s (this drawing's figure height is not the scale)" % ("", ""))
        try:
            fb = fit_face_box(fig, box)
            print("  face box       %dx%d px at %s (skin above the chin)"
                  % (fb[2] - fb[0], fb[3] - fb[1], list(fb)))
        except SystemExit as e:
            print("  face skin      not found: %s" % e)


def shot_camera(shot, seconds):
    """A shot's camera as keys. from/to is the plain form; camera keys are the long one."""
    if "camera" in shot:
        return shot["camera"] or []
    start = shot.get("from")
    end = shot.get("to")
    if start is None and end is None:
        return []
    start = start or end
    end = end or start
    return [{"t": 0.0, "zoom": start[0], "x": start[1], "y": start[2]},
            {"t": float(seconds), "zoom": end[0], "x": end[1], "y": end[2]}]


def cmd_clip(a):
    """Render a shot list. A shot is a line of data: pose, camera start and end, seconds."""
    spec = json.loads(Path(a.shots).read_text())
    base = Path(a.shots).resolve().parent
    frame = tuple(spec.get("frame", FRAME))
    fps = spec.get("fps", 24)
    poses = spec.get("poses", {})
    fracs = dict(FACE_DEFAULTS)
    fracs.update(spec.get("face", {}))
    tmp = Path(tempfile.mkdtemp(prefix="wholefig-"))
    n = 0
    for i, shot in enumerate(spec["shots"]):
        pose = dict(poses.get(shot.get("pose"), {})) if shot.get("pose") else {}
        pose.update({k: v for k, v in shot.items() if k not in ("pose", "from", "to", "seconds",
                                                                "camera")})
        drawing = Path(pose.get("drawing") or shot.get("drawing") or "")
        if not str(drawing):
            raise SystemExit("shot %d names no pose and no drawing" % (i + 1))
        if not drawing.is_absolute():
            drawing = base / drawing
        if pose.get("head_px"):
            figure_px = 0          # set by head_px inside build
        elif pose.get("native"):
            fig0, box0 = cut(drawing, pose.get("region"), pose.get("drop_small", 0.0))
            figure_px = box0[3] - box0[1]
        else:
            figure_px = pose.get("figure_height") or spec.get("figure_height", a.figure_height)
        canvas, info = build(drawing, figure_px, frame, region=pose.get("region"),
                             face=pose.get("face") or spec.get("face_sheet"),
                             face_box=pose.get("face_box"), fracs=fracs,
                             blink=pose.get("blink", False), mouth=pose.get("mouth", "closed"),
                             drop_small=pose.get("drop_small", spec.get("drop_small", 0.0)),
                             head_px=pose.get("head_px"),
                             margin=pose.get("margin", spec.get("margin", 8)))
        if info["ink_px"][1] < figure_px:
            print("note: %s is drawn %d px tall and is rendered at %d px, a %.2fx upscale"
                  % (drawing.name, info["ink_px"][1], figure_px, figure_px / float(info["ink_px"][1])))
        seconds = float(shot.get("seconds", 1.0))
        keys = shot_camera(shot, seconds)
        frames = int(round(seconds * fps))
        for k in range(frames):
            z, cx, cy = camera_at(keys, k / float(fps))
            through(canvas, z, cx, cy, frame).save(tmp / ("f%05d.png" % n))
            n += 1
        print("shot %d %-10s %3d frames  figure %dx%d px  camera %s"
              % (i + 1, shot.get("pose") or drawing.name, frames,
                 info["figure_on_canvas"][0], info["figure_on_canvas"][1],
                 "hold" if not keys else "%.2f->%.2f" % (keys[0].get("zoom", 1.0),
                                                         keys[-1].get("zoom", 1.0))))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
                    "-i", str(tmp / "f%05d.png"), "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)
    print("wrote %s  %d frames  %.3f s  %dx%d" % (out, n, n / float(fps), frame[0], frame[1]))


# ----------------------------------------------------------------- the film

_CACHE = {}


def _piece(path, tol=0.004):
    """A drawing cut to its ink, with the numbers a cue needs. Cached, because a
    sequence asks for the same drawing many times."""
    key = ("piece", str(path), tol)
    if key not in _CACHE:
        fig, box = cut(Path(path), None, tol)
        ink = fig.crop(box)
        hb = head_box(ink)
        _CACHE[key] = (ink, box[3] - box[1], (hb[3] - hb[1]) if hb else None)
    return _CACHE[key]


def _resized(ink, key_src, w, h, alpha=1.0):
    key = ("rs", key_src, w, h, round(alpha, 3))
    hit = _CACHE.get(key)
    if hit is None:
        r = ink.resize((max(1, w), max(1, h)), Image.LANCZOS)
        if alpha < 1.0:
            r = r.copy()
            r.putalpha(r.getchannel("A").point(lambda v: int(v * alpha)))
        _CACHE[key] = r
        hit = r
    return hit


def cue_at(cue, t, t0, t1, base, width):
    """The drawing a cue shows at time t: image, centre x in px, ink height px.

    A cue is a drawing (or a seq of drawings at a rate) held across t0..t1 with h or
    head interpolated from the first to the second value, and x likewise. Nothing here
    knows which pose it is: a push is h1 > h, a walk across is x1 > x.
    """
    u = 0.0 if t1 <= t0 else min(1.0, max(0.0, (t - t0) / (t1 - t0)))
    if cue.get("seq"):
        rate = float(cue.get("rate", 8.0))
        i = min(len(cue["seq"]) - 1, int((t - t0) * rate))
        src = cue["seq"][i]
    else:
        src = cue["src"]
    p = Path(src)
    if not p.is_absolute():
        p = base / p
    ink, ink_h, head_h = _piece(p, cue.get("tol", 0.004))
    if "head" in cue:
        target = cue["head"] + (cue.get("head1", cue["head"]) - cue["head"]) * u
        if not head_h:
            raise SystemExit("%s: no head found to match" % p)
        sc = target / float(head_h)
    else:
        h0 = cue.get("h", ink_h)
        target = h0 + (cue.get("h1", h0) - h0) * u
        sc = target / float(ink_h)
    w = max(1, int(round(ink.size[0] * sc)))
    h = max(1, int(round(ink.size[1] * sc)))
    x0 = cue.get("x", width / 2.0)
    x = x0 + (cue.get("x1", x0) - x0) * u
    a0 = cue.get("alpha", 1.0)
    a = a0 + (cue.get("alpha1", a0) - a0) * u
    return _resized(ink, (str(p), cue.get("tol", 0.004)), w, h, a), x, ink_h


def film_frame(spec, t, base):
    """One output frame: white canvas, every cue live at t pasted in order."""
    W, H = spec["canvas"]
    ground = spec.get("ground", H - 60)
    out = Image.new("RGB", (W, H), (255, 255, 255))
    for sec in spec["sections"]:
        if not (sec["t0"] <= t < sec["t1"]):
            continue
        for cue in sec["cues"]:
            c0 = cue.get("t0", sec["t0"])
            c1 = cue.get("t1", sec["t1"])
            if not (c0 <= t < c1):
                continue
            img, x, _ = cue_at(cue, t, c0, c1, base, W)
            left = int(round(x - img.size[0] / 2.0))
            top = int(round(ground - img.size[1])) if cue.get("ground", True) else int(round(cue.get("y", 0)))
            out.paste(img, (left, top), img)
    return out


def cmd_film(a):
    """Render a film: sections of cues, piped straight to ffmpeg. Silent, no text."""
    spec = json.loads(Path(a.shots).read_text())
    base = Path(a.shots).resolve().parent
    W, H = spec["canvas"]
    fps = spec.get("fps", 30)
    n = int(round(float(spec["seconds"]) * fps))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-", "-c:v", "libx264",
         "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
        stdin=subprocess.PIPE)
    stills = Path(a.stills_dir) if a.stills_dir else None
    if stills:
        stills.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        t = i / float(fps)
        f = film_frame(spec, t, base)
        proc.stdin.write(f.tobytes())
        for ts in a.stills or []:
            if abs(t - ts) < 0.5 / fps:
                f.save(stills / ("t%06.2f.png" % t))
    proc.stdin.close()
    proc.wait()
    if proc.returncode:
        raise SystemExit("ffmpeg failed")
    for sec in spec["sections"]:
        print("  %-16s %5.2f s  %d cues" % (sec.get("name", ""), sec["t1"] - sec["t0"], len(sec["cues"])))
    print("wrote %s  %d frames  %.2f s  %dx%d  %d fps" % (out, n, n / float(fps), W, H, fps))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("still", help="one drawing to one still")
    s.add_argument("--drawing", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--region", type=lambda v: [int(x) for x in v.split(",")],
                   help="crop the source first: x0,y0,x1,y1")
    s.add_argument("--figure-height", type=int, default=FIGURE_PX,
                   help="the figure's ink height on the frame, in px (the character's figure height)")
    s.add_argument("--width", type=int, default=FRAME[0])
    s.add_argument("--height", type=int, default=FRAME[1])
    s.add_argument("--camera", help="static framing: zoom,cx,cy")
    s.add_argument("--report", help="write the measurements to this JSON file")
    s.add_argument("--drop-small", type=float, default=0.0,
                   help="drop ink masses under this fraction of the largest (a cell label)")
    s.add_argument("--margin", type=int, default=8,
                   help="white px kept either side of the figure; a pan travels this much")
    s.add_argument("--head-px", type=int,
                   help="scale so the head is this many px tall, instead of the figure height")
    s.add_argument("--face", help="face sheet, for a blank-face talking drawing")
    s.add_argument("--face-box", help="x0,y0,x1,y1 in the drawing's own pixels")
    s.add_argument("--blink", action="store_true")
    s.add_argument("--mouth", default="closed", choices=["closed", "mid", "open"])
    for k, v in FACE_DEFAULTS.items():
        s.add_argument("--" + k.replace("_", "-"), type=float, default=None,
                       help="default %.2f" % v)
    s.set_defaults(fn=cmd_still)

    f = sub.add_parser("face", help="fit and print a face box, no render")
    f.add_argument("--drawing", required=True)
    f.add_argument("--region", type=lambda v: [int(x) for x in v.split(",")])
    f.add_argument("--face-box")
    f.add_argument("--drop-small", type=float, default=0.0)
    f.add_argument("--out", help="write the cut figure here")
    f.set_defaults(fn=cmd_face)

    sp = sub.add_parser("spec", help="check a drawing against the figure spec")
    sp.add_argument("--drawing", required=True)
    sp.add_argument("--region", type=lambda v: [int(x) for x in v.split(",")])
    sp.add_argument("--figure", default="characters/kai/figure.json")
    sp.add_argument("--drop-small", type=float, default=0.0)
    sp.set_defaults(fn=cmd_spec)

    fm = sub.add_parser("film", help="render a film of frame sequences to mp4")
    fm.add_argument("--shots", required=True, help="the film spec JSON")
    fm.add_argument("--out", required=True)
    fm.add_argument("--stills", type=lambda v: [float(x) for x in v.split(",")],
                    help="times to also save as PNG, for inspection")
    fm.add_argument("--stills-dir", help="where those PNGs go")
    fm.set_defaults(fn=cmd_film)

    c = sub.add_parser("clip", help="render a shot list to mp4")
    c.add_argument("--shots", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--figure-height", type=int, default=FIGURE_PX)
    c.set_defaults(fn=cmd_clip)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
