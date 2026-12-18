#!/usr/bin/env python3
"""Eight-piece part cards: cut one card into named transparent parts, assemble a still pose.

A card is one image, one pose, plain white or transparent background, blank face, with the
eight pieces laid out apart and never touching:

    head   torso   near upper arm   near forearm with hand
    far upper arm   far forearm with hand   near whole leg   far whole leg

    python3 rig/partcard.py cut --card card.png --character kai
    python3 rig/partcard.py assemble --parts characters/kai/parts/card --pose stand --out still.png

`cut` names a piece only when the card resolves into exactly eight pieces that match the
geometry it expects. When it does not, it writes what it found, marks the manifest
resolved: false, says why, and exits 3. It never guesses a name.

Everything it writes lands in characters/<character>/parts/<card-id>/:

    head.png  torso.png  near_upper_arm.png  near_forearm.png
    far_upper_arm.png  far_forearm.png  near_leg.png  far_leg.png
    manifest.json   labelled.png   card.png (a copy of the source card)

That folder is the whole input to `assemble`, so Mira and Lina need no new code: point
--character at them and drop their cards in the same shape.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

SLOTS = ["head", "torso", "near_upper_arm", "near_forearm",
         "far_upper_arm", "far_forearm", "near_leg", "far_leg"]

REPO = Path(__file__).resolve().parent.parent
SHORT = {"head": "head", "torso": "torso", "near_upper_arm": "N up", "near_forearm": "N fore",
         "far_upper_arm": "F up", "far_forearm": "F fore", "near_leg": "N leg", "far_leg": "F leg"}

COLOURS = {"head": (220, 40, 40), "torso": (30, 110, 220), "near_upper_arm": (20, 150, 70),
           "near_forearm": (0, 170, 160), "far_upper_arm": (150, 90, 200), "far_forearm": (200, 60, 170),
           "near_leg": (220, 140, 0), "far_leg": (120, 90, 40)}

# where each piece joins the body, as a fraction of that piece's own box
ANCHORS = {
    "head": ("neck", 0.50, 1.00),
    "torso": ("neck", 0.50, 0.04),
    "near_upper_arm": ("shoulder", 0.50, 0.04),
    "far_upper_arm": ("shoulder", 0.50, 0.04),
    "near_forearm": ("elbow", 0.50, 0.03),
    "far_forearm": ("elbow", 0.50, 0.03),
    "near_leg": ("hip", 0.50, 0.03),
    "far_leg": ("hip", 0.50, 0.03),
}
# where a piece hands its child a joint, as a fraction of the parent's own box
JOINTS = {"elbow": (0.50, 0.96), "hand": (0.50, 1.00), "foot": (0.50, 1.00)}
TORSO_NECK = (0.50, 0.04)
TORSO_SHOULDER_NEAR = (0.14, 0.13)
TORSO_SHOULDER_FAR = (0.86, 0.13)
TORSO_HIP_NEAR = (0.32, 0.90)
TORSO_HIP_FAR = (0.68, 0.90)

DEFAULT_DRAW = ["far_leg", "far_upper_arm", "far_forearm", "near_leg",
               "torso", "head", "near_upper_arm", "near_forearm"]

DEFAULT_POSES = {
    # A card is drawn in its own pose. The pieces are placed at their joints and are never
    # rotated: the sleeve's own angle is the pose, and only the joint placement is ours.
    # Angles stay in the file for a deliberate retake, and they default to zero.
    "stand": {"torso": 0, "head": 0, "near_upper_arm": 0, "near_forearm": 0,
              "far_upper_arm": 0, "far_forearm": 0, "near_leg": 0, "far_leg": 0,
              "draw": ["far_leg", "near_leg", "far_upper_arm", "far_forearm",
                       "near_upper_arm", "near_forearm", "torso", "head"]},
    "seated": {"torso": 0, "head": 0, "near_upper_arm": 0, "near_forearm": 0,
               "far_upper_arm": 0, "far_forearm": 0, "near_leg": 0, "far_leg": 0,
               "draw": ["far_leg", "near_leg", "far_upper_arm", "far_forearm",
                        "near_upper_arm", "near_forearm", "torso", "head"]},
    "arms_front": {"torso": 0, "head": 0, "near_upper_arm": 0, "near_forearm": 0,
                   "far_upper_arm": 0, "far_forearm": 0, "near_leg": 0, "far_leg": 0,
                   "draw": DEFAULT_DRAW},
}


# --------------------------------------------------------------------------- cutting

def load_card(path: Path):
    """RGB pixels and the ink mask of a card, plus how the background was decided."""
    im = Image.open(path)
    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    im = im.convert("RGBA")
    a = np.asarray(im)
    rgb = a[:, :, :3].astype(np.int16)
    alpha = a[:, :, 3]
    if has_alpha and (alpha < 250).mean() > 0.02:
        mask = alpha > 40
        mode = "alpha"
    else:
        mask = rgb.min(axis=2) < 246
        mode = "white"
    return rgb.astype(np.uint8), mask, mode


def pieces(mask: np.ndarray, gap: int = 3, min_area: int = 200):
    """Connected pieces of a card: specks dropped, and only genuine fragments reunited.

    Pieces are labelled on the ink itself, with no dilation, because real cards put pieces
    close together and a dilated label welds neighbours into one blob. A small piece is
    folded into a bigger one only when it actually sits within `gap` pixels of it and is
    under a quarter of its size, which is what a piece split by a stray line looks like.
    Two big pieces that merely have overlapping boxes are never merged.
    """
    lab, n = ndi.label(mask)
    comps = []
    for i in range(1, n + 1):
        sel = lab == i
        area = int(sel.sum())
        if area < min_area:
            continue
        ys, xs = np.where(sel)
        comps.append({"box": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1],
                      "area": area, "sel": sel})
    comps.sort(key=lambda c: -c["area"])
    kept = []
    for c in comps:
        merged = False
        for k in kept:
            if c["area"] >= 0.25 * k["area"]:
                continue
            grown = ndi.binary_dilation(c["sel"], np.ones((gap * 2 + 1, gap * 2 + 1)))
            if (grown & k["sel"]).any():
                k["sel"] = k["sel"] | c["sel"]
                k["area"] += c["area"]
                ys, xs = np.where(k["sel"])
                k["box"] = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
                merged = True
                break
        if not merged:
            kept.append(c)
    return [[c["box"][0], c["box"][1], c["box"][2], c["box"][3], c["area"]] for c in kept]


def name_pieces(boxes):
    """Assign the eight slots from the card's own layout, with area and shape as checks.

    The first version of this sorted by shape alone (legs = longest, forearms = narrowest).
    That was wrong on real art: a leg carries the shorts, the knee, the sock and the shoe, so
    its box is nearly square, while a sleeve is a short tube. The layout is what actually
    separates them, so layout leads and shape only confirms.
    """
    notes, problems = [], []
    if len(boxes) != 8:
        problems.append("card resolved into %d pieces, not 8" % len(boxes))
        return {}, notes, problems

    def w(b):
        return b[2] - b[0]

    def h(b):
        return b[3] - b[1]

    def yc(b):
        return (b[1] + b[3]) / 2.0

    names = {}
    rest = list(boxes)
    torso = max(rest, key=lambda b: b[4])
    names["torso"] = torso
    rest.remove(torso)
    second = max(rest, key=lambda b: b[4])
    if second[4] > 0.95 * torso[4]:
        problems.append("no single largest piece: %d and %d px are within 5%%"
                        % (torso[4], second[4]))
    notes.append("torso = largest piece, area %d, box %s" % (torso[4], [int(v) for v in torso[:4]]))

    # the head is the topmost substantial piece
    substantial = [b for b in rest if b[4] >= 0.15 * torso[4]]
    head = min(substantial or rest, key=lambda b: b[1])
    rest.remove(head)
    names["head"] = head
    if not 0.5 <= w(head) / max(1.0, h(head)) <= 1.7:
        problems.append("topmost piece is not head-shaped (w/h %.2f)" % (w(head) / max(1.0, h(head))))
    if head[1] > torso[1] + 0.3 * h(torso):
        problems.append("topmost piece starts well below the torso's top; layout not as expected")
    notes.append("head = topmost piece above 15%% of the torso's area, box %s, w/h %.2f"
                 % ([int(v) for v in head[:4]], w(head) / max(1.0, h(head))))

    # the legs are the two lowest pieces
    lowest = sorted(rest, key=lambda b: -b[3])[:2]
    for b in lowest:
        rest.remove(b)
    if min(b[3] for b in lowest) < torso[3]:
        problems.append("the two lowest pieces do not reach below the torso")
    lowest = sorted(lowest, key=lambda b: b[0])
    names["near_leg"], names["far_leg"] = lowest[0], lowest[1]
    notes.append("legs = the two pieces reaching lowest, boxes %s and %s, areas %d and %d"
                 % ([int(v) for v in lowest[0][:4]], [int(v) for v in lowest[1][:4]],
                    lowest[0][4], lowest[1][4]))

    # the four left are arms: the higher pair is the upper arms, the lower pair the forearms
    arms = sorted(rest, key=yc)
    uppers, fores = arms[:2], arms[2:]
    if abs(yc(uppers[1]) - yc(fores[0])) < 0.10 * (yc(arms[-1]) - yc(arms[0]) or 1):
        problems.append("upper arms and forearms sit at the same height; cannot tell them apart")
    uppers = sorted(uppers, key=lambda b: -b[4])
    fores = sorted(fores, key=lambda b: -b[4])
    names["near_upper_arm"], names["far_upper_arm"] = uppers
    names["near_forearm"], names["far_forearm"] = fores
    if min(b[4] for b in lowest) < 1.3 * max(b[4] for b in arms):
        problems.append("a leg is not clearly bigger than an arm (legs %d/%d, arms %d/%d)"
                        % (lowest[0][4], lowest[1][4], uppers[0][4], fores[0][4]))
    notes.append("arms = the four pieces left; the higher pair are upper arms (areas %d/%d), "
                 "the lower pair forearms (areas %d/%d); near = the larger of each pair"
                 % (uppers[0][4], uppers[1][4], fores[0][4], fores[1][4]))
    return names, notes, problems


def write_parts(card_path: Path, out_dir: Path, character: str, card_pose: str = "unknown"):
    rgb, mask, mode = load_card(card_path)
    H, W = mask.shape
    boxes = pieces(mask)
    names, notes, problems = name_pieces(boxes)

    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*.png"):
        f.unlink()
    shutil.copyfile(card_path, out_dir / "card.png")

    label = Image.fromarray(rgb).convert("RGB")
    d = ImageDraw.Draw(label)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
    except Exception:
        font = ImageFont.load_default()

    parts = {}
    for slot in SLOTS:
        if slot not in names:
            continue
        x0, y0, x1, y1, area = names[slot]
        sub = rgb[y0:y1, x0:x1]
        m = mask[y0:y1, x0:x1]
        alpha = ndi.binary_fill_holes(m).astype(np.uint8) * 255
        # a one-pixel feather so the cut edge is not a hard stair
        soft = ndi.gaussian_filter(alpha.astype(np.float32), 0.7)
        alpha = np.where(m, np.maximum(alpha, soft), soft).clip(0, 255).astype(np.uint8)
        Image.fromarray(np.dstack([sub, alpha]), "RGBA").save(out_dir / ("%s.png" % slot))
        col = COLOURS[slot]
        d.rectangle([x0, y0, x1, y1], outline=col, width=3)
        code = SHORT[slot]
        tw = d.textlength(code, font=font)
        ty = y0 - 26 if y0 >= 26 else y1 + 4
        d.rectangle([x0, ty - 2, x0 + tw + 6, ty + 22], fill=(255, 255, 255), outline=col)
        d.text((x0 + 3, ty), code, fill=col, font=font)
        parts[slot] = {"box": [int(v) for v in (x0, y0, x1, y1)], "area": int(area),
                       "w": int(x1 - x0), "h": int(y1 - y0)}
    for i, b in enumerate(boxes):
        if not any(b is v for v in names.values()):
            d.rectangle([b[0], b[1], b[2], b[3]], outline=(255, 0, 255), width=3)
            d.text((b[0] + 4, max(0, b[1] - 30)), "unnamed", fill=(255, 0, 255), font=font)
    label.save(out_dir / "labelled.png")

    manifest = {
        "character": character,
        "card": str(card_path),
        "card_sha256": hashlib.sha256(card_path.read_bytes()).hexdigest(),
        "card_size": [int(W), int(H)],
        "background": mode,
        "pieces_found": len(boxes),
        "card_pose": card_pose,
        "resolved": not problems,
        "problems": problems,
        "how_names_were_chosen": notes,
        "parts": parts,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest, out_dir


def cmd_cut(a):
    card = Path(a.card)
    if not card.exists():
        raise SystemExit("no such card: %s" % card)
    out_dir = Path(a.out) if a.out else REPO / "characters" / a.character / "parts" / card.stem
    manifest, out_dir = write_parts(card, out_dir, a.character, a.pose)
    print("card %s  %dx%d  background %s  pieces %d  resolved %s"
          % (card.name, manifest["card_size"][0], manifest["card_size"][1],
             manifest["background"], manifest["pieces_found"], manifest["resolved"]))
    for n in manifest["how_names_were_chosen"]:
        print("  " + n)
    for p in manifest["problems"]:
        print("  PROBLEM: " + p)
    print("wrote %s" % out_dir)
    if manifest["problems"]:
        print("not naming the rest; look at %s" % (out_dir / "labelled.png"))
        sys.exit(3)


# ------------------------------------------------------------------------- assembling

def _mask(img):
    return np.asarray(img)[:, :, 3] > 40


def _rows_of(img):
    m = _mask(img)
    r = np.where(m.any(axis=1))[0]
    return m, int(r.min()), int(r.max())


def _band_centre(img, frac, top=True):
    """Centre of the piece's own ink in a thin band at its top or bottom, in piece pixels."""
    m, r0, r1 = _rows_of(img)
    h = max(1, r1 - r0)
    n = max(2, int(round(h * frac)))
    band = m[r0:r0 + n] if top else m[r1 - n:r1 + 1]
    xs = np.where(band.any(axis=0))[0]
    y = float(r0) if top else float(r1)
    return ((xs.min() + xs.max()) / 2.0, y)


