"""Movement showcase: all twenty poses, white ground, contact shadow only.

Every pose breathes, gets a 2-4 degree tilt with an overshoot that settles on
entry, blinks at irregular intervals where the drawing yields eyes, and the
poses that speak get a mouth driven by the loudness of a short spoken line.
No room, no floor line, no captions.
"""
import json, math, sys
from pathlib import Path
from io import BytesIO
import numpy as np
from PIL import Image, ImageDraw
from scipy.io import wavfile
from scipy import ndimage
import resvg_py
import sample as S
import mouth2

ROOT = Path('/home/sandbox/poses')
import eyestate as E
M = json.load(open(ROOT / 'boy4/manifest.json'))
S.STATES = M['states']
K = 1370.0 / 1741.0       # figure height on screen, the framing of the samples
GROUND_ROW = 1850.0
S.SCREEN = K
# Per-pose scale is measured, not tabulated. The face circle drives it: every
# sprite is already normalised to a common drawn-face height, so the face rule
# gives one scale for all twenty poses. Where that scale would push a pose's
# tilted ink past the frame edge, the frame wins and the pose is cut to the
# largest scale that fits - the deficit is reported, not hidden in a table.
HALF_BUDGET = 534.0            # px from centre to the frame edge, 6 px of margin
FACE_REF = None                # median drawn-face height in sprite px
_FH, _SPAN, _K = {}, {}, {}
FPS = 24
HOLD = 1.2                     # seconds per pose
GROUND = GROUND_ROW
LINE = '/downloads/speech-20261216-155800-4c0c0ad4.wav'
SR = 44100
# One shadow colour, read by every path that draws a frame. The module default
# used to be the shirt green, and the delivered movement video only got grey
# because that run overrode it from outside - which is exactly how a green
# shadow reaches a frame nobody looks at twice.
SHADOW_FILL = '#C4C4C4'
SHADOW = '<ellipse cx="%.1f" cy="%.1f" rx="206" ry="15" fill="' + SHADOW_FILL + '"/>'

# laughing is withdrawn from the library: it is a different character design
# (three-quarter head, ear, nose, solid hair), so it does not go in a scene at
# any size. It is not a pose that merely cannot blink.
OUT_OF_LIBRARY = {'laughing': 'different character design: three-quarter head with an ear, a nose and a solid hair mass'}
ORDER = ['idle', 'talking', 'thinking', 'shocked', 'thumbs_up', 'pointing',
         'shrug', 'waving', 'clapping', 'angry', 'sad',
         'jumping', 'running_front', 'running_side', 'walking', 'bending',
         'sitting', 'sleeping', 'phone_call', 'idle']
SPEAKS = {'talking', 'angry', 'phone_call'}

_MOUTH = {}


def mouth_for(state):
    if state in _MOUTH:
        return _MOUTH[state]
    sp = Image.open(ROOT / M['states'][state]['sprite']).convert('RGBA')
    eyes = M['states'][state].get('eyes')
    prof = None
    if eyes:
        try:
            prof = mouth2.profile_for(sp, eyes)
        except SystemExit:
            prof = None
    _MOUTH[state] = prof
    return prof


def mouth_shape(prof, amp, hmax=62.0):
    xs, pr = prof
    XL, XR = xs[0], xs[-1]
    span = XR - XL
    inset = span * 0.07
    top, bot = [], []
    for x in xs:
        if x < XL + inset or x > XR - inset:
            continue
        u = (x - (XL + inset)) / float(span - 2 * inset)
        taper = math.sin(math.pi * u) ** 0.7
        y = pr[x][1]
        top.append((x, y))
        bot.append((x, y + hmax * amp * taper))
    return top + bot[::-1]


def mouth_plan(state):
    """How this pose's mouth moves. A drawing that already has an open mouth is
    squashed vertically about its lower lip, so its own interior (teeth, tongue)
    goes with it and nothing is pasted over the top. A drawing with a closed
    mouth line gets a shape hung under that line, corners kept."""
    sp = Image.open(ROOT / M['states'][state]['sprite']).convert('RGBA')
    a = np.array(sp)
    prof = mouth_for(state)
    if prof is None:
        return ('none', None)
    xs, pr = prof
    x0, x1 = xs[0], xs[-1]
    y0 = min(pr[x][0] for x in xs)
    y1 = max(pr[x][1] for x in xs)
    box = a[y0:y1 + 1, x0:x1 + 1]
    rgb = box[:, :, :3].astype(int)
    dark = rgb.max(2) < 90
    page = rgb.min(2) > 240
    inside = (~dark) & (~page)
    if inside.sum() > 40:              # open mouth: teeth, tongue, its interior
        return ('squash', (x0, y0, x1, y1))
    return ('hang', prof)


