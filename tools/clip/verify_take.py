"""Check one original Sony clip. Output JSON lines, exit 1 for a failed check."""
import argparse, collections, json, subprocess, sys
from fractions import Fraction
p=argparse.ArgumentParser()
p.add_argument('clip')
p.add_argument('--seconds',type=float,default=1800)
p.add_argument('--width',type=int,choices=[3840,4992,5088,5376,5760],default=5760)
a=p.parse_args()
def probe(*args):
    return json.loads(subprocess.check_output(['ffprobe','-v','error',*args,'-of','json',a.clip]))
def report(**kw): print(json.dumps(kw),flush=True)
streams=probe('-show_streams')['streams']
v=next(s for s in streams if s['codec_type']=='video')
audio=next(s for s in streams if s['codec_type']=='audio')
meta=next(s for s in streams if s['codec_tag_string']=='rtmd')
dt=Fraction(1001,30000)
pts=sorted(int(x['pts']) for x in probe('-select_streams','v:0','-show_entries','packet=pts')['packets'])
gaps=[i for i in range(1,len(pts)) if (pts[i]-pts[i-1])*Fraction(v['time_base'])!=dt]
length=float(v['duration'])
drift=float(audio['duration'])-length
report(width=v['width'],height=v['height'],rate=v['avg_frame_rate'],codec=v['codec_name'],pixels=v['pix_fmt'],bps=v.get('bit_rate'),seconds=length,audio_minus_video=drift,frames=len(pts),bad_intervals=len(gaps),first_bad=gaps[:10])
ok=(v['width']==a.width and v['height']==a.width*2//3 and length>=a.seconds and not gaps and abs(drift)<=float(dt) and abs(length-len(pts)*float(dt))<0.001)
sizes=probe('-select_streams',str(meta['index']),'-show_entries','packet=size')['packets']
cmd=['ffmpeg','-nostdin','-v','error','-xerror','-i',a.clip]
counts=collections.Counter()
with subprocess.Popen(cmd+['-map','0:'+str(meta['index']),'-c','copy','-f','data','-'],stdout=subprocess.PIPE) as proc:
    for x in sizes:
        data=proc.stdout.read(int(x['size']))
        k=data.find(bytes.fromhex('e5180004'))
        counts[int.from_bytes(data[k+4:k+8],'big') if k>=0 and k+8<=len(data) else 'missing']+=1
    extra=proc.stdout.read()
    if proc.wait() or extra: raise SystemExit('RTMD extraction failed')
report(rtmd_samples=len(sizes),readout_us=dict(counts))
ok &= len(sizes)==len(pts) and 'missing' not in counts
seen=set()
n=0
with subprocess.Popen(cmd+['-map','0:v:0','-vsync','0','-f','framemd5','-'],stdout=subprocess.PIPE) as proc:
    for line in proc.stdout:
        if line.startswith(b'#'): continue
        seen.add(line.split(b',')[-1].strip())
        n+=1
        if n%3000==0: report(decoded=n)
    status=proc.wait()
ok &= status==0 and n==len(pts)==len(seen)
report(decoded=n,duplicates=n-len(seen),decoder_exit=status)
# Flag low motion followed by a jump for review. A static shot can also trigger it.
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
            if quiet>=10 and delta>0.4:
                holds.append((quiet,i))
            quiet=quiet+1 if delta<0.2 else 0
        prev=frame
    if proc.stdout.read() or proc.wait(): raise SystemExit('motion analysis failed')
report(suspected_holds=len(holds),longest_intervals_and_jump_frame=sorted(holds,reverse=True)[:8],
       needs_motion_review=bool(holds),passed=ok and not holds)
ok &= not holds
sys.exit(0 if ok else 1)
