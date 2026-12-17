"""Temporal mean + frame-diff variance of Y for a clip (10-bit codes), saved as .npz."""
import json, subprocess as sp, sys
import numpy as np
W, H = 1920, 1080
def run(clip, out, start=50, end=None):
    v = next(s for s in json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',clip]))['streams'] if s['codec_type']=='video')
    fmt = v['pix_fmt']; eight = fmt == 'yuv420p'
    size = W*H*3//2 if eight else W*H*4
    cmd = ['ffmpeg','-nostdin','-v','error','-i',clip,'-map','0:v:0','-fps_mode','passthrough','-pix_fmt',fmt,'-f','rawvideo','-']
    s = np.zeros((H,W)); q = np.zeros((H,W)); d = np.zeros((H,W)); prev = None; n = 0; i = 0; frames = []
    with sp.Popen(cmd, stdout=sp.PIPE) as p:
        while True:
            raw = p.stdout.read(size)
            if len(raw) < size: break
            y = (np.frombuffer(raw,'u1')[:W*H].astype(np.float64)*4 if eight else np.frombuffer(raw,'<u2')[:W*H].astype(np.float64)).reshape(H,W)
            if i >= start and (end is None or i < end):
                s += y; q += y*y; n += 1
                if prev is not None: d += (y-prev)**2
                prev = y
                if len(frames) < 3: frames.append(y.astype(np.uint16))
            i += 1
    np.savez_compressed(out, mean=s/n, var=q/n-(s/n)**2, dvar=d/(2*(n-1)), n=n, total=i, fmt=fmt, frames=np.array(frames))
    print(clip, fmt, n, 'of', i)
if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2], *(int(x) for x in sys.argv[3:]))
