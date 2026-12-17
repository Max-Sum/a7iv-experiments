"""Run in og-30p/emu. Offline table and rollback tests only."""
exec(open('test_l19.py').read().split('for new,base')[0])
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import emu_drvparam as emu2,struct,gen30 as g
from pathlib import Path
cp=emu2.image('a7iv_602')
def recs(t):
    emu2.TIMING=t
    return {m:v[1] for m,v in emu2.records('a7iv_602')[0].items()}
pal,ntsc=recs(48),recs(44)
for sensor,enc,scaler,wh in [('og5376n880ntsc_v1','ogfile5376_30_v1','og5376cp_v1',(5376,3584)),('og57n880ntsc_v1','ogfile2560_hs_s_30_v1','outsz2560_v1',(3840,2560)),('og4992n880ntsc_v1','ogfile4992_30_v1','og4992cp_v1',(4992,3328))]:
    d=json.load(open(DD+sensor+'.json'))
    def apply(level,model,**kw):
        r=EH.Run(O+sensor+'_L%d.so'%level,level,cp=model,**kw).go()
        assert not r.bad
        return r.text()
    model=EH.CP(cp,ntsc)
    assert 'DONE: all 14' in apply(5,model)
    for p in d['patches']:assert model.get(int(p['addr'],16),len(p['new'])//2).hex()==p['new']
    assert model.get(EH.RECS+9*EH.REC,EH.REC).hex()==d['stored_record']['design']
    assert 'NOTHING' in apply(5,model)
    count=len(model.writes)
    assert apply(8,model).count('  changed')==13 and count==len(model.writes)
    assert 'DONE:' in apply(6,model) and not model.changed()
    assert 'NOT DONE' in apply(5,model,lose_write=3) and not model.changed()
    model=EH.CP(cp,pal)
    assert 'neither' in apply(5,model) and not model.writes
    encd=json.load(open(DD+enc+'.json'))
    def encode(l,a=AV,m=LM0,**kw):
        r,x,y=run(O+enc+'_L%d.so'%l,l,a,m,**kw)
        assert not r.bad
        return r.text(),(x,y)
    assert 'READY' in encode(18)[0]
    t,out=encode(19)
    assert 'DONE:' in t and out==applied(encd)
    assert 'NOTHING' in encode(19,*out)[0]
    assert encode(20,*out)[1]==(AV,LM0)
    assert encode(19,lose_write=1)[1]==(AV,LM0)
    for r in encd['descriptors_29_97p']:
        prof=int(r['profile'],16)
        addrs=[g.dbase(r['to'])+126,prof+4]
        if wh[0] in (4992,5376) or r['fmt']!='0x4':addrs.append(prof+(142 if r['fmt']=='0x4' else 138))
        if wh[0]==3840:assert struct.unpack_from('<I',out[0],prof+56)[0]==2560
        for addr in addrs:
            assert struct.unpack_from('<HH',out[0],addr)==wh
    print(sensor,enc,len(encd['descriptors_29_97p']),wh,'passed')
    model=EH.CP(cp,ntsc)
    if wh[0] in (4992,5376):
        b=Path(g.HELP+'libJit_level16_og57cp_v3.so').read_bytes()
        for a,l,v in struct.iter_unpack('<II16s',b[2672:2816]):model.put(a,v[:l])
        lib=O+scaler+'_L16.so'
        sites=json.load(open(DD+scaler+'.json'))['sites']
    else:
        lib=g.HELP+'libJit_level16_'+scaler+'.so'
        sites=json.load(open(DES+scaler+'.json'))['sites']
        model.put(0x143c7b4,bytes.fromhex('000f70083e040000'))
        model.put(0x143c7c0,bytes.fromhex("d9020000"))
    for p in sites:model.put(int(p['ram_address'],16),bytes.fromhex(p['old']))
    model.base=dict(model.extra)
    assert 'DONE: all 14' in apply(5,model)
    r=EH.Run(lib,16,cp=model).go()
    assert not r.bad and 'DONE:' in r.text(),r.text()[-550:]
    assert struct.unpack('<HH',model.get(0x143c7bc,4))==wh
    if wh[0] in (4992,5376):
        assert 'DONE:' in EH.Run(O+scaler+'_L17.so',17,cp=model).go().text()
        assert 'DONE:' in apply(6,model) and not model.changed()
        assert 'NOT DONE' in EH.Run(lib,16,cp=model,lose_write=3).go().text() and not model.changed()
    print('sensor + output passed',wh)
