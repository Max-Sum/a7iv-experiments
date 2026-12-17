"""Measure decoded video codes, never rescale limited range or infer RAW levels."""
import json
from pathlib import Path
import subprocess as sp
import sys
import numpy as np


def check(path):
    path = Path(path).resolve()
    v = json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_streams','-of','json',str(path)]))['streams'][0]
    if (v['width'], v['height'], v['avg_frame_rate'], v['pix_fmt'], v.get('color_range')) != (
            1920,1080,'100/1','yuv422p10le','tv'):
        raise ValueError('Expected limited-range HD 100p yuv422p10le')
    cmd = ['ffmpeg','-nostdin','-v','error','-xerror','-i',str(path),'-map','0:v:0',
           '-vf',r'select=not(mod(n\,20))','-fps_mode','passthrough','-c:v','rawvideo',
           '-pix_fmt','yuv422p10le','-f','rawvideo','-']
    if b'-fps_mode' not in sp.check_output(['ffmpeg','-hide_banner','-h','full'],stderr=sp.STDOUT):
        i=cmd.index('-fps_mode')
        cmd[i:i+2]=['-vsync','0']
    frames=[]
    with sp.Popen(cmd,stdout=sp.PIPE) as proc:
        while True:
            data=proc.stdout.read(1920*1080*4)
            if not data: break
            planes=np.frombuffer(data,'<u2').reshape(1080*2,1920)
            y,u,vv=np.split(planes,[1080,1620])
            hist=np.bincount(y.ravel(),minlength=1024)
            blocks=y.reshape(9,120,16,120).mean(axis=(1,3))
            frames.append((hist,float(y.mean()),float(u.mean()),float(vv.mean()),float(np.ptp(blocks))))
        if proc.wait(): raise RuntimeError('decode failed')
    def stats(start,end):
        segment=frames[start:end]
        h=sum(row[0] for row in segment)
        p=h/h.sum()
        values=np.arange(1024)
        mean=float(p@values)
        q=np.searchsorted(p.cumsum(),[.01,.05,.5,.95,.99])
        a=np.array([row[1:] for row in segment])
        print(json.dumps(dict(frame_range=[20*start,20*(end-1)],samples=len(segment),
            y_mean=round(mean,4),y_p01_p05_median_p95_p99=q.tolist(),
            y_sd=round(float(np.sqrt(p@((values-mean)**2))),3),
            pct_below64=round(float(p[:64].sum()*100),2),pct_at64=round(float(p[64]*100),2),
            frame_mean_min_max=[round(float(f(a[:,0])),3) for f in (np.min,np.max)],
            cb_cr_mean=a[:,1:3].mean(axis=0).round(3).tolist(),
            max_tile_spread=round(float(a[:,3].max()),3))))
    print(path.name,v.get('color_transfer'),len(frames),'samples at 5 Hz')
    if not frames: raise ValueError('empty video')
    n=min(5,len(frames))
    windows={0,len(frames)-n}
    # Seek a contiguous dark window, not isolated pixels in a lit scene.
    windows.add(min(range(len(frames)-n+1),key=lambda i:max(x[1] for x in frames[i:i+n])))
    for start in sorted(windows): stats(start,start+n)


if __name__=='__main__':
    for arg in sys.argv[1:]: check(arg)
