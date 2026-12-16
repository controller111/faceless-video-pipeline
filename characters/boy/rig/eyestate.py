"""Eye state for the boy rig, per pose, with the ring rule enforced.

Rule (parent's decision, 16 Dec 6:55 PM):
  - The closed eye is the lid arc alone: the ring and the pupil are erased.
  - That is only allowed where each eye's ring is a free-standing ink component.
  - If a ring is fused with the face's own edge, the pose REFUSES the blink and
    raises, naming the pose. There is no quiet fallback to the ring-kept variant.
  - Blinks therefore belong to frontal and near-frontal poses only.

Two gate conditions, both required, and each failure names itself:
  leak    - a pixel changed outside the eye boxes
  closure - ring or pupil ink survives where the lid does not cover it

Sprite facts that bit us once already:
  - the manifest's eye entries are [cx, cy, HALF_width, HALF_height];
  - the face is transparent in the sprite, not opaque white, so an erase clears
    to transparent, never to opaque white and never to transparent black;
  - the shirt-colour pass left a green under-stroke beneath some eye rings, so
    the erase clears every non-transparent pixel in the ring's footprint.
"""
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path('/home/sandbox/poses')
M = json.load(open(ROOT / 'boy4/manifest.json'))
assert 'half-extent' in M.get('_readme', ''), 'manifest eye-box format not declared'


class BlinkUnavailable(RuntimeError):
    pass


def _ink(im):
    a = np.array(im.convert('RGBA'))
    return (a[:, :, :3].max(2) < 120) & (a[:, :, 3] > 16)


def _boxes(pose):
    out = []
    for cx, cy, w, h in M['states'][pose]['eyes']:
        out.append((int(cx - w), int(cy - h), int(cx + w), int(cy + h)))
    return out


def _sprite(pose):
    return Image.open(ROOT / M['states'][pose]['sprite']).convert('RGBA')


def ring_components(pose):
    """One component id per eye, or raise BlinkUnavailable naming the eye."""
    sp = _sprite(pose)
    ink = _ink(sp)
    lab, n = ndimage.label(ink)
    sizes = ndimage.sum(ink, lab, range(1, n + 1))
    body = int(np.argmax(sizes)) + 1
    ids = []
    for i, (x0, y0, x1, y1) in enumerate(_boxes(pose)):
        seen = sorted(set(lab[y0:y1, x0:x1].ravel()) - {0})
        cand = [c for c in seen if c != body and sizes[c - 1] > 300]
        if not cand:
            raise BlinkUnavailable(
                'pose %r: eye %d ring is fused with the face edge (component %d, %d px)'
                % (pose, i + 1, body, int(sizes[body - 1])))
        ids.append(max(cand, key=lambda c: sizes[c - 1]))
    return ids


