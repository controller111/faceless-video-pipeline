import subprocess, numpy as np, scene3

N = scene3.N_FRAMES
cmd = ['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24',
       '-s','%dx%d'%(scene3.OUT_W, scene3.OUT_H),'-r','24','-i','-',
       '-c:v','libx264','-pix_fmt','yuv420p','-crf','19','-movflags','+faststart',
       '/downloads/boy-wall-translucent.mp4']
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
for i in range(N):
    fr = scene3.scene_frame(i)
    p.stdin.write(fr.tobytes())
p.stdin.close(); p.wait()
print('rendered', N, 'frames', N/24.0, 's')
