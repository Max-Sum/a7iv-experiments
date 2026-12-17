REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import sys,json
sys.path.insert(0,'../scripts')
import emu_helper as EH
AV=open(f'{REPO}/firmware/av-cam.carved.bin','rb').read()
LM=open(f'{REPO}/firmware/libmpr.so','rb').read()
O='../libs/'; DD='../designs/'
DES=f'{REPO}/kit/windows/tools/modding/designs/'
LMP=EH.pg(len(LM)); LM0=LM.ljust(LMP,b'\0')
res=[]
def ok(c,msg): res.append(c); print(('PASS ' if c else 'FAIL ')+msg)
def applied(design):
    av=bytearray(AV); lm=bytearray(LM0)
    for p in design['patches']:
        o=int(p['file_off'],16); n=bytes.fromhex(p['new']); (av if p['binary']=='av-cam.bin' else lm)[o:o+len(n)]=n
    return bytes(av),bytes(lm)
def run(lib,level,av,lm,**kw):
    r=EH.Run(lib,level,av=av,lm=lm,**kw).go(); return r,bytes(r.av),r.lm_now()
for new,base in (('ogfile57r300m1_30_v1','ogfile57r300m1_v4'),('ogfile2560_hs_s_30_v1','ogfile2560_hs_s_v2')):
    D=json.load(open(DD+new+'.json')); B=json.load(open(DES+base+'.json'))
    avN,lmN=applied(D); avB,lmB=applied(B)
    L=lambda l: O+'%s_L%d.so'%(new,l)
    r,a,m=run(L(18),18,AV,LM0); ok(not r.bad and a==AV and m==LM0,'%s L18 (read-only) on stock: nothing written; last: %s'%(new,r.text().strip().splitlines()[-2:]))
    r,a,m=run(L(19),19,AV,LM0); ok(not r.bad and 'DONE' in r.text() and 'NOT DONE' not in r.text() and a==avN and m==lmN,'  L19 on stock: DONE; av-cam %d bytes and libmpr %d bytes changed = exactly the design'%(sum(x!=y for x,y in zip(a,AV)),sum(x!=y for x,y in zip(m,LM0))))
    r2,a2,m2=run(L(19),19,a,m); ok(a2==avN and m2==lmN and 'NOTHING' in r2.text(),'  L19 again: nothing to do')
    r3,a3,m3=run(L(18),18,a,m); ok(a3==avN and m3==lmN and not r3.bad,'  L18 after apply: read-only')
    r4,a4,m4=run(L(20),20,a,m); ok('DONE' in r4.text() and a4==AV and m4==LM0,'  L20 put back: av-cam and libmpr byte for byte stock')
    # on top of the base (24/25p) design already applied: only the 30p additions
    r5,a5,m5=run(L(19),19,avB,lmB); ok(a5==avN and m5==lmN and 'DONE' in r5.text(),'  L19 on a camera holding %s: only the 29.97p sites written (%d bytes)'%(base,sum(x!=y for x,y in zip(a5,avB))))
    r6,a6,m6=run(L(20),20,avB,lmB); ok(a6==AV and m6==LM0,'  L20 on a camera holding %s: stock again'%base)
    bad=bytearray(AV); g=int(D['descriptors_29_97p'][0]['to'])
    o=EH and (0x383c0c-5*0x90+g*0x90+0x28); bad[o]^=1
    r7,a7,m7=run(L(19),19,bytes(bad),LM0); ok(a7==bytes(bad) and m7==LM0,'  L19 with a 29.97p descriptor key guard wrong: nothing written')
    r8,a8,m8=run(L(19),19,AV,LM0,lose_write=1); ok(a8==AV and m8==LM0 and 'NOT DONE' in r8.text(),'  L19 with a libmpr write lost: everything put back')
    pin=f'{REPO}/kit/windows/tools/camera_tests/CT6_memory_read_check/helper/libJit_level19_%s.so'%base
    r9,a9,m9=run(pin,19,AV,LM0); ok(a9==avB and m9==lmB and 'DONE' in r9.text(),'  (model check) pinned %s L19 on stock: DONE = its design'%base)
print('ALL PASS' if all(res) else 'SOME FAILED', sum(res),'/',len(res))
