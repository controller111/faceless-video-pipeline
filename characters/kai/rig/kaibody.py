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
