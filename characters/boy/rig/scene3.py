import os, glob, json, subprocess, numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi

FPS = 24
N_FRAMES = 336                      # 14 s
S = 0.72
CW, CH = int(1600*S), int(2800*S)   # scene canvas (widest camera crop)
OUT_W, OUT_H = 1080, 1920
CARD = {d['num']: d for d in json.load(open('/tmp/card3.json'))}
SRC = '/downloads/'

# ---------------- the boy ----------------
def boy():
    p = CARD['2376']
    s = 1.50 * S
    im = Image.open(SRC + p['file']).convert('RGB')
    new = im.resize((int(im.width*s), int(im.height*s)), Image.LANCZOS)
    a = np.asarray(new.convert('L'))
    white = a > 246
    lab, n = ndi.label(white)
    border = set(lab[0,:]) | set(lab[-1,:]) | set(lab[:,0]) | set(lab[:,-1])
    m = np.isin(lab, [i for i in border if i > 0])
    alpha = np.where(m, 0, 255).astype(np.uint8)
    spr = new.convert('RGBA'); spr.putalpha(Image.fromarray(alpha).filter(ImageFilter.GaussianBlur(0.6)))
    ys, xs = np.nonzero(alpha > 0)
    # fingertip = rightmost ink in the arm band (upper third of the body)
    band = (ys < ys.min() + (ys.max()-ys.min())*0.45)
    tip_i = np.argmax(xs[band])
    tip = (int(xs[band][tip_i]), int(ys[band][tip_i]))
    return spr, tip

BOY, TIP = boy()
BW, BH = BOY.size
CX_CONTACT, CY_CONTACT = int(760*S), int(1480*S)          # where the fingertip presses the plaster
BOY_X = CX_CONTACT - TIP[0]
BOY_Y = CY_CONTACT - TIP[1]

# ---------------- wall + what is behind it ----------------
def wall_layer():
    im = Image.new('RGB', (CW, CH), (243, 236, 223))
    d = ImageDraw.Draw(im)
    # plaster tone variation, flat bands only (no gradient)
    # a light switch, close enough to be in shot
    # edge of a picture frame at the top right
    d.rectangle([int(1180*S), int(240*S), int(1560*S), int(620*S)], fill=(250, 247, 240), outline=(20,20,20), width=8)
    d.rectangle([int(1216*S), int(276*S), int(1524*S), int(584*S)], fill=(214, 228, 232), outline=(20,20,20), width=5)
    return im

def cavity_layer():
    im = Image.new('RGB', (CW, CH), (58, 52, 46))
    d = ImageDraw.Draw(im)
    bh, bw = int(62*S), int(158*S)
    for r in range(0, CH, bh):
        off = (bw//2) if (r//bh) % 2 else 0
        for c in range(-1, CW//bw+2):
            x0 = c*bw + off
            d.rectangle([x0+3, r+3, x0+bw-4, r+bh-4], fill=(176, 146, 118), outline=(70,60,52), width=4)
    # the next room
    d.rectangle([int(760*S), int(1560*S), int(1380*S), int(2300*S)], fill=(232, 226, 214), outline=(20,20,20), width=8)
    d.rectangle([int(780*S), int(2170*S), int(1360*S), int(2206*S)], fill=(212, 204, 190))
    d.rectangle([int(820*S), int(2206*S), int(856*S), int(2288*S)], fill=(212, 204, 190))
    d.rectangle([int(1284*S), int(2206*S), int(1320*S), int(2288*S)], fill=(212, 204, 190))
    d.rectangle([int(880*S), int(1620*S), int(1140*S), int(1820*S)], fill=(196, 210, 218), outline=(20,20,20), width=6)
    d.line([(int(1010*S), int(1620*S)), (int(1010*S), int(1820*S))], fill=(20,20,20), width=5)
    # pipe
    d.rectangle([int(980*S), 0, int(1090*S), CH], fill=(196, 202, 208), outline=(20,20,20), width=7)
    for y in (int(1300*S), int(2000*S)):
        d.rectangle([int(962*S), y, int(1108*S), y+int(36*S)], fill=(176,182,188), outline=(20,20,20), width=6)
    # cables
    for y0 in (int(1180*S), int(1250*S), int(1320*S)):
        pts = [(k*int(120*S), y0 + (int(22*S) if k % 2 else -int(22*S))) for k in range(0, 15)]
        d.line(pts, fill=(24,24,24), width=7, joint='curve')
    return im

WALL = wall_layer(); CAV = cavity_layer()
WA = np.asarray(WALL).astype(np.float32)
CA = np.asarray(CAV).astype(np.float32)

# ---------------- the spread field ----------------
rng = np.random.default_rng(7)
noise = ndi.gaussian_filter(rng.normal(size=(CH, CW)), 55*S)
noise = noise / (np.abs(noise).max() + 1e-9)          # -1..1, smooth
yy, xx = np.mgrid[0:CH, 0:CW]
dd = np.hypot(xx - CX_CONTACT, yy - CY_CONTACT) / (1500.0*S)     # 0..~1.5
GLOW = np.exp(-(dd*6.0)**2).astype(np.float32)

def smoothstep(x): return x*x*(3-2*x)

CONTACT = 30            # frame the fingertip lands on the plaster
R0 = 36                 # frame the reveal begins (the word onset goes here)

def scene_frame(f):
    t = f / (N_FRAMES - 1.0)
    if f <= R0:
        p = 0.0
    else:
        u = (f - R0) / (N_FRAMES - 1.0 - R0)
        p = 1.75 * smoothstep(min(1.0, u * 1.12))      # front progress
    front = p - dd + 0.16 * noise
    M = np.clip(front / 0.34, 0, 1); M = smoothstep(M)
    rim = np.exp(-((front - 0.17) / 0.022)**2) * (1.0 - 0.5*t)
    ramp = min(1.0, max(0.0, (f - CONTACT) / 8.0))
    glow = GLOW * np.exp(-p*2.6) * ramp
    a = (0.88 * M)[..., None]
    out = WA * (1 - a) + CA * a
    out += (np.array([255, 222, 168], np.float32) * glow[..., None]) * 0.22
    out += (np.array([255, 240, 210], np.float32) * rim[..., None]) * 0.30
    out = np.clip(out, 0, 255).astype(np.uint8)
    im = Image.fromarray(out)
    settle = int(round(4 * min(1.0, t * 6)))
    # the hand comes in from the left and lands on the plaster at CONTACT
    if f < CONTACT:
        a = smoothstep(f / float(CONTACT))
        dx = int(round(-150 * (1.0 - a)))
    else:
        dx = 0
    im.paste(BOY, (BOY_X + dx, BOY_Y + settle), BOY)
    # camera: slow push in, centred on the contact point
    w = CW - int(210*S * smoothstep(min(1.0, t)))
    h = int(w * CH / CW)
    x0 = min(max(0, CX_CONTACT - w//2), CW - w)
    y0 = min(max(0, CY_CONTACT - int(h*0.46)), CH - h)
    return im.crop((x0, y0, x0+w, y0+h)).resize((OUT_W, OUT_H), Image.LANCZOS)

if __name__ == '__main__':
    print('boy', BOY.size, 'tip', TIP, 'place', BOY_X, BOY_Y)
    for f in (0, 40, 90, 160, 250, 335):
        scene_frame(f).save('/tmp/s3_%03d.png' % f)
    print('test frames ok')