def _edge_at(img, frac_y, side):
    """A point on the piece's own silhouette edge at a fraction of its height."""
    m, r0, r1 = _rows_of(img)
    y = int(round(r0 + (r1 - r0) * frac_y))
    y = min(max(y, r0), r1)
    xs = np.where(m[y])[0]
    return (float(xs.min()) if side == "left" else float(xs.max()), float(y))


def _span_at(img, frac_y):
    m, r0, r1 = _rows_of(img)
    y = int(round(r0 + (r1 - r0) * frac_y))
    y = min(max(y, r0), r1)
    xs = np.where(m[y])[0]
    return float(xs.min()), float(xs.max()), float(y)


def _chin(img):
    """The lowest point of skin on a head piece: where the neck goes, not the hair's tips."""
    a = np.asarray(img).astype(int)
    r, g, b, al = a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3]
    skin = (r > 200) & (g > 150) & (r - b > 25) & (r - b < 110) & (r - g < 60) & (al > 40)
    ys, xs = np.where(skin)
    if len(ys) == 0:
        return _band_centre(img, 0.04, top=False)
    y0 = int(ys.max())
    band = ys >= y0 - 3
    return (float(xs[band].mean()), float(y0))


def _collar(img):
    """Where the head joins the torso.

    First the torso's neck opening: a hole near its top edge, never the largest hole, because a
    hooded torso has a hood cavity bigger than the neck, and among those near the top the one
    closest to the horizontal centre. When the collar is drawn open so no hole exists, the neck
    itself is the anchor: the largest patch of skin in the top of the torso. Failing both, the
    torso's own top centre.
    """
    m = _mask(img)
    ys_all, xs_all = np.where(m)
    r0, r1 = int(ys_all.min()), int(ys_all.max())
    cx = (xs_all.min() + xs_all.max()) / 2.0
    holes = ndi.binary_fill_holes(m) & ~m
    lab, n = ndi.label(holes)
    best = None
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(ys) < 150:
            continue
        if ys.min() > r0 + 0.35 * (r1 - r0):
            continue
        key = (ys.min() - r0, abs(xs.mean() - cx))
        if best is None or key < best[0]:
            best = (key, ys, xs)
    if best is not None:
        ys, xs = best[1], best[2]
        y0 = int(ys.max())
        band = ys >= y0 - 3
        return (float(xs[band].mean()), float(y0))

    a = np.asarray(img).astype(int)
    r, g, b, al = a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3]
    skin = (r > 200) & (g > 150) & (r - b > 25) & (r - b < 110) & (r - g < 60) & (al > 40)
    top = np.zeros_like(skin)
    top[r0:r0 + int(0.4 * (r1 - r0))] = skin[r0:r0 + int(0.4 * (r1 - r0))]
    slab, sn = ndi.label(top)
    cand = []
    for i in range(1, sn + 1):
        ys, xs = np.where(slab == i)
        if len(ys) < 60:
            continue
        cand.append((len(ys), ys, xs))
    if cand:
        _, ys, xs = max(cand, key=lambda c: c[0])
        y0 = int(ys.max())
        band = ys >= y0 - 3
        return (float(xs[band].mean()), float(y0))
    return _band_centre(img, 0.04, top=True)


