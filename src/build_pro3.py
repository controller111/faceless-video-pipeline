#!/usr/bin/env python3
"""Video 1 v2 build - Muse fix list applied, 3-5s shot cadence.

Usage:
  python3 build_pro3.py chips            -> render chip + endcard PNGs
  python3 build_pro3.py plan             -> print shot/chunk plan
  python3 build_pro3.py chunk K          -> encode final chunk K
  python3 build_pro3.py final            -> concat chunks -> pro-v2 1080p
  python3 build_pro3.py send A B         -> 720p send copy part A of B
  python3 build_pro3.py sendfinal        -> concat 720p parts
"""
import re, subprocess, sys, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

NAVY=(15,42,67); GOLD=(233,180,76); OFFWHITE=(247,245,239); EMERALD=(20,154,107)
W,H=1920,1080
FBD="/usr/share/fonts/truetype/noto/"
FB=FBD+"NotoSans-Bold.ttf"
FR=FBD+"NotoSans-Regular.ttf"
if not Path(FB).exists(): FB="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
if not Path(FR).exists(): FR="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FOOT=Path("/home/sandbox/pipeline/faceless-video-pipeline/footage/video1")
SRT="/downloads/video1/video1-subtitles-slow.srt"
AUDIO="/downloads/video1/video1-voiceover-slow.mp3"
OUTD=Path("/downloads/video1/pro3"); OUTD.mkdir(parents=True,exist_ok=True)
import os
MUSIC=Path(os.environ.get("MUSIC_FILE","/home/sandbox/pipeline/faceless-video-pipeline/assets/music.mp3"))
MUSIC_VOL=float(os.environ.get("MUSIC_VOL","0.06"))   # -24 dB under the voice (Muse: 10-15% / about -25 dB)
MUSIC_FADE_IN=1.5; MUSIC_FADE_OUT=2.0
CHANNEL_NAME="The Calm Balance"   # PENDING user confirmation (Muse item 12)
DISCLAIMER="Education only \u2014 not financial advice"

# ---- per-channel config (channels/<slug>.json); everything below can be overridden per channel
_cands=[Path(__file__).resolve().parents[1], Path("/home/sandbox/pipeline/faceless-video-pipeline")]
REPO=next((c for c in _cands if (c/"channels").exists()), _cands[0])
CH_CONF_PATH=os.environ.get("CHANNEL_CONFIG","")
CH_CONF={}
if CH_CONF_PATH:
    cp=Path(CH_CONF_PATH)
    if not cp.is_absolute(): cp=REPO/cp
    if cp.exists():
        CH_CONF=json.loads(cp.read_text(encoding='utf-8'))
        CHANNEL_NAME=CH_CONF.get("channel_name",CHANNEL_NAME)
        DISCLAIMER=CH_CONF.get("disclaimer",DISCLAIMER)
        _m=CH_CONF.get("music") or {}
        if _m:
            MUSIC=(REPO/_m["file"]) if _m.get("file") else MUSIC
            MUSIC_VOL=float(_m.get("volume",MUSIC_VOL))
            MUSIC_FADE_IN=float(_m.get("fade_in_seconds",MUSIC_FADE_IN))
            MUSIC_FADE_OUT=float(_m.get("fade_out_seconds",MUSIC_FADE_OUT))
        _b=CH_CONF.get("brand") or {}
        def _hex(v,d):
            v=(v or "").lstrip("#")
            return tuple(int(v[i:i+2],16) for i in (0,2,4)) if len(v)==6 else d
        NAVY=_hex(_b.get("navy"),NAVY); GOLD=_hex(_b.get("gold"),GOLD)
        EMERALD=_hex(_b.get("emerald"),EMERALD); OFFWHITE=_hex(_b.get("offwhite"),OFFWHITE)
        if CH_CONF.get("footage_dir"): FOOT=REPO/CH_CONF["footage_dir"]
        _sh=CH_CONF.get("shot_seconds") or {}
        if _sh.get("target"): SHOT_TARGET=float(_sh["target"])

def parse_srt(p):
    cues=[]
    for block in Path(p).read_text(encoding='utf-8').strip().split('\n\n'):
        lines=block.strip().split('\n')
        if len(lines)<3: continue
        m=re.match(r'(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)', lines[1])
        s=int(m.group(1))*3600+int(m.group(2))*60+int(m.group(3))+int(m.group(4))/1000
        e=int(m.group(5))*3600+int(m.group(6))*60+int(m.group(7))+int(m.group(8))/1000
        cues.append((s,e,' '.join(lines[2:])))
    return cues