_MSPAN = {}


def mouth_span(state):
    """This pose's mouth line, and how its mouth moves. Cached: it is read off
    the sprite once, not guessed from a chart."""
    if state in _MSPAN:
        return _MSPAN[state]
    plan_kind = mouth_plan(state)
    kind, data = plan_kind
    if kind == 'none':
        _MSPAN[state] = (None, None, None)
        return _MSPAN[state]
    if kind == 'squash':
        x0, y0, x1, y1 = data
        span = (x0, x1, y0, y1)
    else:
        xs, pr = data
        span = (xs[0], xs[-1], min(pr[x][0] for x in xs), max(pr[x][1] for x in xs))
    _MSPAN[state] = (plan_kind, span, kind)
    return _MSPAN[state]


def apply_mouth(im, state, amp):
    """The mouth stage, always last, on whatever the eye stage produced. Every
    pixel it vacates is transparent: the face is transparent, so an opaque white
    patch would only hide the defect on a white page."""
    plan_kind, span, kind = mouth_span(state)
    if plan_kind is None:
        if state in CHART_MOUTH and amp > 0.30:
            mb = own_mouth_box(state)
            if mb is None:
                return im
            x0, y0, x1, y1 = mb
            rest_h = y1 - y0 + 1
            tw = x1 - x0 + 1
            # one continuous ramp across the whole openable range: the upper lip
            # lifts 20 px and the opening deepens 35 px, both proportional to the
            # opening, so nothing steps when the amplitude crosses the threshold
            opening = max(0.0, (amp - 0.30) / 0.70)
            lift = int(round(20.0 * opening))
            deepen = int(round(35.0 * opening))
            ty = y0 - lift
            target_bottom = y1 + deepen
            depth = max(1, target_bottom - ty)
            # the upper lip is the pose's OWN stroke, lifted by the ramp. Pasting
            # the chart's stroke instead made the box jump 12 px at the first
            # increment, because it is a different shape from this pose's mouth;
            # the chart is the open-mouth reference, not a drop-in lip.
            src = np.array(im)
            lip = src[y0:y1 + 1, x0:x1 + 1].copy()
            lip[:, :, 3] = np.where(lip[:, :, :3].max(2) < 120, lip[:, :, 3], 0)
            lip[:, :, :3] = 2
            mg = 4
            ImageDraw.Draw(im).rectangle((x0 - mg, y0 - mg, x1 + mg, target_bottom + mg),
                                         fill=(255, 255, 255, 0))
            lip_im = Image.fromarray(lip)
            im.paste(lip_im, (x0, ty), lip_im)
            pink = lip[:, :, 3] > 16
            pxs, prd = [], {}
            for cx in range(tw):
                col = np.where(pink[:, cx])[0]
                if col.size:
                    pxs.append(x0 + cx)
                    # fill from the lip's own top edge down past its own bottom,
                    # so at zero opening the shape IS the rest mouth
                    prd[x0 + cx] = (ty + int(col.min()), ty + int(col.max()))
            if pxs:
                ImageDraw.Draw(im).polygon(mouth_shape((pxs, prd), 1.0, hmax=55.0 * opening),
                                           fill=(2, 2, 2, 255))
        return im
    if kind == 'squash':
        x0, y0, x1, y1 = span
        mg = 4
        box = (x0 - mg, y0 - mg, x1 + mg + 1, y1 + mg + 1)
        piece = im.crop(box)
        k = 0.55 + 0.45 * amp
        nh = max(6, int(round(piece.size[1] * k)))
        piece = piece.resize((piece.size[0], nh), Image.LANCZOS)
        ImageDraw.Draw(im).rectangle(box, fill=(255, 255, 255, 0))
        im.paste(piece, (box[0], box[3] - nh), piece)
    elif kind == 'hang' and amp > 0.001:
        ImageDraw.Draw(im).polygon(mouth_shape(plan_kind[1], amp), fill=(2, 2, 2, 255))
    return im


