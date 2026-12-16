import numpy as np, glob, json, os, sys, subprocess
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

ORDER = ['2504','2506','2508','2510','2520','2514','2516','2522']
W, H, MARGIN, GROUND = 1080, 1920, 36, 1830
FPS_POSES = 8            # 8 poses per second = 1.00 s per 8-pose loop = 120 steps/min
CONTAINER = 24           # 24 fps container, 3 frames per pose
REPS = 8

paths = []
for p in ORDER:
    g = sorted(glob.glob('/downloads/100027%s*.jpg' % p))
    if not g:
        print('MISSING drawing 100027%s' % p); sys.exit(2)
    paths.append(g[0])
print('order:', ' '.join(os.path.basename(p)[:10] for p in paths))

def holes(white):
    lab, n = ndi.label(white)
    border = set(lab[0,:]) | set(lab[-1,:]) | set(lab[:,0]) | set(lab[:,-1])
    out = []
    for i in range(1, n+1):
        if i in border: continue
        m = lab == i
        a = int(m.sum())
        if a < 400: continue
        ys, xs = np.nonzero(m)
        out.append(dict(area=a, x0=int(xs.min()), x1=int(xs.max()), y0=int(ys.min()), y1=int(ys.max()), mask=m))
    out.sort(key=lambda d: -d['area'])
    return out

def fit_circle(pts):
    x = pts[:,0].astype(float); y = pts[:,1].astype(float)
    keep = np.ones(len(x), bool); cx = cy = r = 0.0
    for it in range(6):
        A = np.c_[x[keep], y[keep], np.ones(keep.sum())]
        rhs = x[keep]**2 + y[keep]**2
        sol, *_ = np.linalg.lstsq(A, rhs, rcond=None)
        a,b,c = sol; cx, cy = a/2, b/2
        r = float(np.sqrt(c + cx*cx + cy*cy))
        res = np.abs(np.hypot(x-cx, y-cy) - r)
        mad = np.median(np.abs(res[keep]-np.median(res[keep]))) + 1e-9
        keep = res < max(2.5*1.4826*mad, 1.0)
        if keep.sum() < 20: break
    return cx, cy, r

def analyse(g, green):
    ink = g < 160
    ys, xs = np.nonzero(ink)
    lowest = int(ys.max()); top = int(ys.min())
    hs = holes(g > 200)
    head = None
    for h in hs:
        if (h['y0']+h['y1'])/2 < top + 0.45*(lowest-top) and h['area'] > 50000:
            head = h; break
    m = head['mask']
    bnd = m & ~ndi.binary_erosion(m, np.ones((3,3)))
    by, bx = np.nonzero(bnd)
    cx, cy, r = fit_circle(np.c_[bx, by])
    shoes = [h for h in hs if h['y0'] > top + 0.75*(lowest-top) and h['area'] > 2500]
    soles = []
    for h in shoes:
        y0, y1, x0, x1 = h['y0'], h['y1'], h['x0'], h['x1']
        sub = ink[max(0,y0-25):min(g.shape[0],y1+26), max(0,x0-25):min(g.shape[1],x1+26)]
        yy = np.nonzero(sub)[0]
        soles.append(dict(cx=(x0+x1)/2, sole=int(max(0,y0-25)+yy.max())))
    soles.sort(key=lambda d: d['cx'])
    gy, gx = np.nonzero(green)
    hem_y = int(gy.max()); sh_y = int(gy.min())
    hemxs = gx[gy >= hem_y-3]
    return dict(ink=ink, x0=int(xs.min()), x1=int(xs.max()), top=top, lowest=lowest,
                head_cx=cx, head_cy=cy, head_r=r, shoes=soles,
                hem_y=hem_y, shoulder_y=sh_y, hip_x=(hemxs.min()+hemxs.max())/2.0,
                shirt_w=int(gx.max()-gx.min()))

M = []
for p in paths:
    g = np.asarray(Image.open(p).convert('L'))
    rgb = np.asarray(Image.open(p).convert('RGB')).astype(np.int16)
    green = (rgb[:,:,1] > rgb[:,:,0]+25) & (rgb[:,:,1] > rgb[:,:,2]+25) & (rgb[:,:,1] > 60)
    a = analyse(g, green); a['file'] = p
    M.append(a)

D = [2*a['head_r'] for a in M]
D0 = float(np.median(D))
print('head diameters:', ' '.join('%.1f' % d for d in D), ' median %.1f' % D0)
print('scale factors :', ' '.join('%.4f' % (D0/d) for d in D))
for a in M: a['s'] = D0/(2*a['head_r'])

L = min((a['x0']-a['head_cx'])*a['s'] for a in M)
R = max((a['x1']-a['head_cx'])*a['s'] for a in M)
T = min((a['top']-a['lowest'])*a['s'] for a in M)
S = min((W-2*MARGIN)/(R-L), (GROUND-MARGIN)/(-T))
X0 = MARGIN + ((W-2*MARGIN)-(R-L)*S)/2 - L*S
Y0 = GROUND
print('global scale %.5f  head centre x %.1f  ground row %d  figure %.0f x %.0f' % (S, X0, Y0, (R-L)*S, (-T)*S))