cues=parse_srt(SRT)
AUDIO_DUR=cues[-1][1]+0.4

# ---------------------------------------------------------------- shot plan
# pools: first id is the beat's anchor clip, others are same-theme alternates
SEG=[
 (0.0,12.3,['6962835','11099870','7535111']),
 (12.3,24.4,['6683944','5981289']),
 (24.4,31.7,['8830512','6962707']),
 (31.7,39.7,['6994837','7535106']),
 (39.7,52.9,['6994764','7535111']),          # was 4873111 (Mastercard logo) - replaced
 (52.9,63.0,['7535111','6994764']),
 (63.0,73.8,['6700014','6962707']),
 (73.8,85.4,['6266432','5981351']),
 (85.4,98.0,['6962707','5466768']),
 (98.0,108.2,['7710780','5981350']),
 (108.2,119.4,['5981347','5981289']),
 (119.4,128.5,['9057678','9057559']),        # was 19798315 (2024 calendar) - replaced
 (128.5,137.5,['9057559','9057678']),
 (137.5,147.1,['9057678','9057559']),
 (147.1,157.2,['7844938','6700014']),
 (157.2,171.2,['5981723','5981289']),
 (171.2,183.6,['6962703','6683944']),
 (183.6,197.7,['5981352','5981351']),
 (197.7,212.4,['7710825','11272053']),
 (212.4,224.5,['11099870','11272053']),
 (224.5,242.2,['5981351','5981350']),
 (242.2,257.2,['5466768','6962707']),
 (257.2,267.4,['5981350','5981352']),
 (267.4,284.1,['7535106','6994764']),
 (284.1,297.0,['6994764','6994837']),
 (297.0,314.9,['11272053','11099870']),
 (314.9,327.0,['37339306','7710825']),
 (327.0,344.5,['7710820','7009513']),
 (344.5,357.0,['7009513','7009524']),
 (357.0,AUDIO_DUR,['31602655','7710820']),
]

SHOT_TARGET=4.2

def clip_dur(cid):
    p=FOOT/f"pexels-{cid}.mp4"
    d=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(p)],
                     capture_output=True,text=True).stdout.strip()
    return float(d) if d else 10.0

DURS={}
def build_shots():
    shots=[]; seen={}
    for (s,e,pool) in SEG:
        dur=e-s
        n=max(1,int(round(dur/SHOT_TARGET)))
        step=dur/n
        for k in range(n):
            cid=pool[k%len(pool)]
            if cid not in DURS: DURS[cid]=clip_dur(cid)
            cd=DURS[cid]
            occ=seen.get(cid,0); seen[cid]=occ+1
            t0=s+k*step; t1=s+(k+1)*step
            need=t1-t0
            maxin=max(0.0,cd-need-0.3)
            ip=(0.3+occ*2.9)
            if maxin>0: ip=ip%maxin
            else: ip=0.0
            shots.append((round(t0,3),round(t1,3),cid,round(ip,3)))
    return shots

SHOTS=build_shots()

