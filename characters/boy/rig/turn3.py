import numpy as np, glob, os, subprocess, json
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

def face_region(g):
    lab, n = ndi.label(g > 200)
    border = set(lab[0,:]) | set(lab[-1,:]) | set(lab[:,0]) | set(lab[:,-1])
    best = None
    for i in range(1, n+1):
        if i in border: continue
        m = lab == i; a = int(m.sum())
        if best is None or a > best[0]: best = (a, m)
    return best[1]

def fit_circle(pts):
    x = pts[:,0].astype(float); y = pts[:,1].astype(float)
    keep = np.ones(len(x), bool); cx=cy=r=0.0
    for it in range(8):
        if keep.sum() < 10: break
        A = np.c_[x[keep], y[keep], np.ones(keep.sum())]
        rhs = x[keep]**2 + y[keep]**2
        sol, *_ = np.linalg.lstsq(A, rhs, rcond=None)
        a,b,c = sol; cx, cy = a/2, b/2
        r = float(np.sqrt(c + cx*cx + cy*cy))
        res = np.abs(np.hypot(x-cx, y-cy) - r)
        mad = np.median(np.abs(res[keep]-np.median(res[keep]))) + 1e-9
        keep = res < max(2.0*1.4826*mad, 1.0)
    return cx, cy, r

def cranium(g, frac=0.80):
    m = face_region(g)
    bnd = m & ~ndi.binary_erosion(m, np.ones((3,3)))
    by, bx = np.nonzero(bnd)
    d = np.hypot(bx-bx.mean(), by-by.mean())
    sel = d > frac*d.max()
    return fit_circle(np.c_[bx[sel], by[sel]])

def eyes(g):
    """both eye whites (enclosed, 3000 < area, not the face hole), left one first,
       with the ink ring bbox of each"""
    ink = g < 160
    lab, k = ndi.label(ink, np.ones((3,3)))
    wl, wn = ndi.label(g > 200)
    border = set(wl[0,:]) | set(wl[-1,:]) | set(wl[:,0]) | set(wl[:,-1])
    ws = []
    for i in range(1, wn+1):
        if i in border: continue
        m = wl == i; a = int(m.sum())
        if a > 3000: ws.append((a, i, m))
    ws.sort(reverse=True)
    ws = ws[1:]                      # drop the face hole
    out = []
    for a, i, m in ws[:2]:
        ys, xs = np.nonzero(m)
        ring = ndi.binary_dilation(m, np.ones((3,3)), iterations=3) & ink
        ids, cnt = np.unique(lab[ring], return_counts=True)
        ids = ids[ids > 0]
        if len(ids):
            j = ids[np.argmax([(lab==t).sum() for t in ids])]
            ry, rx = np.nonzero(lab == j)
            rw, rh = int(rx.max()-rx.min()+1), int(ry.max()-ry.min()+1)
            rx0 = int(rx.min())
        else:
            rw = rh = 0; rx0 = 0
        out.append(dict(area=a, x0=int(xs.min()), x1=int(xs.max()), y0=int(ys.min()), y1=int(ys.max()),
                        w=int(xs.max()-xs.min()+1), h=int(ys.max()-ys.min()+1),
                        ring_w=rw, ring_h=rh, ring_x0=rx0))
    out.sort(key=lambda d: d['x0'])
    return out

BODY = ['/tmp/r8b/f%d.png' % i for i in range(1,9)]
HEADS = [('2552', sorted(glob.glob('/downloads/1000272552*.jpg'))[0]),
         ('2548', sorted(glob.glob('/downloads/1000272548*.jpg'))[0]),
         ('2544', sorted(glob.glob('/downloads/1000272544*.jpg'))[0]),
         ('2532', sorted(glob.glob('/downloads/1000272532*.jpg'))[0])]

B = []
for p in BODY:
    g = np.asarray(Image.open(p).convert('L'))
    rgb = np.asarray(Image.open(p).convert('RGB')).astype(np.int16)
    gr = (rgb[:,:,1] > rgb[:,:,0]+25) & (rgb[:,:,1] > rgb[:,:,2]+25) & (rgb[:,:,1] > 60)
    cx, cy, r = cranium(g)
    fw = face_region(g); fys, fxs = np.nonzero(fw)
    B.append((cx, cy, r, int(fys.max()), g))
