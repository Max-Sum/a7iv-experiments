REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import sys,json,struct
import emu_drvparam as emu2, emu_helper as EH
cp=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read()
H=f'{REPO}/kit/windows/tools/camera_tests/CT6_memory_read_check/helper/'
O=f'{REPO}/experiments/og-30p/libs/'
recs={}
for fam,T in (('NTSC',0x2C),('PAL',0x30)):
    emu2.TIMING=T; st,_=emu2.records('a7iv_602'); recs[fam]={m:v[1] for m,v in st.items()}
D=f'{REPO}/kit/windows/tools/modding/designs/'
res=[]
def ok(c,msg): res.append(c); print(('PASS ' if c else 'FAIL ')+msg)
def run(lib,level,model,**kw):
    r=EH.Run(lib,level,cp=model,**kw).go(); return r
def last(t): return [l for l in t.splitlines() if l.startswith(('DONE','NOT DONE','NOTHING','!!'))][-1:] 
for design,ntsclib,pallib in (('og57n880_v1',O+'og57n880ntsc_v1','pal/libJit_level%d_og57n880_v1.so'),('ogsq880_v1',O+'ogsq880ntsc_v1','pal/libJit_level%d_ogsq880_v1.so')):
    P=json.load(open(D+design+'.json'))['patches']
    r_ntsc=json.load(open('rec_880_%s.json'%design))
    site_addrs={}
    for p in P:
        a=int(p['addr'],16); o=bytes.fromhex(p['old']); n=bytes.fromhex(p['new'])
        for k in range(len(o)):
            if o[k]!=n[k]: site_addrs[a+k]=(o[k],n[k])
    idx=struct.unpack_from('<30I',cp,EH.IDS-EH.CP_BASE).index(0x880)
    def expect_changes(fam):
        exp=dict(site_addrs); st=bytes.fromhex(r_ntsc[fam.lower()+'_stock']); nw=bytearray.fromhex(r_ntsc[fam.lower()+'_new']); nw[6:8]=b'\x1b\x20'
        for k in range(EH.REC):
            if st[k]!=nw[k]: exp[EH.RECS+idx*EH.REC+k]=(st[k],nw[k])
        return exp
    for fam,lib in (('NTSC',ntsclib+'_L%d.so'),('PAL',pallib)):
        m=EH.CP(cp,recs[fam]); r=run(lib%5,5,m); t=r.text()
        ch=m.changed(); exp=expect_changes(fam)
        ok(not r.bad and 'DONE: all 14' in t and ch==exp, '%s L5 %s on a %s camera: DONE, exactly %d bytes changed (sites+record)'%(design,fam,fam,len(exp)))
        r2=run(lib%5,5,m); ok('NOTHING TO DO' in r2.text() and m.changed()==exp,'  again: nothing to do')
        import os
        if os.path.exists(lib%8):
            before=m.changed(); r3=run(lib%8,8,m); t3=r3.text()
            ok(not r3.bad and t3.count('  changed')==13 and 'its 26 bytes: changed' in t3 and m.changed()==before,'  L8 read-only: all 14 sites report changed, nothing written')
        r4=run(lib%6,6,m); ok('DONE' in r4.text() and m.changed()=={},'  L6 put back: byte for byte stock')
        other='PAL' if fam=='NTSC' else 'NTSC'
        m2=EH.CP(cp,recs[other]); r5=run(lib%5,5,m2)
        ok(m2.changed()=={} and not r5.bad,'  %s library on a %s camera: refuses, nothing written (%s)'%(fam,other,[l for l in r5.text().splitlines() if 'neither' in l][:1]))
        m3=EH.CP(cp,recs[fam]); r6=run(lib%5,5,m3,lose_write=3)
        ok(m3.changed()=={} and 'NOT DONE' in r6.text(),'  a lost write: everything put back')
print('ALL PASS' if all(res) else 'SOME FAILED', sum(res),'/',len(res))