# ---------------------------------------------------------------- on-screen chips
CHIPS=[
 (0.6,4.8,"$8,000","the credit card balance"),
 (15.3,19.2,"$22,887","what $8,000 really costs"),
 (24.4,28.3,"Balance: $8,000","a real statement"),
 (28.7,31.7,"APR: 24%","the interest rate"),
 (31.8,36.0,"Minimum due: $240","sounds manageable"),
 (49.4,55.4,"$240","your payment"),
 (55.6,59.5,"$160 interest","two percent of $8,000"),
 (59.7,66.2,"$160 to the bank","out of your $240"),
 (70.1,73.4,"$80 to your debt","only this part counts"),
 (73.8,85.3,"67% / 33%","interest / debt of every payment"),
 (92.1,95.7,"$80 a month","on an $8,000 debt"),
 (98.1,102.8,"Paid in year 1: $2,727","twelve months of minimums"),
 (103.2,107.0,"Balance left: $7,091","after twelve months"),
 (109.8,116.2,"$909 principal\n$1,818 interest","where your $2,727 went"),
 (131.9,135.3,"$7,091","still in debt after a year"),
 (143.9,147.2,"23.4 years","of minimum payments"),
 (147.2,151.1,"$14,887","interest alone"),
 (155.5,158.8,"$22,887","total paid for $8,000"),
 (161.9,165.3,"23.4 years","a child grows up"),
 (187.1,193.9,"$300 fixed","every month, no matter what"),
 (198.1,202.0,"$60 more","than the first minimum"),
 (212.4,216.5,"39 months (3.2 years)","debt-free"),
 (216.9,220.3,"$3,547 interest","on the fixed plan"),
 (220.5,224.1,"$11,547 total","vs $22,887 at minimums"),
 (224.5,228.7,"$22,887 vs $11,547","same card, same balance"),
 (232.2,237.0,"Save $11,340","in interest"),
 (237.1,241.8,"Save 20 years","of your life"),
 (245.3,248.6,"$6,122","balance after year 1 at $300"),
 (257.8,261.2,"$200","if $300 is too much"),
 (264.3,270.6,"82 months (6.8 years)","$8,255 interest"),
 (271.0,276.4,"Save $6,632","vs paying minimums"),
 (276.5,280.0,"$400 \u2192 26 months","only $2,319 interest"),
 (292.6,296.2,"1. Stop the card","new charges restart the trap"),
 (302.6,306.4,"2. Fixed autopay","$300, or what you can hold"),
 (320.3,323.5,"3. Watch it fall","check the statement monthly"),
 (332.8,336.1,"$22,887","at minimums"),
 (339.5,342.9,"$11,547","at $300 fixed"),
 (349.7,355.4,"Next: $1,000 emergency fund","the first money you save"),
]

def fit(d,text,font_path,start,min_size,box_w):
    size=start
    while size>min_size:
        f=ImageFont.truetype(font_path,size)
        if d.textlength(text,font=f)<=box_w: return f
        size-=2
    return ImageFont.truetype(font_path,min_size)

