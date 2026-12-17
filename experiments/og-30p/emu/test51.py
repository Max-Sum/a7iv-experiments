REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
exec(open('test_l19.py').read().split('for new,base')[0])
import gen51 as g,struct,emu_drvparam as emu2
d=json.load(open(DD+g.E+'.json'))
expected=applied(d)
def enc(l,a=AV,m=LM0,**kw):
 r,b,c=run(O+g.E+'_L%d.so'%l,l,a,m,**kw)
 assert not r.bad
 return r.text(),(b,c)
assert 'READY' in enc(18)[0]
t,out=enc(19);assert 'DONE:' in t and out==expected
assert 'NOTHING' in enc(19,*out)[0]
assert enc(20,*out)[1]==(AV,LM0)
assert enc(19,lose_write=1)[1]==(AV,LM0)
bad=bytearray(AV);bad[g.g.dbase(4)+40]^=1
assert enc(19,bytes(bad))[1]==(bytes(bad),LM0)
for r in d['descriptors_29_97p']:
 for addr in [g.g.dbase(r['to'])+126,int(r['profile'],16)+4,int(r['profile'],16)+(142 if r['fmt']=='0x4' else 138)]:
  assert struct.unpack_from('<HH',out[0],addr)==(5088,3392)
print('encoder passed')
cp=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read()
emu2.TIMING=44
recs={m:v[1] for m,v in emu2.records('a7iv_602')[0].items()}
model=EH.CP(cp,recs)
sites=json.load(open(DD+g.C+'.json'))['sites']
b=open(g.g.HELP+'libJit_level16_og57cp_v3.so','rb').read()
for a,l,v in struct.iter_unpack('<II16s',b[2672:2816]):model.put(a,v[:l])
for p in sites:model.put(int(p['ram_address'],16),bytes.fromhex(p['old']))
model.base=dict(model.extra)
def scale(l,**kw):
 r=EH.Run(O+g.C+'_L%d.so'%l,l,cp=model,**kw).go()
 assert not r.bad
 return r.text()
assert 'DONE:' in scale(16)
for p in sites:assert model.get(int(p['ram_address'],16),4).hex()==p['new']
assert 'NOTHING' in scale(16)
assert 'DONE:' in scale(17) and not model.changed()
assert 'NOT DONE' in scale(16,lose_write=3) and not model.changed()
model.put(0x143c9b0,b'X');n=len(model.writes)
assert 'nothing is written' in scale(16) and len(model.writes)==n
print('scaler passed')