def lid_geometry(pose, ids=None, stroke=None):
    """[(top, bot)] polygons for each eye's lid, measured on the ring itself."""
    if ids is None:
        ids = ring_components(pose)
    ink = _ink(_sprite(pose))
    lab = ndimage.label(ink)[0]
    out = []
    for cid, (x0, y0, x1, y1) in zip(ids, _boxes(pose)):
        comp = lab == cid
        sw = int(round(2 * ndimage.distance_transform_edt(comp).max())) if stroke is None else stroke
        half = max(3, sw // 2)
        yc = int(round(y0 + 0.485 * (y1 - y0)))
        cols = np.where(comp[yc - 2:yc + 3, :].any(0))[0]
        xL, xR = int(cols.min()) + 1, int(cols.max()) - 1
        bow = int(round(0.10 * (y1 - y0)))
        top, bot = [], []
        for x in range(xL, xR + 1):
            u = (x - xL) / float(max(1, xR - xL))
            y = yc + bow * np.sin(np.pi * u)
            top.append((x, y - half))
            bot.append((x, y + half))
        out.append((top, bot))
    return out


def lid_mask(pose, ids=None, stroke=None, size=None):
    sp = _sprite(pose)
    im = Image.new('L', size or sp.size, 0)
    dr = ImageDraw.Draw(im)
    for top, bot in lid_geometry(pose, ids, stroke):
        dr.polygon(top + bot[::-1], fill=255)
    return np.array(im) > 0


def blink_sprite(pose, stroke=None):
    """Closed-eye sprite: ring and pupil cleared to transparent, lid arc alone."""
    ids = ring_components(pose)          # raises if the rule is broken
    sp = _sprite(pose)
    a = np.array(sp)
    ink = _ink(sp)
    lab = ndimage.label(ink)[0]
    opaque = a[:, :, 3] > 0
    for cid in ids:
        comp = lab == cid
        # the whole eye disc: ring stroke, pupil, and the green under-shapes the
        # shirt-colour pass left inside it. Bounded by the ring, so nothing else.
        disc = ndimage.binary_fill_holes(ndimage.binary_dilation(comp, iterations=2))
        a[disc & opaque] = (255, 255, 255, 0)
    im = Image.fromarray(a)
    dr = ImageDraw.Draw(im)
    for top, bot in lid_geometry(pose, ids, stroke):
        dr.polygon(top + bot[::-1], fill=(2, 2, 2, 255))
    return im


GREEN = {(40, 145, 48), (41, 145, 48)}


def clear_green(im, pose, mouth_span=None):
    """The shirt-colour pass left green under-strokes inside the eye discs (and
    under the mouth line). Inside the face nothing is legitimately shirt green,
    so inside those boxes green goes to zero: transparent, not white."""
    a = np.array(im)
    h, w = a.shape[:2]
    boxes = list(_boxes(pose)) if M['states'][pose].get('eyes') else []
    if mouth_span:
        mx0, mx1, my0, my1 = mouth_span
        boxes.append((mx0 - 6, my0 - 6, mx1 + 6, my1 + 6))
    n = 0
    for bx0, by0, bx1, by1 in boxes:
        x0 = max(0, int(bx0)); x1 = min(w, int(bx1) + 1)
        y0 = max(0, int(by0)); y1 = min(h, int(by1) + 1)
        box = a[y0:y1, x0:x1, :3].astype(int)
        m = np.zeros(box.shape[:2], bool)
        for g in GREEN:
            m |= (box == np.array(g)).all(2)
        n += int(m.sum())
        a[y0:y1, x0:x1][m] = (255, 255, 255, 0)
    return Image.fromarray(a), n


def green_count(im, pose, mouth_span=None):
    a = np.array(im)
    h, w = a.shape[:2]
    boxes = list(_boxes(pose)) if M['states'][pose].get('eyes') else []
    if mouth_span:
        mx0, mx1, my0, my1 = mouth_span
        boxes.append((mx0 - 6, my0 - 6, mx1 + 6, my1 + 6))
    n = 0
    for bx0, by0, bx1, by1 in boxes:
        x0 = max(0, int(bx0)); x1 = min(w, int(bx1) + 1)
        y0 = max(0, int(by0)); y1 = min(h, int(by1) + 1)
        box = a[y0:y1, x0:x1, :3].astype(int)
        for g in GREEN:
            n += int((box == np.array(g)).all(2).sum())
    return n


def _flatten(im):
    im = im.convert('RGBA')
    bg = Image.new('RGB', im.size, 'white')
    bg.paste(im, (0, 0), im)
    return bg


def verify_blink(pose, tol=12):
    """(ok, reason). Both conditions: contained, and closed where the lid is not."""
    neutral = _flatten(_sprite(pose))
    blink_im = blink_sprite(pose)
    blink = _flatten(blink_im)
    d = np.abs(np.array(neutral).astype(int) - np.array(blink).astype(int)).max(2) > 8

    ids = ring_components(pose)
    allowed = np.zeros(d.shape, bool)
    for x0, y0, x1, y1 in _boxes(pose):
        allowed[max(0, y0 - tol):y1 + tol, max(0, x0 - tol):x1 + tol] = True
    ink = _ink(_sprite(pose))
    lab = ndimage.label(ink)[0]
    for cid in ids:
        ys, xs = np.where(lab == cid)
        h = int(round(0.10 * (ys.max() - ys.min())))
        allowed[max(0, int(ys.min()) - h - tol):int(ys.max()) + h + tol,
                max(0, int(xs.min()) - tol):int(xs.max()) + tol] = True
    outside = int((d & ~allowed).sum())
    if outside:
        return False, 'leak: %d px changed outside the eye boxes' % outside

    lid = lid_mask(pose, ids, size=_sprite(pose).size)
    blink_ink = _ink(blink_im)
    left = 0
    for cid in ids:
        comp = lab == cid
        pupil = ndimage.binary_fill_holes(comp) & ink & ~comp
        left += int((blink_ink & (comp | pupil) & ~lid).sum())
    if left:
        return False, 'closure: %d px of the ring or pupil survive' % left
    return True, 'contained and closed (%d px changed, 0 outside, 0 eye ink left)' % int(d.sum())


# poses the gate passes but the parent excluded by decision (16 Dec 7:00 PM):
# the blink would replace the expression the eye's own shape carries
EXCLUDED = {
    'angry': 'excluded by decision: a blink replaces the hard angled lid the pose exists for',
    'sad': 'excluded by decision: a blink replaces the droop the pose exists for',
}


OUT = {
    'laughing': 'withdrawn from the library: different character design (three-quarter head, ear, nose, solid hair)',
}


def supports_blink(pose):
    if pose in OUT:
        return False, OUT[pose]
    if pose in EXCLUDED:
        return False, EXCLUDED[pose]
    if not M['states'][pose].get('eyes'):
        return False, 'no eye boxes recorded for this pose'
    try:
        ring_components(pose)
    except BlinkUnavailable as e:
        return False, str(e)
    return verify_blink(pose)


if __name__ == '__main__':
    rows = [(p,) + supports_blink(p) for p in M['states']]
    for pose, ok, why in rows:
        print('%-14s %-5s %s' % (pose, 'YES' if ok else 'no', why))
    print('\nsupported: %d of %d' % (sum(1 for r in rows if r[1]), len(rows)))
