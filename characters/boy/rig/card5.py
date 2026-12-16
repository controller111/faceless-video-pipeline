import numpy as np, glob, os, json, math
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

def facehole(g):
    lab, n = ndi.label(g > 200)
    border = set(lab[0,:]) | set(lab[-1,:]) | set(lab[:,0]) | set(lab[:,-1])
    best = None
    for i in range(1, n+1):
        if i in border: continue
        a = int((lab == i).sum())
        if best is None or a > best[0]: best = (a, i)
    ys, xs = np.nonzero(lab == best[1])
    return int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())

def measures(f):
    im = Image.open(f).convert('RGB')
    g = np.asarray(im.convert('L'))
    rgb = np.asarray(im).astype(np.int16)
    green = (rgb[:,:,1] > rgb[:,:,0]+25) & (rgb[:,:,1] > rgb[:,:,2]+25) & (rgb[:,:,1] > 60)
    ys, xs = np.nonzero(g < 160)
    x0, x1, y0, y1 = facehole(g)
    return dict(kind='body' if green.sum() > 3000 else 'head',
                fw=x1-x0+1, fh=y1-y0+1, lowest=int(ys.max()), cx=(x0+x1)/2.0)

SET20 = [('2358','shocked, arms up'),('2360','idle, standing'),('2362','talking'),('2364','thinking'),
         ('2366','bending over'),('2368','jumping'),('2370','running, side view'),('2372','running, front view'),
         ('2374','waving'),('2376','pointing right'),('2378','thumbs up'),('2380','shrug'),
         ('2384','angry'),('2386','walking, front view'),('2388','clapping'),('2390','sitting cross-legged'),
         ('2392','sad'),('2394','sleeping'),('2396','phone call')]
WALK = [('2504','contact'),('2506','down'),('2508','lift'),('2520','passing'),
        ('2510','contact, other foot'),('2522','down, other foot'),('2514','lift, other foot'),
        ('2516','contact, second step')]
HEADS = [('2542','head, near profile'),('2544','head, three quarter'),('2532','head, front')]

FACES = [('2423','deadpan - BASE STATE'),('2425','talking, small open mouth'),('2427','neutral, looking left'),
         ('2429','mouth open, oh'),('2431','big grin'),('2433','worried'),('2435','big smile'),
         ('2437','half-lidded, sleepy'),('2441','smiling'),('2442','looking right, mouth open'),
         ('2443','eyes closed, content')]

PANEL_W, PANEL_H, LAB = 620, 860, 80
TARGET, GROUND, CHIN = 216.0, 800, 500
COLS, GAP, H = 4, 18, 210

allp = []
for grp, items in (('A. STANDARD POSES - old design, front view', SET20),
                   ('B. WALK CYCLE - new design, side view, phase order', WALK),
                   ('C. HEAD TURN - new design, head only, chin line marked', HEADS),
                   ('D. FACE CHARTS - one body, eleven faces, 2423 is the deadpan base state', FACES)):
    for num, label in items:
        f = sorted(glob.glob('/downloads/100027%s*.jpg' % num))[0]
        allp.append(dict(grp=grp, num=num, label=label, path=f, file=os.path.basename(f), m=measures(f)))

