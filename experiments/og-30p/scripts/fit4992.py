"""Local A7 IV study based on Arcane Lantern https://github.com/ArcaneLantern (GPL-3.0-only)."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import json,sys,struct,itertools,collections
from pathlib import Path
sys.path.insert(0,str(next((REPO/'third_party/fx2').rglob('width_model.py')).parent))
import width_model as wm
D=Path(f'{REPO}/kit/windows/tools/modding/designs')
def read(n):return json.loads((D/(n+'_v1.json')).read_text())
def rows(d):return [bytes.fromhex(x['new']) for x in d['patches'] if x['kind']=='R']
def word(b,i):return struct.unpack_from('<H',b,i)[0]
def sample(n,w,h):
 b=rows(read(n)) if n else [wm.record('ogh2560880_fx2_v1.json',a) for a in ('0xdf9958','0xdfa510')]
 p=wm.params(w,h)
 p['seam']=20 if w==7008 else 22
 for s,r in zip('LR',b):
  for o,k in wm.ANCH[s].items():
   if w!=7008 and not (w==6528 and k=='L_srcw'):assert p[k]==word(r,o),(n,k,p[k],word(r,o))
   p[k]=word(r,o)
 return b,p
spec=[('og57n880',5760,3840),('ogsq880',4336,2438),(None,4336,2560),('ogan7008_880',7008,2920)]+[('og%dx%dn880'%(w,h),w,h) for w,h in [(5760,4224),(6144,3968),(6144,4096),(6528,4224),(6528,4288)]]
samples=[sample(*x) for x in spec]
target=dict(wm.params(4992,3328),seam=22)
def fit(samples,target):
 ps=[p for b,p in samples]+[target]
 idx=collections.defaultdict(dict)
 for key in ps[0]:
  if key=='Wh':continue
  for div,sign,b,e in itertools.product([1,2,4],[1,-1],range(-4,5),range(-4,5)):
   v=[sign*(p[key]//div)*2+b*p['colpad']+e*p['rowpad'] for p in ps]
   if any(x%2 for x in v):continue
   idx[tuple((x-v[0])//2 for x in v[1:-1])].setdefault((v[-1]-v[0])//2,(key,div,sign,b,e))
 res=[]
 for side in range(2):
  for o in range(0,3000,2):
   a=[word(r[side],o) for r,p in samples]
   if len(set(a))==1:continue
   vals={a[0]+x:f for x,f in idx[tuple(x-a[0] for x in a[1:])].items() if 0<=a[0]+x<=65535}
   res.append(('LR'[side],o,a,vals))
 return res
if __name__=='__main__':
 r=fit(samples,target)
 print(collections.Counter(len(x[-1]) for x in r))
 for s,o,a,v in r:
  if len(v)!=1: print(s,hex(o),a,list(v.items())[:3])