def chip_png(big,label,out):
    img=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(img)
    box_w=W-360
    lines=big.split("\n")
    size=104 if len(lines)==1 else 84
    fonts=[fit(d,ln,FB,size,48,box_w) for ln in lines]
    fl=fit(d,label,FR,46,28,box_w)
    lh=max(f.size for f in fonts)
    bw=max(d.textlength(ln,font=f) for ln,f in zip(lines,fonts))
    lw=d.textlength(label,font=fl)
    pad=64; gap=26
    ch=int(pad*2+ lh*len(lines)+gap+fl.size)
    cw=int(max(bw,lw)+pad*2)
    x0=(W-cw)//2; y0=110
    d.rounded_rectangle([x0,y0,x0+cw,y0+ch],radius=30,fill=NAVY+(236,))
    d.rectangle([x0,y0+ch-10,x0+cw,y0+ch],fill=GOLD+(255,))
    y=y0+pad
    for ln,f in zip(lines,fonts):
        d.text(((W-d.textlength(ln,font=f))//2,y),ln,font=f,fill=GOLD)
        y+=lh
    y+=gap
    d.text(((W-lw)//2,y),label,font=fl,fill=OFFWHITE)
    img.save(out)

def endcard_png(out):
    img=Image.new('RGB',(W,H),NAVY); d=ImageDraw.Draw(img)
    fb=ImageFont.truetype(FB,104); fm=ImageFont.truetype(FB,54)
    fn=ImageFont.truetype(FB,48); fs=ImageFont.truetype(FR,40); fx=ImageFont.truetype(FR,32)
    def center(t,f,y,fill):
        d.text(((W-d.textlength(t,font=f))//2,y),t,font=f,fill=fill)
    center("Subscribe",fb,250,GOLD)
    center(CHANNEL_NAME,fm,400,OFFWHITE)
    d.rectangle([(W-620)//2,500,(W+620)//2,508],fill=EMERALD)
    center("Next: your $1,000 emergency fund",fn,560,GOLD)
    center(DISCLAIMER,fs,680,OFFWHITE)
    center("Example: $8,000 at 24% APR. Your card's terms may differ.",fx,750,(190,196,204))
    img.save(out)

def run(cmd):
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode!=0:
        print("FAIL:",r.stderr[-3000:]); sys.exit(1)

def dur_of(p):
    d=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(p)],
                     capture_output=True,text=True).stdout.strip()
    return float(d) if d else -1

# ---------------------------------------------------------------- chunk plan
EC_START=AUDIO_DUR-7.0

def build_chunks():
    chunks=[]; cur=[]
    for i,(t0,t1,cid,ip) in enumerate(SHOTS):
        cur.append(i)
        b=t1
        span=cur[-1] is not None and (SHOTS[cur[-1]][1]-SHOTS[cur[0]][0])
        straddle=any(cs < b-1e-6 and ce > b+1e-6 for (cs,ce,_,_) in CHIPS)
        if span>=40 and not straddle and i < len(SHOTS)-1:
            chunks.append(cur); cur=[]
    if cur: chunks.append(cur)
    return chunks

CHUNKS=build_chunks()

def srt_chunk(t0,t1,out):
    lines=[]; n=1
    def fmt(x):
        x=max(0.0,x); h=int(x//3600); m=int((x%3600)//60); s=x%60
        return f"{h:02d}:{m:02d}:{s:06.3f}".replace('.',',')
    for (s,e,t) in cues:
        if e<=t0 or s>=t1: continue
        lines.append(f"{n}\n{fmt(s-t0)} --> {fmt(min(e,t1)-t0)}\n{t}\n"); n+=1
    Path(out).write_text('\n'.join(lines),encoding='utf-8')

def cmd_chips():
    for i,(s,e,b,l) in enumerate(CHIPS):
        chip_png(b,l,OUTD/f"chip_{i:02d}.png")
    endcard_png(OUTD/"endcard.png")
    print("chips",len(CHIPS),"endcard ok")

def cmd_plan():
    print("channel",CHANNEL_NAME,"| config",CH_CONF_PATH or "(defaults)","| music",MUSIC,"exists",MUSIC.exists())
    print("audio",round(AUDIO_DUR,2),"shots",len(SHOTS),"chunks",len(CHUNKS))
    for k,ch in enumerate(CHUNKS):
        t0=SHOTS[ch[0]][0]; t1=SHOTS[ch[-1]][1]
        print(f"chunk {k}: shots {ch[0]}-{ch[-1]} ({len(ch)}) {t0:.2f}-{t1:.2f} dur {t1-t0:.2f}")
    print("endcard starts", round(EC_START,2))

def cmd_chunk(k):
    ch=CHUNKS[k]
    T0=SHOTS[ch[0]][0]; T1=SHOTS[ch[-1]][1]
    cmd=['ffmpeg','-y']; n=0
    for i in ch:
        t0,t1,cid,ip=SHOTS[i]
        cmd+=['-ss',f'{ip:.3f}','-t',f'{t1-t0+0.5:.3f}','-i',str(FOOT/f"pexels-{cid}.mp4")]; n+=1
    cmd+=['-ss',f'{T0:.3f}','-t',f'{T1-T0+0.05:.3f}','-i',AUDIO]; aidx=n; n+=1
    inside=[(i,s,e) for i,(s,e,b,l) in enumerate(CHIPS) if s>=T0-1e-6 and e<=T1+1e-6]
    chip_idx=[]
    for (i,s,e) in inside:
        cmd+=['-loop','1','-t',f'{e-s+0.2:.3f}','-i',str(OUTD/f"chip_{i:02d}.png")]; chip_idx.append(n); n+=1
    has_ec = T1>=AUDIO_DUR-0.01
    ec_idx=None
    if has_ec:
        cmd+=['-loop','1','-t',f'{T1-EC_START+0.6:.3f}','-i',str(OUTD/"endcard.png")]; ec_idx=n; n+=1
    music_idx=None
    if MUSIC.exists():
        cmd+=['-stream_loop','-1','-ss',f'{T0:.3f}','-t',f'{T1-T0+0.05:.3f}','-i',str(MUSIC)]
        music_idx=n; n+=1
    fc=[]
    for j,i in enumerate(ch):
        fc.append(f'[{j}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},'
                  f'fps=30,setsar=1,format=yuv420p,trim=duration={SHOTS[i][1]-SHOTS[i][0]:.3f},setpts=PTS-STARTPTS[s{j}]')
    fc.append(''.join(f'[s{j}]' for j in range(len(ch)))+f'concat=n={len(ch)}:v=1:a=0[base]')
    last='base'
    for j,(i,s,e) in enumerate(inside):
        inp=chip_idx[j]; d=e-s
        fc.append(f'[{inp}:v]format=rgba,fade=t=in:st=0:d=0.35:alpha=1,'
                  f'fade=t=out:st={d-0.35:.3f}:d=0.35:alpha=1,setpts=PTS+{s-T0:.3f}/TB[ov{j}]')
        fc.append(f'[{last}][ov{j}]overlay=0:0:eof_action=pass[b{j}]'); last=f'b{j}'
    if has_ec:
        fc.append(f'[{ec_idx}:v]format=rgba,fade=t=in:st=0:d=0.7:alpha=1,setpts=PTS+{EC_START-T0:.3f}/TB[ec]')
        fc.append(f'[{last}][ec]overlay=0:0:eof_action=pass[bec]'); last='bec'
    csrt=OUTD/f"chunk_{k}.srt"; srt_chunk(T0,T1,csrt)
    style=("FontName=Noto Sans,FontSize=16,PrimaryColour=&H00FFFFFF,OutlineColour=&H00432A0F,"
           "BackColour=&H80000000,BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV=44")
    fc.append(f"[{last}]subtitles={csrt}:force_style='{style}',format=yuv420p[vout]")
    d_total=T1-T0
    if music_idx is None:
        amap=f'{aidx}:a'
    else:
        mf=[f'[{music_idx}:a]volume={MUSIC_VOL}']
        if k==0: mf.append(f'afade=t=in:st=0:d={MUSIC_FADE_IN}')
        if has_ec: mf.append(f'afade=t=out:st={max(0.0,d_total-MUSIC_FADE_OUT):.3f}:d={MUSIC_FADE_OUT}')
        mf.append('asetpts=PTS-STARTPTS[mus]')
        fc.append(','.join(mf))
        fc.append(f'[{aidx}:a][mus]amix=inputs=2:normalize=0:duration=first[aout]')
        amap='[aout]'
    cmd+=['-filter_complex',';'.join(fc),'-map','[vout]','-map',amap,
          '-c:v','libx264','-preset','veryfast','-crf','20','-c:a','aac','-b:a','160k',
          '-movflags','+faststart',str(OUTD/f'chunk_{k}.mp4')]
    run(cmd); print('chunk',k,'done',round(dur_of(OUTD/f'chunk_{k}.mp4'),2),'music',MUSIC.exists(),flush=True)

def cmd_final():
    lst=OUTD/"fconcat.txt"
    lst.write_text(''.join(f"file '{OUTD}/chunk_{k}.mp4'\n" for k in range(len(CHUNKS))))
    out=OUTD/'video1-v2-1080p.mp4'
    run(['ffmpeg','-y','-f','concat','-safe','0','-i',str(lst),'-c','copy','-movflags','+faststart',str(out)])
    print('final dur',dur_of(out),out)

def cmd_send(a,b):
    total=dur_of(OUTD/'video1-v2-1080p.mp4')
    part=total/b; t0=a*part; t1=min(total,(a+1)*part)
    run(['ffmpeg','-y','-ss',f'{t0:.3f}','-t',f'{t1-t0+0.1:.3f}','-i',str(OUTD/'video1-v2-1080p.mp4'),
         '-vf','scale=1280:720:flags=lanczos','-c:v','libx264','-preset','veryfast','-crf','27',
         '-c:a','aac','-b:a','128k','-movflags','+faststart',str(OUTD/f'send_{a}.mp4')])
    print('send part',a,round(dur_of(OUTD/f'send_{a}.mp4'),2))

def cmd_sendfinal():
    b=3
    lst=OUTD/"sconcat.txt"
    lst.write_text(''.join(f"file '{OUTD}/send_{a}.mp4'\n" for a in range(b)))
    out=OUTD/'video1-v2-send.mp4'
    run(['ffmpeg','-y','-f','concat','-safe','0','-i',str(lst),'-c','copy','-movflags','+faststart',str(out)])
    print('send dur',dur_of(out),out)

if __name__=='__main__':
    m=sys.argv[1]
    if m=='chips': cmd_chips()
    elif m=='plan': cmd_plan()
    elif m=='chunk': cmd_chunk(int(sys.argv[2]))
    elif m=='final': cmd_final()
    elif m=='send': cmd_send(int(sys.argv[2]),3)
    elif m=='sendfinal': cmd_sendfinal()