ratio = sorted(p['m']['fw']/p['m']['fh'] for p in allp if p['m']['fw']/p['m']['fh'] > 0.85 and p['grp'][0] != 'D')
MED = ratio[len(ratio)//2]
for p in allp:
    m = p['m']; r = m['fw']/m['fh']
    if r < 0.85:
        m['norm'] = m['fh']*MED; m['note'] = 'turned face: normalised on face height'
    else:
        m['norm'] = m['fw']; m['note'] = ''
    p['s'] = TARGET/m['norm']

rows, cur = [], []
for p in allp:
    if cur and cur[-1]['grp'] != p['grp']:
        rows.append(cur); cur = []
    cur.append(p)
    if len(cur) == COLS:
        rows.append(cur); cur = []
if cur: rows.append(cur)

sheet_w = COLS*PANEL_W + (COLS+1)*GAP
sheet_h = H + sum((PANEL_H+LAB+LAB+GAP) for r in rows)
sheet = Image.new('RGB', (sheet_w, sheet_h), (246,246,246))
fb = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 34)
f1 = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 20)
f2 = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 17)
d = ImageDraw.Draw(sheet)
d.text((GAP, 14), 'BOY - MASTER POSE CARD', fill=(0,0,0), font=fb)
d.text((GAP, 62), 'Head width on every panel: %d px. Head width is measured across the face inside the head outline, hair excluded.' % int(TARGET), fill=(20,20,20), font=f2)
d.text((GAP, 86), 'Scale under each panel = %d divided by that drawing\'s measured head width. Panel %d x %d. Ground line green at y=%d.' % (int(TARGET), PANEL_W, PANEL_H, GROUND), fill=(20,20,20), font=f2)
d.text((GAP, 110), 'Group C sits with the chin on the dashed line at y=%d, which is where the body\'s collar row falls. One panel, 2370, has the head turned: its face is foreshortened in width, so it is normalised on face height instead.' % CHIN, fill=(20,20,20), font=f2)
d.text((GAP, 134), 'Groups A and D are old design; B and C are new design. No superseded or duplicate drawing appears on this card. The laughing drawing is withdrawn and is not shown.', fill=(20,20,20), font=f2)

y = H
prevgrp = None
for row in rows:
    x = GAP
    if row[0]['grp'] != prevgrp:
        d.text((x, y-28), row[0]['grp'], fill=(0,90,0), font=f1)
    prevgrp = row[0]['grp']
    for p in row:
        im = Image.open(p['path']).convert('RGB')
        m = p['m']; s = p['s']
        ty = (GROUND - m['lowest']*s) if m['kind'] == 'body' else (CHIN - m['lowest']*s)
        tx = PANEL_W/2.0 - m['cx']*s
        new = im.resize((max(1,int(im.width*s)), max(1,int(im.height*s))), Image.LANCZOS)
        cell = Image.new('RGB', (PANEL_W, PANEL_H), (255,255,255))
        cell.paste(new, (int(round(tx)), int(round(ty))))
        sheet.paste(cell, (x, y))
        d.rectangle([x, y, x+PANEL_W-1, y+PANEL_H-1], outline=(175,175,175))
        if m['kind'] == 'body':
            d.line([(x, y+GROUND), (x+PANEL_W-1, y+GROUND)], fill=(0,150,0), width=2)
        else:
            for xx in range(x, x+PANEL_W-1, 14):
                d.line([(xx, y+CHIN), (xx+7, y+CHIN)], fill=(200,60,60), width=2)
            d.text((x+6, y+CHIN+4), 'chin / collar row', fill=(200,60,60), font=f2)
        d.text((x+5, y+PANEL_H+4), '%s  (%s)' % (p['label'], p['num']), fill=(0,0,0), font=f1)
        if m['note']:
            cap = 'face height %d px  ->  %d px    scale x%.3f' % (m['fh'], int(TARGET), s)
        else:
            cap = 'head width %d px  ->  %d px    scale x%.3f' % (m['fw'], int(TARGET), s)
        d.text((x+5, y+PANEL_H+28), cap, fill=(45,45,45), font=f2)
        d.text((x+5, y+PANEL_H+50), p['file'][:33], fill=(130,130,130), font=f2)
        x += PANEL_W + GAP
    y += PANEL_H + LAB + GAP + 46

sheet.save('/downloads/boy_master_pose_card.png')
print('card', sheet.size, 'panels', len(allp), 'MED %.3f' % MED)
for p in allp:
    print('%s %s %-26s w %3d h %3d norm %5.1f scale %.3f %s' % (p['grp'][0], p['num'], p['label'], p['m']['fw'], p['m']['fh'], p['m']['norm'], p['s'], p['m']['note']))
json.dump([dict(num=p['num'], label=p['label'], file=p['file'], grp=p['grp'][0], fw=p['m']['fw'], fh=p['m']['fh'], norm=round(p['m']['norm'],1), scale=round(p['s'],4)) for p in allp], open('/tmp/card3.json','w'), indent=1)
