"""A7 IV 6.02 local 5088x3392 trial. Based on Arcane Lantern designs, GPL-3.0-only."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import json,struct,hashlib,subprocess
from pathlib import Path as P
import gen30 as g,mp_tables as mp,mkheader as mh
from build import build as build_helper
W,H=5088,3392
C='og51cp_v1'
E='ogfile51_30_v1'
def packed(fmt,*v):return struct.pack('<'+fmt,*v)
def save(n,d):P('designs/'+n+'.json').write_text(json.dumps(d,indent=1))
def words(sensor='og57n880ntsc_v1'):
 base='og57cp_v3'
 b=P(g.HELP+'libJit_level16_'+base+'.so').read_bytes()
 assert hashlib.sha256(b).hexdigest()=='eb14cbfff320dd8b23e5fd70326a115fc23350029e7dbe187b9979301dd6d599'
 d=json.load(open(g.DES+base+'.json'))
 w=d['sites']
 raw=b''.join(packed('I',int(s['ram_address'],16))+bytes.fromhex(s['old']+s['new']) for s in w)
 assert b.count(raw)==1
 guards=list(struct.iter_unpack('<II16s',b.split(raw)[1][:144]))
 assert all(l in (4,8) for _,l,_ in guards)
 for name in (base,C):
  if name==C:
   assert w[-1]['new']=='8016000f'
   w[-1]['new']=packed('HH',W,H).hex()
   d.update(design=C,based_on=base,summary=dict(d['summary'],output_size=[W,H],picture_bytes_at_format_code_2=W*H*5//4,goes_with=['dmmwb4688_v1',sensor,E]))
   save(C,d)
  lines=['#define WORDS_DESIGN "'+name+'"','struct ram_word { u32 address; u8 stock[4]; u8 changed[4]; };','static const struct ram_word ram_words[] = {']
  for s in w:lines.append('{%s,{%s},{%s}},'%(s['ram_address'],mh.hx(bytes.fromhex(s['old'])),mh.hx(bytes.fromhex(s['new']))))
  lines+=['};','struct ram_guard { u32 address; u32 len; u8 bytes[16]; };','static const struct ram_guard ram_guards[] = {']
  lines+=['{%d,%d,{%s}},'%(a,l,mh.hx(v)) for a,l,v in guards]+['};']
  hdr='headers/words_'+name+'.h';P(hdr).write_text('\n'.join(lines)+'\n')
  out=str(P('libs',name).resolve())
  build_helper(P(hdr),(16,17),P('libs'),name_format='{name}_L{level}.so')
  if name==base:assert P(out+'_L16.so').read_bytes()==b
 return guards
def encoder():
 base='ogfile57r300m1_30_v1'
 d=json.load(open('designs/'+base+'.json'))
 av,lm=mp.tables('libs/'+base+'_L19.so')
 edits={}
 for p in d['patches']:
  x=bytes.fromhex(p['new']);y=x
  if x.endswith(packed('HH',5760,3840)):y=x[:-4]+packed('HH',W,H)
  elif x.startswith(packed('II',5760,3840)):y=packed('II',W,H)+x[8:]
  elif x.startswith(packed('H',8640)) and x.endswith(packed('H',1920)):y=packed('H',W*3//2)+x[2:-2]+packed('H',H//2)
  elif p['binary']=='libmpr.so':
   u=int.from_bytes(x,'little')
   if x.hex()=='06e08152':y=packed('I',u-((3840-H)<<5))
   elif x.hex() in ('07d08252','01d08252','00d08252'):y=packed('I',u-((5760-W)<<5))
  if y!=x:
   p['new']=y.hex(); p['note']=f'{W}x{H} trial, replaces original operation: '+p['note']
  edits[p['binary'],int(p['file_off'],16)]=(bytes.fromhex(p['old']),x,y)
 def transform(t,n):
  for o,l,k,s,x in t:
   if k:
    old,before,y=edits.pop((n,o));assert old==s and x==before and len(y)==l
    yield o,l,k,s,y
   else:yield o,l,k,s,x
 a=list(transform(av,'av-cam.bin'));m=list(transform(lm,'libmpr.so'));assert not edits
 assert sum(p['note'].startswith(f'{W}x{H} trial') for p in d['patches'])==43*5+1+4+6
 d.update(design=E,based_on=base,local=f'Local {W}x{H} output trial, 29.97p. Arcane Lantern derivatives GPL-3.0-only.')
 save(E,d)
 hdr='headers/expected_mp_'+E+'.h'
 mh.write(hdr,E,a,m,d['local'])
 build_helper(P(hdr),out=P('libs'),name_format='{name}_L{level}.so')
if __name__=='__main__':words();encoder()