def _rot(p, anchor, angle):
    """Where a point of a piece lands after that piece turns about its anchor."""
    rad = np.deg2rad(angle)
    dx, dy = p[0] - anchor[0], p[1] - anchor[1]
    return (anchor[0] + dx * np.cos(rad) + dy * np.sin(rad),
            anchor[1] - dx * np.sin(rad) + dy * np.cos(rad))


def _place(canvas, piece, anchor, target, angle):
    """Paste a piece so its own anchor lands exactly on target, turned about that anchor."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    px, py = int(piece.size[0] * 0.5), int(piece.size[1] * 0.5)
    layer.alpha_composite(piece, (px, py))
    ax, ay = px + anchor[0], py + anchor[1]
    rot = layer.rotate(angle, resample=Image.BICUBIC, center=(ax, ay),
                       translate=(target[0] - ax, target[1] - ay))
    canvas.alpha_composite(rot)


def pose_figure(parts_dir: Path, pose_name: str, poses: dict):
    manifest = json.loads((parts_dir / "manifest.json").read_text())
    if not manifest.get("resolved") and not manifest.get("forced"):
        raise SystemExit("manifest is not resolved (%s); fix the card or pass --force"
                         % "; ".join(manifest.get("problems", [])))
    imgs = {s: Image.open(parts_dir / ("%s.png" % s)).convert("RGBA") for s in SLOTS}
    ang = poses[pose_name]
    draw = ang.get("draw", DEFAULT_DRAW)

    # every joint is measured on the pieces themselves, never a fixed fraction of the body
    top = {s: _band_centre(imgs[s], 0.04, top=True) for s in SLOTS}
    bot = {s: _band_centre(imgs[s], 0.04, top=False) for s in SLOTS}

    # a generous posing canvas; the figure is cropped out of it and scaled afterwards
    W, Hh = 4096, 5120
    canvas = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    torso_mid = (W // 2, int(Hh * 0.30))

    def torso_pt(p):
        return (torso_mid[0] + (p[0] - top["torso"][0]), torso_mid[1] + (p[1] - top["torso"][1]))

    shoulder = {"near": torso_pt(_edge_at(imgs["torso"], 0.13, "left")),
                "far": torso_pt(_edge_at(imgs["torso"], 0.13, "right"))}
    hip_span = _span_at(imgs["torso"], 0.97)
    hip = {"near": torso_pt((hip_span[0] + (hip_span[1] - hip_span[0]) * 0.30, hip_span[2])),
           "far": torso_pt((hip_span[0] + (hip_span[1] - hip_span[0]) * 0.70, hip_span[2]))}
    neck = torso_pt(_collar(imgs["torso"]))

    def put(slot, target, angle):
        _place(canvas, imgs[slot], top[slot] if slot != "head" else _chin(imgs["head"]), target, angle)

    done = set()

    def limb_chain(side):
        up, fo = "%s_upper_arm" % side, "%s_forearm" % side
        sh = shoulder[side]
        put(up, sh, ang[up])
        elbow = _rot(bot[up], top[up], ang[up])
        put(fo, (sh[0] + elbow[0], sh[1] + elbow[1]), ang[up] + ang[fo])
        done.update({up, fo})

    for slot in draw:
        if slot in done:
            continue
        if slot in ("near_upper_arm", "far_upper_arm"):
            limb_chain("near" if slot.startswith("near") else "far")
        elif slot == "torso":
            put("torso", torso_mid, ang["torso"])
        elif slot == "head":
            put("head", neck, ang["head"])
        elif slot.endswith("_leg"):
            side = "near" if slot.startswith("near") else "far"
            put(slot, hip[side], ang[slot])
        else:
            put(slot, neck, ang.get(slot, 0))
        done.add(slot)

    bbox = canvas.getbbox()
    if bbox is None:
        raise SystemExit("assembled nothing")
    return canvas.crop(bbox)


def scale_path(parts_dir: Path) -> Path:
    """One scale per character, kept beside the cards, not inside one of them."""
    return parts_dir.parent / "scale.json"


def locked_scale(parts_dir: Path, figure_height: int, poses: dict, relock: bool = False):
    """The character's scale, fitted once on the stand pose and then never re-fitted."""
    p = scale_path(parts_dir)
    if p.exists() and not relock:
        cfg = json.loads(p.read_text())
        return float(cfg["px_per_native"]), cfg
    stand = pose_figure(parts_dir, "stand", poses)
    sc = figure_height / stand.size[1]
    cfg = {"px_per_native": sc,
           "fitted_on": "stand",
           "stand_native_px": [int(stand.size[0]), int(stand.size[1])],
           "stand_px": [int(round(stand.size[0] * sc)), int(round(stand.size[1] * sc))],
           "from_card": str(parts_dir.name),
           "locked_at": datetime.now().isoformat(timespec="seconds")}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=1))
    return sc, cfg