# Poses whose own mouth line the reader cannot find but which speak: they take
# the chart's open-mouth state instead. The chart patch is ink only, so it goes
# on top of the pose without carrying the chart's paper or its outline.
CHART_MOUTH = {
    'phone_call': {'drawing': '/downloads/1000272429-da5dc0f3-60df2828.jpg',
                   'box': [611, 658, 669, 687]},      # chart #8, the O mouth
}
_CMP = {}


def chart_mouth_patch(state):
    """The chart's mouth ink as a transparent RGBA patch, cropped to its bbox."""
    if state in _CMP:
        return _CMP[state]
    d = CHART_MOUTH[state]
    im = Image.open(d['drawing']).convert('RGB')
    x0, y0, x1, y1 = d['box']
    a = np.array(im.crop((x0, y0, x1 + 1, y1 + 1))).astype(int)
    ink = a.min(2) < 120
    lab, n = ndimage.label(ink)
    keep = np.zeros_like(ink)
    for cid in range(1, n + 1):
        m = lab == cid
        if m[0, :].any():
            continue
        keep |= m
    ys, xs = np.where(keep)
    keep = keep[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    rgba = np.zeros(keep.shape + (4,), np.uint8)
    rgba[keep] = (2, 2, 2, 255)
    _CMP[state] = Image.fromarray(rgba)
    return _CMP[state]


_MB = {}


def own_mouth_box(state):
    """Where the pose's own mouth stroke sits: the small, wide ink component in
    the lower face. Eyes and rings are excluded by size and shape."""
    if state in _MB:
        return _MB[state]
    sp = Image.open(ROOT / M['states'][state]['sprite']).convert('RGBA')
    a = np.array(sp)
    ink = (a[:, :, :3].max(2) < 120) & (a[:, :, 3] > 16)
    eyes = M['states'][state].get('eyes')
    top = int(max(cy + h for cx, cy, w, h in eyes)) if eyes else 0
    lab, n = ndimage.label(ink)
    best = None
    for cid in range(1, n + 1):
        m = lab == cid
        area = int(m.sum())
        if area < 200 or area > 4000:
            continue
        ys, xs = np.where(m)
        h = ys.max() - ys.min() + 1
        w = xs.max() - xs.min() + 1
        if ys.min() < top:
            continue
        if w / float(h) < 2.0 or w < 40:
            continue
        if best is None or area > best[0]:
            best = (area, int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
    _MB[state] = None if best is None else best[1:]
    return _MB[state]


def pose_image(state, amp, blink):
    """Eye state, then mouth, in that order, for one pose. A pose whose eye ring
    is not free-standing refuses the blink by name; there is no quiet fallback."""
    ok, why = E.supports_blink(state)
    if blink and not ok:
        raise E.BlinkUnavailable(why if why.startswith('pose ') else "pose '%s': %s" % (state, why))
    if blink:
        im = E.blink_sprite(state)
    else:
        im = Image.open(ROOT / M['states'][state]['sprite']).convert('RGBA')
    span = mouth_span(state)[1]
    im, _n = E.clear_green(im, state, span)
    if state in SPEAKS:
        im = apply_mouth(im, state, amp)
        im, _n = E.clear_green(im, state, span)
    mb = mouth_box(state)
    if mb:
        im = clear_green_box(im, mb)
    im, _f = clear_green_fringe(im)
    return im


TILT_MAX = math.radians(2.8)


_EXT = {}


def face_h(state):
    """Measured face circle: the height of the transparent region the head's own
    outline encloses. The hair above it varies between drawings and is excluded."""
    if state in _FH:
        return _FH[state]
    sp = Image.open(ROOT / M['states'][state]['sprite']).convert('RGBA')
    a = np.array(sp)
    lab, n = ndimage.label(a[:, :, 3] == 0)
    border = set(lab[0, :]) | set(lab[-1, :]) | set(lab[:, 0]) | set(lab[:, -1])
    best, h = 0, None
    for cid in range(1, n + 1):
        if cid in border:
            continue
        m = lab == cid
        s = int(m.sum())
        if s < 4000 or s <= best:
            continue
        ys = np.where(m)[0]
        best, h = s, int(ys.max() - ys.min() + 1)
    if h is None:                     # no enclosed region: fall back to the record
        f = M['states'][state].get('face_px')
        h = int(round(f[1] * M['states'][state]['scale'])) if f else None
    _FH[state] = h
    return h


def span_half(state):
    """Half the widest the pose's ink gets on screen at K, tilt included."""
    if state in _SPAN:
        return _SPAN[state]
    d = M['states'][state]
    sp = Image.open(ROOT / d['sprite']).convert('RGBA')
    ax, ay = d['anchor']
    lo, hi = 1e9, -1e9
    for th in (-TILT_MAX, TILT_MAX):
        ca, sa = math.cos(th), math.sin(th)
        R = np.array([[ca, -sa], [sa, ca]]) * K
        Mx = np.zeros((3, 3)); Mx[2, 2] = 1.0
        Mx[0, 0], Mx[0, 1], Mx[1, 0], Mx[1, 1] = R[0, 0], R[0, 1], R[1, 0], R[1, 1]
        Mx[0, 2] = 900 - (R[0, 0] * ax + R[0, 1] * ay)
        Mx[1, 2] = 1878 - (R[1, 0] * ax + R[1, 1] * ay)
        coeffs = tuple(np.linalg.inv(Mx).ravel()[:6])
        t = sp.transform((1800, 1920), Image.AFFINE, coeffs, resample=Image.NEAREST)
        cols = np.where((np.array(t)[:, :, 3] > 16).any(0))[0]
        lo = min(lo, int(cols.min()) - 900); hi = max(hi, int(cols.max()) - 900)
    _SPAN[state] = (hi - lo) / 2.0
    return _SPAN[state]


def own_scale(state):
    """The face circle decides; the frame edge is the only thing that can cut it."""
    global FACE_REF
    if FACE_REF is None:
        vals = sorted(v for v in (face_h(x) for x in dict.fromkeys(ORDER)) if v)
        FACE_REF = float(vals[len(vals) // 2])
    h = face_h(state)
    k = K * (FACE_REF / float(h)) if h else K
    half = span_half(state)
    if half > 0:
        k = min(k, K * (HALF_BUDGET / half))
    return k


def scale_table():
    if FACE_REF is None:
        own_scale('idle')
    out = []
    for st in dict.fromkeys(ORDER):
        h = face_h(st)
        k = own_scale(st)
        out.append({'pose': st, 'face_px': h, 'k': round(k, 4),
                    'face_on_screen': int(round(h * k)),
                    'face_rule_k': round(K * (FACE_REF / float(h)), 4),
                    'frame_limited': bool(h and K * (FACE_REF / float(h)) > k + 1e-6)})
    return out


def extent(state):
    """Measured, not estimated: rotate the actual drawing to the largest tilt it
    ever reaches and read where its ink really sits, relative to the foot anchor."""
    if state in _EXT:
        return _EXT[state]
    d = M['states'][state]
    sp = Image.open(ROOT / d['sprite']).convert('RGBA')
    ax, ay = d['anchor']
    k = own_scale(state)
    lo, hi = 1e9, -1e9
    for th in (-TILT_MAX, TILT_MAX):
        ca, sa = math.cos(th), math.sin(th)
        R = np.array([[ca, -sa], [sa, ca]]) * k
        Mx = np.zeros((3, 3)); Mx[2, 2] = 1.0
        Mx[0, 0], Mx[0, 1], Mx[1, 0], Mx[1, 1] = R[0, 0], R[0, 1], R[1, 0], R[1, 1]
        # anchor placed at x = 0 so the numbers are relative to it
        Mx[0, 2] = 900 - (R[0, 0] * ax + R[0, 1] * ay)
        Mx[1, 2] = 1878 - (R[1, 0] * ax + R[1, 1] * ay)
        coeffs = tuple(np.linalg.inv(Mx).ravel()[:6])
        t = sp.transform((1800, 1920), Image.AFFINE, coeffs, resample=Image.NEAREST)
        a = np.array(t)[:, :, 3] > 16
        cols = np.where(a.any(0))[0]
        # columns were drawn with the anchor at x=0, so add the 540 used as the
        # canvas centre back out again
        lo = min(lo, int(cols.min()) - 900)
        hi = max(hi, int(cols.max()) - 900)
    _EXT[state] = (lo, hi)
    return _EXT[state]


def offset_for(state):
    lo, hi = extent(state)
    return 540.0 - (lo + hi) / 2.0


SHADOW_RGB = (196, 196, 196)
OLD_GREEN = (40, 141, 43)          # the retired shadow green, #288D2B


def greenish(rgb):
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    return (g > r + 25) & (g > b + 25) & (g > 80)


def clear_green_fringe(im):
    """The shirt-colour pass left green on the antialiased edge between every
    black shape and the empty paper, so the character wears a 1 px green halo.
    Green there is never the shirt: clear it. Green deeper inside the shirt is
    left alone, because that is the shirt."""
    a = np.array(im)
    rgb = a[:, :, :3].astype(int)
    g = greenish(rgb) & (a[:, :, 3] > 16)
    ink = (rgb.max(2) < 120) & (a[:, :, 3] > 16)
    empty = a[:, :, 3] < 16
    fringe = g & ndimage.binary_dilation(ink, iterations=1) & ndimage.binary_dilation(empty, iterations=1)
    if fringe.any():
        a[fringe] = (255, 255, 255, 0)
    return Image.fromarray(a), int(fringe.sum())


def clear_green_box(im, box):
    """Zero green inside a named box, by hue, so a green under-stroke cannot
    survive by being one shade off the shirt colour."""
    a = np.array(im)
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(0, x0), max(0, y0)
    sub = a[y0:y1 + 1, x0:x1 + 1]
    if sub.size:
        m = greenish(sub[:, :, :3].astype(int)) & (sub[:, :, 3] > 16)
        if m.any():
            sub[m] = (255, 255, 255, 0)
            a[y0:y1 + 1, x0:x1 + 1] = sub
    return Image.fromarray(a)


def mouth_box(state):
    """The box the mouth stage owns: the chart target, or the pose's own line."""
    if state in CHART_MOUTH:
        mb = own_mouth_box(state)
        if mb:
            return mb
    span = mouth_span(state)[1]
    if span:
        x0, x1, y0, y1 = span
        return (x0, y0, x1, y1)
    return None


def green_left(im):
    a = np.array(im)
    return int((greenish(a[:, :, :3].astype(int)) & (a[:, :, 3] > 16)).sum())


def audit_mouth_green(state):
    """Zero green inside the mouth box, the same audit the eye boxes get."""
    im = pose_image(state, 0.7, False)
    mb = mouth_box(state)
    if not mb:
        return 0
    a = np.array(im)
    x0, y0, x1, y1 = mb
    box = a[max(0, y0 - 4):y1 + 4, max(0, x0 - 4):x1 + 4]
    return int((greenish(box[:, :, :3].astype(int)) & (box[:, :, 3] > 16)).sum())


def audit_frame(im):
    """A rendered frame carries no green shadow and does carry the grey one."""
    a = np.array(im.convert('RGB')).astype(int)
    bad = int(((a == np.array(OLD_GREEN)).all(2)).sum())
    grey = int(((a == np.array(SHADOW_RGB)).all(2)).sum())
    if bad:
        raise AssertionError('frame carries %d px of the retired green shadow' % bad)
    if grey < 500:
        raise AssertionError('frame carries only %d px of shadow grey, expected the ellipse' % grey)
    return bad, grey


def render(state, t_local, amp, blink):
    sp = pose_image(state, amp, blink)
    d = M['states'][state]
    ax, ay = d['anchor']
    k = own_scale(state) * (1.0 + 0.006 * math.sin(2 * math.pi * 0.30 * t_local))
    # tilt: a slow sway, plus an overshoot that settles over 0.18 s on entry
    sway = 1.6 * math.sin(2 * math.pi * 0.13 * t_local + 0.7)
    settle = 1.2 * math.exp(-t_local / 0.18) * math.cos(2 * math.pi * 1.6 * t_local)
    th = math.radians(sway + settle)
    fx, fy = offset_for(state), GROUND
    ca, sa = math.cos(th), math.sin(th)
    R = np.array([[ca, -sa], [sa, ca]]) * k
    Mx = np.zeros((3, 3)); Mx[2, 2] = 1.0
    Mx[0, 0], Mx[0, 1], Mx[1, 0], Mx[1, 1] = R[0, 0], R[0, 1], R[1, 0], R[1, 1]
    Mx[0, 2] = fx - (R[0, 0] * ax + R[0, 1] * ay)
    Mx[1, 2] = fy - (R[1, 0] * ax + R[1, 1] * ay)
    coeffs = tuple(np.linalg.inv(Mx).ravel()[:6])
    pose = sp.transform((1080, 1920), Image.AFFINE, coeffs, resample=Image.BICUBIC)
    a = np.array(pose)
    filled = ndimage.binary_fill_holes(a[:, :, 3] > 16)
    matte = np.zeros_like(a); matte[filled] = (255, 255, 255, 255)
    bg = Image.open(BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=(
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" '
        'viewBox="0 0 1080 1920"><rect x="0" y="0" width="1080" height="1920" '
        'fill="#FFFFFF"/>' + (SHADOW % (fx, GROUND - 4)) + '</svg>'))))).convert('RGBA')
    out = Image.alpha_composite(bg, Image.fromarray(matte))
    return Image.alpha_composite(out, pose).convert('RGB')


def plan():
    sr, line = wavfile.read(LINE)
    line = np.asarray(line, dtype=np.float32)
    if line.ndim > 1:
        line = line.mean(1)
    if sr != SR:
        n = int(round(len(line) * SR / sr))
        line = np.interp(np.linspace(0, len(line) - 1, n), np.arange(len(line)), line)
    line = line / max(1e-6, float(np.abs(line).max())) * 0.85
    n = int(round(HOLD * FPS))
    total = n * len(ORDER)
    track = np.zeros(int(round(total * SR / FPS)) + 1, dtype=np.float32)
    segs = []
    for idx, st in enumerate(ORDER):
        amp = np.zeros(n, dtype=np.float32)
        if st in SPEAKS:
            src = np.tile(line, int(np.ceil(n / (len(line) / SR * FPS))) + 1)
            need = int(round(n * SR / FPS))
            seg = src[:need]
            t0 = int(round(idx * n * SR / FPS))
            track[t0:t0 + len(seg)] = seg
            # loudness of exactly that audio, per frame
            hop = SR / FPS
            raw = []
            for i in range(n):
                c = int(i * hop); hh = max(1, int(hop * 0.75))
                s = seg[max(0, c - hh):c + hh]
                raw.append(float(np.sqrt((s ** 2).mean())) if s.size else 0.0)
            amp = np.asarray(raw, dtype=np.float32)
            amp = amp / max(1e-6, float(amp.max()))
            amp = np.clip(amp / max(float(np.percentile(amp, 95)), 1e-6), 0, 1)
            amp = np.convolve(amp, np.asarray([0.25, 0.5, 0.25]), mode='same')
        # blinks at an irregular interval per pose: one, sometimes two
        rng = np.random.default_rng(1000 + idx)
        blinks = [round(0.30 + 0.45 * float(rng.random()), 2)]
        if st in SPEAKS or idx % 3 == 1:
            b2 = blinks[0] + 0.45 + 0.30 * float(rng.random())
            if b2 < HOLD - 0.10:
                blinks.append(round(b2, 2))
        ok_blink, why_no = E.supports_blink(st)
        if not ok_blink:
            blinks = []                 # refused by name in the build, not silently here
        segs.append({'state': st, 'n': n, 'amp': amp, 'blinks': blinks})
    wavfile.write(ROOT / 'showcase.wav', SR, (track * 32767).astype(np.int16))
    return segs, total


def main():
    i0, i1 = int(sys.argv[1]), int(sys.argv[2])
    od = Path(sys.argv[3]); od.mkdir(parents=True, exist_ok=True)
    segs, total = plan()
    idx = []
    for s in segs:
        for i in range(s['n']):
            idx.append((s, i))
    print(json.dumps({'frames': len(idx), 'seconds': round(total, 3),
                      'mouth_poses': {s['state']: mouth_plan(s['state'])[0]
                                      for s in segs if s['state'] in SPEAKS}}))
    for k in range(i0, min(i1, len(idx))):
        s, i = idx[k]
        t_local = i / FPS
        amp = float(s['amp'][min(i, len(s['amp']) - 1)]) if s['state'] in SPEAKS else 0.0
        amp = min(amp, 0.78)
        if amp < 0.10:
            amp = 0.0
        blink = any(int(round(b * FPS)) <= i < int(round(b * FPS)) + 3 for b in s['blinks'])
        render(s['state'], t_local, amp, blink).save(od / f'f_{k:04d}.png')
    print('done', min(i1, len(idx)) - i0)


if __name__ == '__main__':
    main()