out = '/tmp/r8b'; os.makedirs(out, exist_ok=True)
frames = []
for i, a in enumerate(M, 1):
    k = a['s']*S
    im = Image.open(a['file']).convert('RGB')
    coeff = (1.0/k, 0, a['head_cx']-X0/k, 0, 1.0/k, a['lowest']-Y0/k)
    fr = im.transform((W,H), Image.AFFINE, coeff, resample=Image.BICUBIC, fillcolor=(255,255,255))
    p = '%s/f%d.png' % (out, i); fr.save(p); frames.append(p)
print('rendered %d frames to %s' % (len(frames), out))

print()
print('fr  lowInk  headD  headCx  headCy  headAbove  shoulderAbove  hemAbove  torsoLen  shoes(h)  hipDx')
res = []
for i, p in enumerate(frames, 1):
    g = np.asarray(Image.open(p).convert('L'))
    rgb = np.asarray(Image.open(p).convert('RGB')).astype(np.int16)
    green = (rgb[:,:,1] > rgb[:,:,0]+25) & (rgb[:,:,1] > rgb[:,:,2]+25) & (rgb[:,:,1] > 60)
    a = analyse(g, green)
    sh_above = a['lowest']-a['shoulder_y']; hem_above = a['lowest']-a['hem_y']
    torso = float(np.hypot(a['hem_y']-a['head_cy'], a['hip_x']-a['head_cx']))
    hs = [(round(s['cx']), a['lowest']-s['sole']) for s in a['shoes']]
    dxs = [round((s['cx']-a['hip_x'])) for s in a['shoes']]
    res.append(dict(i=i, lowest=a['lowest'], D=2*a['head_r'], cx=a['head_cx'], cy=a['head_cy'],
                    headabove=a['lowest']-a['head_cy'], shoulder=sh_above, hem=hem_above,
                    torso=torso, shoes=hs, dx=dxs, ink=int(a['ink'].sum())))
    print('%3d %7d %6.1f %7.1f %7.1f %9.1f %13.1f %9.1f %9.1f  %s  %s' % (
        i, a['lowest'], 2*a['head_r'], a['head_cx'], a['head_cy'], a['lowest']-a['head_cy'],
        sh_above, hem_above, torso, ' '.join('(%d,%d)' % t for t in hs), dxs))

sh = [r['shoulder'] for r in res]
print()
print('shoulder above ground:', ' '.join('%d' % v for v in sh))
print('deltas            :', ' '.join('%+d' % v for v in np.diff(sh+[sh[0]])))
print('pulse peak-to-peak %d px = %.1f%% of figure' % (max(sh)-min(sh), 100*(max(sh)-min(sh))/(GROUND-MARGIN-(GROUND-(-T*S)) if False else 1794)))

masks = [np.asarray(Image.open(p).convert('L')) < 160 for p in frames]
pairs = [int(np.logical_xor(masks[i], masks[(i+1)%8]).sum()) for i in range(8)]
print('adjacent pixel differences:', ' '.join(str(v) for v in pairs))
print('mean of the seven in-cycle steps %.0f, the 8->1 wrap %d' % (np.mean(pairs[:7]), pairs[7]))

# contact sheet
cw, ch, LAB = 520, 924, 46
sheet = Image.new('RGB', (4*cw, 2*(ch+LAB)), (255,255,255))
font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 34)
d = ImageDraw.Draw(sheet)
for i in range(1, 9):
    im = Image.open('%s/f%d.png' % (out, i)).convert('RGB').resize((cw, ch), Image.LANCZOS)
    c = (i-1) % 4; r = (i-1)//4
    sheet.paste(im, (c*cw, r*(ch+LAB)+LAB))
    d.text((c*cw+8, r*(ch+LAB)+6), '%d' % i, fill=(0,0,0), font=font)
    d.rectangle([c*cw, r*(ch+LAB)+LAB, c*cw+cw-1, r*(ch+LAB)+LAB+ch-1], outline=(205,205,205))
sheet.save('/downloads/walk3_contactsheet.png')

# playout: 8 poses per second, 24 fps container -> 3 frames per pose
rep = CONTAINER // FPS_POSES
seq = '%s/p%05d.png' % (out, 0)
os.makedirs(out+'/p', exist_ok=True)
n = 0
ims = [Image.open('%s/f%d.png' % (out, i)).convert('RGB') for i in range(1, 9)]
for cyc in range(REPS):
    for im in ims:
        for k in range(rep):
            im.save('%s/p/%05d.png' % (out, n)); n += 1
print('playout: %d poses/s, %d frames per pose at %d fps, %d frames, %.2f s' % (FPS_POSES, rep, CONTAINER, n, n/float(CONTAINER)))
subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate',str(CONTAINER),'-i','%s/p/%%05d.png' % out,
                '-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-movflags','+faststart',
                '/downloads/walk3_8fps.mp4'], check=True)
print(subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
                      'stream=nb_frames,r_frame_rate,width,height','-of','csv=p=0','/downloads/walk3_8fps.mp4'],
                     capture_output=True, text=True).stdout.strip())
json.dump(dict(D0=D0, S=S, X0=X0, Y0=Y0, res=res, pairs=pairs, order=ORDER), open('/tmp/reg8b.json','w'), indent=1)
