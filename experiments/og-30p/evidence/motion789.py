import sys,subprocess
cmd=['ffmpeg','-nostdin','-v','error','-xerror','-threads','10','-i',sys.argv[1]]
n=25320
deltas=[]
import numpy as np
prev=None
quiet=0
holds=[]
vf='scale=384:256:flags=area,format=gray'
with subprocess.Popen(cmd+['-map','0:v:0','-vsync','0','-vf',vf,'-f','rawvideo','-'],stdout=subprocess.PIPE) as proc:
    for i in range(n):
        buf=proc.stdout.read(384*256)
        if len(buf)!=384*256: raise SystemExit('short motion analysis read')
        frame=np.frombuffer(buf,np.uint8).astype(np.int16)
        if prev is not None:
            delta=float(np.abs(frame-prev).mean())
            deltas.append(delta)
            if i%3000==0: print(i, len(holds),flush=True)
            if quiet>=10 and delta>0.4:
                holds.append((quiet,i))
            quiet=quiet+1 if delta<0.2 else 0
        prev=frame
    if proc.stdout.read() or proc.wait(): raise SystemExit('motion analysis failed')

np.save(sys.argv[2],deltas)
print('holds',len(holds),sorted(holds,reverse=True)[:15],'percentiles',np.percentile(deltas,[0,1,10,50,90,99,100]),'tail',quiet)
