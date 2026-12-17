"""Compare the same leading dark frames in limited-range 1080p100 AVC clips. Values in the output are normalized to 10-bit codes."""
import json
from pathlib import Path
import subprocess as sp
import sys
import numpy as np


def measure(file, count=40):
    f = str(Path(file).resolve())
    v = json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_streams','-of','json',f]))['streams'][0]
    if (v['width'], v['height'], v['avg_frame_rate'], v.get('color_range')) != (
            1920,1080,'100/1','tv') or v['pix_fmt'] not in ('yuv420p','yuv422p10le'):
        raise ValueError('Expected TV-range HD 100p yuv420p or yuv422p10le')
    eight = v['pix_fmt']=='yuv420p'
    if count is None:
        count=int(v['nb_frames'])
    frame_bytes=1920*1080*3//2 if eight else 1920*1080*4
    sync = ['-fps_mode','passthrough'] if b'-fps_mode' in sp.check_output(
        ['ffmpeg','-hide_banner','-h','full'],stderr=sp.STDOUT) else ['-vsync','0']
    cmd=['ffmpeg','-nostdin','-v','error','-xerror','-i',f,'-map','0:v:0',*sync,
         '-frames:v',str(count),'-pix_fmt',v['pix_fmt'],'-f','rawvideo','-']
    hist=np.zeros(1024,dtype=np.int64)
    total=np.zeros((1080,1920),dtype=np.float64)
    squares=np.zeros_like(total)
    means=[]
    with sp.Popen(cmd,stdout=sp.PIPE) as p:
        for i in range(count):
            raw=p.stdout.read(frame_bytes)
            if len(raw)!=frame_bytes: raise ValueError('Short decode')
            if eight:
                # Multiply limited-range codes by four, without introducing interpolated values.
                y,u,vv=np.split(np.frombuffer(raw,'u1').astype(np.uint16).reshape(-1,1920)*4,[1080,1350])
            else:
                y,u,vv=np.split(np.frombuffer(raw,'<u2').reshape(-1,1920),[1080,1620])
            hist+=np.bincount(y.ravel(),minlength=1024)
            total+=y
            squares+=np.square(y,dtype=np.float64)
            tiles=y.reshape(9,120,16,120).mean(axis=(1,3))
            means.append([y.mean(),u.mean(),vv.mean(),np.ptp(tiles)])
        if p.wait(): raise RuntimeError('Decode failed')
    a=np.array(means)
    h=hist/hist.sum()
    ymean=a[:,0].mean()
    return dict(file=Path(f).name,frames=count,pix_fmt=v["pix_fmt"],mean_y_cb_cr=a[:,:3].mean(axis=0).tolist(),
        frame_y_range=[a[:,0].min(),a[:,0].max()],max_tile_spread=a[:,3].max(),
        p01_p05_p50_p95_p99=np.searchsorted(h.cumsum(),[.01,.05,.5,.95,.99]).tolist(),
        y_sd=np.sqrt(h@((np.arange(1024)-ymean)**2)),
        temporal_rms=np.sqrt((squares/count-(total/count)**2).mean()),
        below64_pct=100*h[:64].sum(),at64_pct=100*h[64],
        spatial_sd_of_average=(total/count).std())


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all',action='store_true',help='Use all frames of a full dark clip')
    parser.add_argument('clips',nargs='+')
    args=parser.parse_args()
    for path in args.clips:
        print(json.dumps(measure(path,None if args.all else 40)))
