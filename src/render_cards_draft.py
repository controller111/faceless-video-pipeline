#!/usr/bin/env python3
"""Initial edit draft: brand cards per SRT cue + voiceover (placeholder visuals)."""
import re, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

NAVY=(15,42,67); GOLD=(233,180,76); OFFWHITE=(247,245,239); EMERALD=(20,154,107)
W,H=1920,1080
FB="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR="/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
if not Path(FR).exists(): FR="/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"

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

def wrap(draw, words, font, maxw):
    lines=[]; cur=[]
    for w in words:
        t=' '.join(cur+[w])
        if draw.textlength(t,font=font)<=maxw: cur.append(t and w or w); cur[-1]=w
        else:
            if cur: lines.append(cur)
            cur=[w]
    if cur: lines.append(cur)
    return lines

def render(text, out, lower_third="THE MINIMUM TRAP"):
    img=Image.new('RGB',(W,H),NAVY); d=ImageDraw.Draw(img)
    f=d.font=ImageFont.truetype(FB,58)
    words=text.split()
    maxw=W-360
    # wrap
    lines=[]; cur=[]
    for wd in words:
        t=' '.join(cur+[wd])
        if d.textlength(t,font=f)<=maxw: cur.append(wd)
        else: lines.append(cur); cur=[wd]
    if cur: lines.append(cur)
    lh=86; total=lh*len(lines)
    y=(H-total)//2-30
    for line in lines:
        lw=sum(d.textlength(wd,font=f)+d.textlength(' ',font=f) for wd in line)-d.textlength(' ',font=f)
        x=(W-lw)//2
        for wd in line:
            col=GOLD if re.search(r'\d',wd) else OFFWHITE
            d.text((x,y),wd,font=f,fill=col)
            x+=d.textlength(wd,font=f)+d.textlength(' ',font=f)
        y+=lh
    # lower third
    if lower_third:
        fl=ImageFont.truetype(FB,30)
        tw=d.textlength(lower_third,font=fl)
        d.rectangle([120,H-140,120+tw+56,H-84],fill=EMERALD)
        d.text((148,H-126),lower_third,font=fl,fill=OFFWHITE)
    img.save(out)

def main(srt, audio, outdir, outmp4):
    out=Path(outdir); out.mkdir(parents=True,exist_ok=True)
    cues=parse_srt(srt)
    print(f"{len(cues)} cues")
    concat=[]
    prev_end=0.0
    prev_png=None
    for i,(s,e,t) in enumerate(cues):
        png=out/f"card_{i:04d}.png"
        render(t,png)
        if prev_png is not None and s - prev_end > 0.08:
            concat.append((prev_png, s - prev_end))  # hold through the gap
        concat.append((png, max(0.4, e - s)))
        prev_end=e; prev_png=png
    # end cards: channel subscribe + disclaimer
    png=out/"card_end1.png"
    render("Subscribe - The Calm Balance",png,lower_third="")
    concat.append((png,3.0))
    png=out/"card_end.png"
    render("Education only, not financial advice.",png,lower_third="")
    concat.append((png,4.0))
    lst=out/"concat.txt"
    with open(lst,'w') as f:
        for p,d in concat:
            f.write(f"file '{p}'\nduration {d:.3f}\n")
        f.write(f"file '{concat[-1][0]}'\n")
    cmd=["ffmpeg","-y","-f","concat","-safe","0","-i",str(lst),"-i",audio,
         "-vf","scale=1280:720,fps=24","-c:v","libx264","-crf","27","-preset","fast",
         "-c:a","aac","-b:a","96k","-shortest",outmp4]
    subprocess.run(cmd,check=True,capture_output=True)
    print("wrote",outmp4)

if __name__=="__main__":
    main(sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4])