def cmd_assemble(a):
    parts_dir = Path(a.parts)
    if not (parts_dir / "manifest.json").exists():
        raise SystemExit("no manifest in %s" % parts_dir)
    pose_file = parts_dir.parent / "poses.json"
    if not pose_file.exists():
        pose_file.parent.mkdir(parents=True, exist_ok=True)
        pose_file.write_text(json.dumps(DEFAULT_POSES, indent=1))
    poses = json.loads(pose_file.read_text())
    man = json.loads((parts_dir / "manifest.json").read_text())
    if a.pose is None:
        a.pose = man.get("card_pose", "stand")
        if a.pose not in poses:
            poses[a.pose] = dict(poses["stand"])
            print("card pose %r is not in %s; using the stand draw order" % (a.pose, pose_file))
    if a.pose not in poses:
        raise SystemExit("pose %r is not in %s (has %s)" % (a.pose, pose_file, ", ".join(poses)))

    sc, cfg = locked_scale(parts_dir, a.figure_height, poses, a.relock_scale)
    fig = pose_figure(parts_dir, a.pose, poses)
    fig = fig.resize((max(1, int(round(fig.size[0] * sc))), max(1, int(round(fig.size[1] * sc)))),
                     Image.LANCZOS)

    # the scale is fixed, so a pose that does not fit gets a bigger canvas, never a smaller figure
    need_w = max(a.width, fig.size[0] + 16)
    need_h = max(a.height, int(np.ceil(fig.size[1] / 0.955)) + 1)
    sole = int(need_h * 0.955)
    out = Image.new("RGB", (need_w, need_h), (255, 255, 255))
    out.paste(fig, ((need_w - fig.size[0]) // 2, sole - fig.size[1]), fig)
    out.save(a.out)
    padded = " padded" if (need_w, need_h) != (a.width, a.height) else ""
    print("wrote %s  canvas %dx%d%s  figure %dx%d px  pose %s  scale %.5f px/unit (%s)"
          % (a.out, need_w, need_h, padded, fig.size[0], fig.size[1], a.pose, sc,
             "locked on stand" if cfg.get("fitted_on") == "stand" else "stored"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("cut", help="cut one card into the eight named parts")
    c.add_argument("--card", required=True)
    c.add_argument("--character", required=True, help="kai, mira, lina ...")
    c.add_argument("--out", default=None, help="default characters/<character>/parts/<card stem>")
    c.add_argument("--pose", default="unknown",
                   help="the pose this card was drawn in, stored in the manifest (seated, stand ...)")
    c.set_defaults(func=cmd_cut)

    s = sub.add_parser("assemble", help="place the eight parts in a named pose and render a still")
    s.add_argument("--parts", required=True, help="characters/<character>/parts/<card>")
    s.add_argument("--pose", default=None, help="default: the pose stored in the card's manifest")
    s.add_argument("--out", required=True)
    s.add_argument("--width", type=int, default=942)
    s.add_argument("--height", type=int, default=1672)
    s.add_argument("--figure-height", type=int, default=1400,
                   help="height of the stand pose, used once to fit the character's scale")
    s.add_argument("--relock-scale", action="store_true",
                   help="re-fit the scale on the stand pose and overwrite scale.json")
    s.set_defaults(func=cmd_assemble)

    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
