"""Kai body rig: assemble the character from his own parts sheet, pose it, and drive the face.

Everything is cut from the sheets in characters/<name>/source. Nothing is redrawn: each
piece is a connected region of the drawing, pasted back with a rotation about a joint.

Usage as a library:
    parts = Parts(args.parts_sheet, args.face_sheet)
    body = Body(parts, height_px=1200)
    frame = body.pose(t=0.4, leg_phase=0.3, arm_phase=0.3, bob=0.0,
                      mouth="open", blink=False)
"""
from __future__ import annotations
import numpy as np
from pathlib import Path

from PIL import Image
from scipy import ndimage as ndi

INK_MIN = 245          # anything darker than this in any channel is drawing, not paper


def _components(rgb: np.ndarray, min_area: int = 200, close: int = 5):
    """Connected regions of drawing on white paper, as bounding boxes."""
    mask = rgb.min(axis=2) < INK_MIN
    grown = ndi.binary_dilation(mask, np.ones((close, close)))
    lab, n = ndi.label(grown)
    out = []
    for i in range(1, n + 1):
        m = (lab == i) & mask
        if m.sum() < min_area:
            continue
        ys, xs = np.where(m)
        out.append((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    return out


def _rows(boxes, gap_px=12):
    """Group boxes into rows by vertical gaps."""
    boxes = sorted(boxes, key=lambda b: b[1])
    if not boxes:
        return []
    heights = [b[3] - b[1] for b in boxes]
    rows, cur = [], [boxes[0]]
    for b in boxes[1:]:
        if b[1] - max(x[3] for x in cur) > gap_px:
            rows.append(sorted(cur, key=lambda x: x[0]))
            cur = [b]
        else:
            cur.append(b)
    rows.append(sorted(cur, key=lambda x: x[0]))
    return rows


def _cut(rgb, box, pad=2):
    x0, y0, x1, y1 = box
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(rgb.shape[1], x1 + pad), min(rgb.shape[0], y1 + pad)
    sub = rgb[y0:y1, x0:x1]
    alpha = (sub.min(axis=2) < INK_MIN).astype(np.uint8) * 255
    alpha = ndi.binary_fill_holes(alpha > 0).astype(np.uint8) * 255
    rgba = np.dstack([sub, alpha])
    return Image.fromarray(rgba, "RGBA")


class Parts:
    """The pieces of one character, cut out of his parts sheet and face sheet."""

    def __init__(self, parts_path, face_path, reference_path=None):
        rgb = np.asarray(Image.open(parts_path).convert("RGB"))
        rows = _rows(_components(rgb))
        if len(rows) < 4:
            raise RuntimeError("parts sheet did not resolve into four rows; found %d" % len(rows))
        # Row 1: bare head, side hair, round hair
        # Row 2: body (jacket + tee + shorts), shorts alone, hood
        # Row 3: sleeve, forearm, sleeve, forearm
        # Row 4: shorts side, leg, shorts side, leg
        r1, r2, r3, r4 = rows[0], rows[1], rows[2], rows[3]
        self.head = _cut(rgb, r1[0])
        self.hair = _cut(rgb, max(r1[1:], key=lambda b: (b[2] - b[0]) * (b[3] - b[1])))
        by_area = sorted(r2, key=lambda b: -((b[2] - b[0]) * (b[3] - b[1])))
        self.body = _cut(rgb, by_area[0])          # jacket + tee
        self.shorts = _cut(rgb, by_area[1])        # shorts, drawn on their own
        arms = sorted(r3, key=lambda b: b[0])
        self.sleeve = _cut(rgb, arms[0])
        self.forearm = _cut(rgb, arms[1])
        legs = sorted(r4, key=lambda b: b[0])
        # row four alternates shorts-side, leg-with-shoe, shorts-side, leg-with-shoe
        self.leg = _cut(rgb, legs[1])

        # The head comes off the reference drawing itself, hair included, so the
        # forehead and temples are never bare skin. Only the eyes and the mouth are
        # swapped out for the face-sheet states.
        self.head_ref = None
        self.eye_box = None
        self.mouth_box = None
        if reference_path:
            ref = Image.open(reference_path).convert("RGB")
            ra = np.asarray(ref)
            rm = ra.min(axis=2) < INK_MIN
            ys, xs = np.where(rm)
            y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
            head_bottom = y0 + int((y1 - y0) * 0.265)
            head_img = ref.crop((x0, y0, x1 + 1, head_bottom))
            ha = np.asarray(head_img)
            hm = (ha.min(axis=2) < INK_MIN)
            hm = ndi.binary_fill_holes(ndi.binary_closing(hm, np.ones((5, 5))))
            self.head_ref = Image.fromarray(
                np.dstack([ha, (hm * 255).astype(np.uint8)]), "RGBA")
            w, h = self.head_ref.size
            self.eye_box = (int(w * 0.44), int(h * 0.50), int(w * 0.79), int(h * 0.78))
            self.mouth_box = (int(w * 0.49), int(h * 0.80), int(w * 0.70), int(h * 0.95))

        frgb = np.asarray(Image.open(face_path).convert("RGB"))
        frows = _rows(_components(frgb, min_area=150))
        eyes_row = frows[0]
        mouths_row = frows[-1]
        eyes = sorted(eyes_row, key=lambda b: b[0])
        self.eye_open = _cut(frgb, (eyes[0][0], min(eyes[0][1], eyes[1][1]),
                                    eyes[1][2], max(eyes[0][3], eyes[1][3])), pad=3)
        closed = [b for b in eyes_row if (b[3] - b[1]) < 0.5 * (b[2] - b[0])]
        if len(closed) >= 2:
            c = sorted(closed, key=lambda b: b[0])[:2]
            self.eye_closed = _cut(frgb, (c[0][0], min(c[0][1], c[1][1]),
                                          c[1][2], max(c[0][3], c[1][3])), pad=3)
        else:
            self.eye_closed = self.eye_open
        brow_row = sorted(frows[1], key=lambda b: b[0])
        self.brow = _cut(frgb, (brow_row[0][0], min(brow_row[0][1], brow_row[1][1]),
                                brow_row[1][2], max(brow_row[0][3], brow_row[1][3])), pad=3)
        mouths = sorted(mouths_row, key=lambda b: b[0])
        self.mouth_closed = _cut(frgb, mouths[0], pad=3)
        self.mouth_mid = _cut(frgb, mouths[max(0, len(mouths) // 2 - 2)], pad=3)
        self.mouth_open = _cut(frgb, max(mouths, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])), pad=3)



class FaceSheet:
    """The eyes, lids, brows and mouths of one character, cut from the face sheet.

    Nothing here is redrawn: each state is a connected region of the drawing.
    """

    def __init__(self, face_path):
        rgb = np.asarray(Image.open(face_path).convert("RGB"))
        rows = _rows(_components(rgb, min_area=150))
        if len(rows) < 3:
            raise RuntimeError("face sheet did not resolve into eyes, brows and mouths")
        eyes = sorted(rows[0], key=lambda b: b[0])
        self.eye_open = _cut(rgb, (eyes[0][0], min(eyes[0][1], eyes[1][1]),
                                   eyes[1][2], max(eyes[0][3], eyes[1][3])), pad=3)
        # Closed lids are drawn as single wide, flat arcs: pick the flat ones out.
        flat = [b for b in eyes if (b[3] - b[1]) < 0.55 * (b[2] - b[0])]
        self.lids = [_cut(rgb, b, pad=3) for b in sorted(flat, key=lambda b: b[0])]
        self.mouths = [_cut(rgb, b, pad=3) for b in sorted(rows[-1], key=lambda b: b[0])]
        if not self.lids:
            raise RuntimeError("face sheet has no closed-lid arcs")
        if not self.mouths:
            raise RuntimeError("face sheet has no mouths")


class Figure:
    """A whole standing drawing, used as one sprite so nothing can float or gap.

    The drawing is the character: only the eyes and the mouth are ever swapped,
    and only for a blink or for a talking mouth. Every other pixel is his, and the
    skin under a swapped feature is continued from the skin around it, so no patch
    shows.
    """

    def __init__(self, reference_path, face_path, height_px=1400,
                 eyes=None, mouth=None, boxes_path=None, mouth_pieces=None):
        if eyes is None or mouth is None:
            if boxes_path is None:
                boxes_path = Path(reference_path).resolve().parent / "face_boxes.json"
            boxes_path = Path(boxes_path)
            if boxes_path.exists():
                import json
                cfg = json.loads(boxes_path.read_text())
                eyes = eyes or cfg["eyes"]
                mouth = mouth or cfg["mouth"]
        ref = Image.open(reference_path).convert("RGB")
        rgb = np.asarray(ref)
        ink = rgb.min(axis=2) < INK_MIN
        ys, xs = np.where(ink)
        x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        crop = np.asarray(ref.crop((x0, y0, x1, y1)))
        m = crop.min(axis=2) < INK_MIN
        m = ndi.binary_fill_holes(ndi.binary_closing(m, np.ones((5, 5))))
        self.silhouette = m
        self.src = crop
        self.head_h = int(round(crop.shape[0] * 0.265))
        if not eyes or not mouth:
            det_eyes, det_mouth = self._detect(crop, m)
            eyes = eyes or det_eyes
            mouth = mouth or det_mouth
        self.eye_boxes = [tuple(int(v) for v in b) for b in eyes]
        self.mouth_box = tuple(int(v) for v in mouth)
        self.face = FaceSheet(face_path)
        # which face-sheet mouth plays each state, and at what width of the mouth box;
        # "ref" keeps the drawing's own mouth (Kai's reference is already open)
        self.mouth_pieces = mouth_pieces or {"closed": (2, 0.58), "mid": (4, 0.74), "open": "ref"}
        self.H = float(height_px)
        self.scale = self.H / crop.shape[0]

    # -- geometry ---------------------------------------------------------
    def _detect(self, rgb, sil):
        """Two eyes and a mouth, found by colour inside the drawing."""
        h, w = rgb.shape[:2]
        R, G, B = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
        head = np.zeros((h, w), bool)
        head[int(self.head_h * 0.25): int(self.head_h * 0.85), :] = True
        # the white of the eye: bright, inside the face, with the skin around it
        white = (rgb.min(axis=2) >= 228) & sil & head
        white = ndi.binary_opening(white, np.ones((3, 3)))
        lab, n = ndi.label(ndi.binary_dilation(white, np.ones((7, 7))))
        cand = []
        for i in range(1, n + 1):
            sel = (lab == i) & white
            if sel.sum() < 50:
                continue
            ys, xs = np.where(sel)
            bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
            if bw > 0.22 * rgb.shape[1] or bh > 0.18 * self.head_h:
                continue
            cand.append((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
        if len(cand) < 2:
            raise RuntimeError("could not find two eyes in the reference drawing; "
                               "pass --eye-box x0,y0,x1,y1 (repeatable)")
        cand = sorted(cand, key=lambda b: b[0])
        cand.sort(key=lambda b: -((b[2] - b[0]) * (b[3] - b[1])))
        two = sorted(cand[:2], key=lambda b: b[0])
        eyes = [(b[0] - 4, b[1] - 4, b[2] + 4, b[3] + 5) for b in two]
        pink = (R > 150) & (R - G > 55) & (B > 85) & (B < 205) & sil
        pink[: int(self.head_h * 0.62), :] = False
        pink[self.head_h:, :] = False
        lab2, n2 = ndi.label(pink)
        best, area = None, 0
        for i in range(1, n2 + 1):
            sel = lab2 == i
            if sel.sum() > area:
                ys, xs = np.where(sel)
                best = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
                area = int(sel.sum())
        if best is None or area < 120:
            raise RuntimeError("could not find the mouth in the reference drawing; "
                               "pass --mouth-box x0,y0,x1,y1")
        mouth = (best[0] - 4, best[1] - 4, best[2] + 4, best[3] + 4)
        return eyes, mouth

    # -- skin -------------------------------------------------------------
    @staticmethod
    def _is_skin(sub):
        R, G, B = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
        return (R > 205) & (G > 165) & (R - B > 18) & (R - B < 100) & (R - G < 50)

    def _cover(self, img, box, ring=9, feather=3.5):
        """Carry the drawing's own skin across a feature that is being swapped.

        The skin in a ring around the feature is fitted with a smooth plane and
        that plane fills the feature, under an elliptical mask that fades into the
        drawing. Nothing is invented but the shading, and it comes from the skin
        that is already there.
        """
        x0, y0 = max(0, box[0] - ring), max(0, box[1] - ring)
        x1 = min(self.src.shape[1], box[2] + ring)
        y1 = min(self.src.shape[0], box[3] + ring)
        sub = self.src[y0:y1, x0:x1].astype(np.float64)
        h, w = sub.shape[:2]
        inner = (box[0] - x0, box[1] - y0, box[2] - x0, box[3] - y0)
        ys, xs = np.mgrid[0:h, 0:w]
        cx, cy = (inner[0] + inner[2]) / 2.0, (inner[1] + inner[3]) / 2.0
        rx, ry = max(1.0, (inner[2] - inner[0]) / 2.0), max(1.0, (inner[3] - inner[1]) / 2.0)
        inside = ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2 <= 1.0
        skin = self._is_skin(sub) & ~ndi.binary_dilation(inside, np.ones((5, 5)))
        out = sub.copy()
        if skin.sum() >= 20:
            A = np.stack([np.ones(skin.sum()), xs[skin], ys[skin]], axis=1)
            flat = np.stack([np.ones(h * w), xs.ravel(), ys.ravel()], axis=1)
            for c in range(3):
                coef, *_ = np.linalg.lstsq(A, sub[:, :, c][skin], rcond=None)
                out[:, :, c] = (flat @ coef).reshape(h, w)
        from PIL import ImageDraw, ImageFilter
        patch = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        mask = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(mask)
        rad = max(2, int(min(inner[2] - inner[0], inner[3] - inner[1]) * 0.35))
        d.rounded_rectangle([inner[0], inner[1], inner[2], inner[3]], radius=rad, fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(feather))
        img.paste(patch, (x0, y0), mask)

    def _put(self, img, piece, centre, width):
        scale = width / piece.size[0]
        p = piece.resize((max(1, int(round(piece.size[0] * scale))),
                          max(1, int(round(piece.size[1] * scale)))), Image.LANCZOS)
        img.alpha_composite(p, (int(centre[0] - p.size[0] / 2), int(centre[1] - p.size[1] / 2)))

    # -- the frame --------------------------------------------------------
    def face_state(self, blink=False, mouth="open"):
        """The whole drawing at its native size, with the face set for this frame."""
        img = Image.fromarray(np.dstack([self.src, (self.silhouette * 255).astype(np.uint8)]), "RGBA")
        mb = self.mouth_box
        spec = self.mouth_pieces.get(mouth, "ref")
        if spec != "ref":
            idx, frac = spec
            self._cover(img, mb, ring=10, feather=3.5)
            piece = self.face.mouths[idx]
            self._put(img, piece, ((mb[0] + mb[2]) / 2.0, (mb[1] + mb[3]) / 2.0),
                      (mb[2] - mb[0]) * frac)
        if blink:
            for b in self.eye_boxes:
                self._cover(img, b, ring=9, feather=3.0)
            lid = self.face.lids[0]
            for b in self.eye_boxes:
                ew = b[2] - b[0]
                self._put(img, lid, ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0 + ew * 0.02), ew * 0.98)
        return img


def _fit(img: Image.Image, w=None, h=None) -> Image.Image:
    """Scale a piece to a target width or height (never used on the drawings themselves
    beyond matching one sheet's scale to another)."""
    sw, sh = img.size
    if w is not None:
        s = w / sw
    else:
        s = h / sh
    return img.resize((max(1, int(round(sw * s))), max(1, int(round(sh * s)))), Image.LANCZOS)


def _rot(img: Image.Image, deg: float) -> Image.Image:
    return img.rotate(deg, resample=Image.BICUBIC, expand=True)


class Body:
    """A standing Kai, assembled from the parts, that can be posed per frame."""

    HEAD_FRAC = 0.215      # head height as a share of the whole figure
    TORSO_FRAC = 0.365
    SHORTS_FRAC = 0.135
    LEG_FRAC = 0.335

    def __init__(self, parts: Parts, height_px=1180):
        self.p = parts
        H = float(height_px)
        self.H = H
        if parts.head_ref is not None:
            self.head = _fit(parts.head_ref, h=H * self.HEAD_FRAC)
            hw0, hh0 = self.head.size
            bx = [int(v * hw0) for v in (0.44, 0.79)]
            by = [int(v * hh0) for v in (0.50, 0.78)]
            mx = [int(v * hw0) for v in (0.48, 0.72)]
            my = [int(v * hh0) for v in (0.78, 0.97)]
            arr = np.asarray(self.head.convert("RGB"))
            def ring_skin(b):
                outer = arr[max(0, b[1] - 10):b[3] + 10, max(0, b[0] - 10):b[2] + 10].reshape(-1, 3)
                inner = arr[b[1]:b[3], b[0]:b[2]].reshape(-1, 3)
                keep = [p for p in outer if p.min() > 150]
                return tuple(int(v) for v in np.median(np.array(keep), axis=0)) if keep else (240, 205, 185)
            self._eye_sprite = self.head.crop((bx[0], by[0], bx[1], by[1])).convert("RGBA")
            self._mouth_sprite = self.head.crop((mx[0], my[0], mx[1], my[1])).convert("RGBA")
            base = self.head.copy()
            from PIL import ImageDraw
            d = ImageDraw.Draw(base)
            d.rectangle([bx[0], by[0], bx[1], by[1]], fill=ring_skin((bx[0], by[0], bx[1], by[1])))
            d.rectangle([mx[0], my[0], mx[1], my[1]], fill=ring_skin((mx[0], my[0], mx[1], my[1])))
            self.head = base.convert("RGBA")
            self._face_boxes = (bx, by, mx, my)
        else:
            self.head = _fit(parts.head, h=H * self.HEAD_FRAC)
            self._face_boxes = None
        self.hair = _fit(parts.hair, w=self.head.size[0] * 1.06)
        self.body = _fit(parts.body, h=H * self.TORSO_FRAC)
        self.shorts = _fit(parts.shorts, w=self.body.size[0] * 1.02)
        self.arm_up = _fit(parts.sleeve, h=H * 0.155)
        self.arm_lo = _fit(parts.forearm, h=H * 0.175)
        self.leg = _fit(parts.leg, h=H * self.LEG_FRAC)
        hw = self.head.size[0]
        self.brow = _fit(parts.brow, w=hw * 0.52)
        self.eyes_open = _fit(parts.eye_open, w=hw * 0.50)
        self.eyes_closed = _fit(parts.eye_closed, w=hw * 0.50)
        self.mouths = {
            "closed": _fit(parts.mouth_closed, w=hw * 0.17),
            "mid": _fit(parts.mouth_mid, w=hw * 0.21),
            "open": _fit(parts.mouth_open, w=hw * 0.26),
        }
        self.W = int(max(self.body.size[0], self.head.size[0], self.hair.size[0],
                         self.leg.size[0] * 2.4) + H * 0.22)

    def _paste_centered(self, canvas, img, cx, cy):
        canvas.alpha_composite(img, (int(cx - img.size[0] / 2), int(cy - img.size[1] / 2)))

    def pose(self, leg_phase=0.0, arm_phase=0.0, bob=0.0, lean=0.0,
             mouth="closed", blink=False, talk_lift=0.0):
        """One frame. leg_phase drives the stride; the arms swing against it."""
        H = self.H
        W = self.W
        canvas = Image.new("RGBA", (W, int(H * 1.06)), (0, 0, 0, 0))
        cx = W / 2.0
        top = int(H * 0.02) + int(bob)

        head_h = self.head.size[1]
        torso_h = self.body.size[1]
        shorts_h = self.shorts.size[1]
        leg_h = self.leg.size[1]

        head_top = top
        torso_top = head_top + int(head_h * 0.86) + int(talk_lift * head_h * 0.02)
        shorts_top = torso_top + int(torso_h * 0.94)
        leg_top = shorts_top + int(shorts_h * 0.55)

        swing = np.sin(leg_phase) * 19.0
        arm_swing = -swing * 0.85

        # legs: rotate about the hip, so the foot travels and lifts
        for sgn, side in ((-1, -1), (1, 1)):
            ang = swing * sgn
            leg = self.leg.copy()
            la = np.asarray(leg).copy()
            la[: int(la.shape[0] * 0.30), :, 3] = 0
            leg = Image.fromarray(la, "RGBA")
            leg = _rot(leg, ang)
            px = cx + side * self.leg.size[0] * 0.42 - leg.size[0] / 2
            py = leg_top - (leg.size[1] - leg_h) * 0.55
            canvas.alpha_composite(leg, (int(px), int(py)))

        body = _rot(self.body, lean * 0.4)
        canvas.alpha_composite(body, (int(cx - body.size[0] / 2), torso_top))
        shorts = _rot(self.shorts, lean * 0.4)
        canvas.alpha_composite(shorts, (int(cx - shorts.size[0] / 2), shorts_top))

        # arms in front of the body, hanging from the shoulder line, swinging opposite the legs
        for sgn, side in ((-1, -1), (1, 1)):
            ang = arm_swing * sgn
            up = _rot(self.arm_up, ang * 0.9)
            lo = _rot(self.arm_lo, ang * 1.5)
            ax = cx + side * (self.body.size[0] * 0.455)
            ay = torso_top + int(torso_h * 0.105)
            canvas.alpha_composite(up, (int(ax - up.size[0] / 2), ay))
            canvas.alpha_composite(lo, (int(ax - lo.size[0] / 2 + ang * 0.6), ay + int(up.size[1] * 0.70)))

        head = self.head.copy()
        if self._face_boxes:
            bx, by, mx, my = self._face_boxes
            if blink:
                eye = _fit(self.p.eye_closed, w=bx[1] - bx[0])
                self._paste_centered(head, eye, (bx[0] + bx[1]) / 2, (by[0] + by[1]) / 2)
            else:
                head.alpha_composite(self._eye_sprite, (bx[0], by[0]))
            key = "open" if mouth == "open" else mouth
            if key == "open":
                head.alpha_composite(self._mouth_sprite, (mx[0], my[0]))
            else:
                m = _fit(self.p.mouth_closed if key == "closed" else self.p.mouth_mid,
                         w=(mx[1] - mx[0]) * 0.8)
                self._paste_centered(head, m, (mx[0] + mx[1]) / 2, (my[0] + my[1]) / 2 + 2)
        else:
            eyes = self.eyes_closed if blink else self.eyes_open
            self._paste_centered(head, eyes, head.size[0] * 0.50, head.size[1] * 0.46)
            m = self.mouths.get(mouth, self.mouths["closed"])
            self._paste_centered(head, m, head.size[0] * 0.53, head.size[1] * 0.71)
        canvas.alpha_composite(head, (int(cx - head.size[0] / 2), head_top))

        if not self._face_boxes:
            hair = _rot(self.hair, lean * 0.5)
            canvas.alpha_composite(hair, (int(cx - hair.size[0] / 2), head_top - int(hair.size[1] * 0.56)))

        bbox = canvas.getbbox()
        return canvas.crop(bbox) if bbox else canvas
