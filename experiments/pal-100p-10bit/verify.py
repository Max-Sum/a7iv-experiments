"""Validate the video stream and presentation cadence of an original HD100 clip."""
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

def verify(path):
    clip = str(Path(path).resolve())
    def probe(*opts):
        return json.loads(subprocess.check_output(
            ['ffprobe','-v','error','-of','json',*opts,clip]))
    streams = probe('-show_streams')['streams']
    v = next(s for s in streams if s['codec_type']=='video')
    audio = next((s for s in streams if s['codec_type']=='audio'),None)
    pts = sorted(int(packet['pts']) for packet in probe(
        '-select_streams','v:0','-show_entries','packet=pts')['packets'])
    bad = [i for i in range(1,len(pts))
           if (pts[i]-pts[i-1])*Fraction(v['time_base']) != Fraction(1,100)]
    help_text = subprocess.check_output(['ffmpeg','-hide_banner','-h','full'],stderr=subprocess.STDOUT)
    sync = ['-fps_mode','passthrough'] if b'-fps_mode' in help_text else ['-vsync','0']
    cmd = ['ffmpeg','-nostdin','-v','error','-xerror','-i',clip,'-map','0:v:0',
           *sync,'-f','framemd5','-']
    hashes = [line.rsplit(b',',1)[-1].strip() for line in
              subprocess.check_output(cmd).splitlines() if line and not line.startswith(b'#')]
    duration = Fraction(v['duration'])
    ok = (v['width']==1920 and v['height']==1080 and
          v['pix_fmt']=='yuv422p10le' and Fraction(v['avg_frame_rate'])==100 and
          len(pts)==len(hashes)>1 and not bad and
          abs(duration-Fraction(len(pts),100))<Fraction(1,1000))
    print(json.dumps(dict(file=Path(path).name,
        **{k:v.get(k) for k in ('codec_name','profile','pix_fmt','width','height',
                                'avg_frame_rate','bit_rate','duration')},
        audio_minus_video_s=round(float(audio['duration'])-float(duration),6) if audio else None,
        decoded=len(hashes),duplicates=len(hashes)-len(set(hashes)),
        bad_10ms_intervals=len(bad),first_bad=bad[:5],format_and_timing_pass=ok)))
    return ok

if __name__=='__main__':
    if len(sys.argv)<2: raise SystemExit('verify.py <original MP4> ...')
    sys.exit(0 if all([verify(p) for p in sys.argv[1:]]) else 1)