print('BODY cranium D %s  collar %s' % ([round(2*b[2],1) for b in B], [b[3] for b in B]))

M = []
for tag, f in HEADS:
    g = np.asarray(Image.open(f).convert('L'))
    cx, cy, r = cranium(g)
    e = eyes(g)
    far = e[0] if e else None
    fw = face_region(g)
    fys, fxs = np.nonzero(fw)
    M.append(dict(tag=tag, f=f, cx=cx, cy=cy, D=2*r, far=far,
                  face_w=int(fxs.max()-fxs.min()+1)))
    print('%s cranium D %.1f  face w %d  far eye ring %dx%d at x%d  white %dx%d' %
          (tag, 2*r, M[-1]['face_w'], far['ring_w'], far['ring_h'], far['ring_x0'], far['w'], far['h']))

def composite(pose_idx, head_idx):
    body = Image.open(BODY[pose_idx]).convert('RGB')
    if head_idx < 0:
        return body
    bcx, bcy, br, collar, _ = B[pose_idx]
    arr = np.asarray(body).copy()
    arr[:collar, :] = 255
    # the body's own chin-to-neck stroke runs on past the collar row; its residue is the
    # spur that dangles beside the pasted neck. The neck's front line sits at x<=570 in every
    # pose, so anything right of 572 in the 18 rows under the collar is that stroke.
    arr[collar:collar+19, 573:] = 255
    body2 = Image.fromarray(arr)
    h = M[head_idx]
    src = Image.open(h['f']).convert('RGB')
    sg = np.asarray(src.convert('L'))
    alpha = Image.fromarray(np.clip(255-sg.astype(np.int16), 0, 255).astype(np.uint8))
    layer = src.convert('RGBA'); layer.putalpha(alpha)
    s_ = br/h['D']*2*br/(h['D']) if False else br/(h['D']/2)
    fw = face_region(sg); fys, _ = np.nonzero(fw)
    jaw = int(fys.max())
    f_y = jaw - (collar-1)/s_
    coeff = (1.0/s_, 0, h['cx'] - bcx/s_, 0, 1.0/s_, f_y)
    lay = layer.transform((1080,1920), Image.AFFINE, coeff, resample=Image.BICUBIC, fillcolor=(0,0,0,0))
    # cover the drawing's own chin-to-neck stroke: it dangles beside the neck once the head is
    # pasted on a body. Erase the head layer's ink to the right of the chin below the jaw line.
    la = np.asarray(lay).copy()
    a_ink = la[:,:,3] > 0
    rows = np.nonzero(a_ink.any(1))[0]
    jaw_row = int(rows.max())
    band = a_ink[max(0,jaw_row-2):jaw_row+1, :]
    chin_x = int(np.nonzero(band.any(0))[0].min())
    cut = a_ink.copy(); cut[:jaw_row-12, :] = False; cut[:, :chin_x+4] = False
    la[ndi.binary_dilation(cut, np.ones((3,3)), iterations=2)] = [0,0,0,0]
    lay = Image.fromarray(la)
    out = body2.convert('RGBA'); out.alpha_composite(lay)
    return out.convert('RGB')

SCHED = [0,1,3,4,3,1,0]        # 0 = body's own head, 1 = 2552, 3 = 2544, 4 = 2532 (2548 dropped)
FRAMES_PER_STEP = 3
os.makedirs('/tmp/turn5', exist_ok=True)
for f in glob.glob('/tmp/turn5/*.png'): os.remove(f)
n = 0
for k, hi in enumerate(SCHED):
    fr = composite(k % 8, hi-1)
    for j in range(FRAMES_PER_STEP):
        fr.save('/tmp/turn5/%05d.png' % n); n += 1
subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate','24','-i','/tmp/turn5/%05d.png',
                '-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-movflags','+faststart',
                '/downloads/walk5_turn.mp4'], check=True)
print('walk5_turn.mp4 %d frames %.3f s' % (n, n/24.0))
