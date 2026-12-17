"""Local 29.97p encoder-side designs for the A7 IV 6.02 open gate (based on Arcane Lantern's ogfile57r300m1_v4 / ogfile2560_hs_s_v2,
https://github.com/ArcaneLantern, GPL-3.0-only). LOCAL TEST DESIGNS, not Arcane Lantern's.

Each 25p descriptor the base design changes has a 29.97p sibling (rate code 2) whose 36 words are identical except the rate code and the
profile key. Every site of the 25p descriptor and of its profile is moved to the sibling's descriptor / profile at the same relative offset;
the new bytes are the 25p sibling's new bytes; the stock bytes are read from the firmware (and compared with the 25p sibling's).
The base design's own sites and guards (24p/25p, libmpr.so) are kept, so the 24p/25p behaviour is unchanged.
"""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import json,re,struct,sys,hashlib
import mp_tables, mkheader
AV=mp_tables.AV; LM=mp_tables.LM
DES=f'{REPO}/kit/windows/tools/modding/designs/'
HELP=f'{REPO}/kit/windows/tools/camera_tests/CT6_memory_read_check/helper/'
DESC0,DSIZE=0x383c0c-5*0x90,0x90
RATE={0:'?0',1:'?1',2:'29.97p',3:'25p',5:'23.98p',6:'50p',8:'59.94p'}
def dbase(n): return DESC0+n*DSIZE
def dw(n): return struct.unpack_from('<36I',AV,dbase(n))
VALID=[n for n in range(0,800) if dw(n)[11]==0xffffffff]
def profile(key,fmt):
    r=[]
    for i in range(0x398000,0x3c4000,0x100):
        b=i+0xcc
        if struct.unpack_from('<I',AV,b+0x20)[0]==key and struct.unpack_from('<I',AV,b)[0]==fmt: r.append(b)
    assert len(r)==1,(key,r); return r[0]
def sibling30(n):
    w=dw(n); c=[m for m in VALID if dw(m)[2]==2 and all(dw(m)[i]==w[i] for i in range(36) if i not in (2,10))]
    return c
def gen(base,new):
    D=json.load(open(DES+base+'.json')); P=D['patches']
    av,lm=mp_tables.tables(HELP+'libJit_level19_%s.so'%base)
    # base sites in tables must equal design
    assert sum(1 for e in av if e[2]==1)==sum(1 for p in P if p['binary']=='av-cam.bin')
    bydesc={}; byprof={}
    for p in P:
        m=re.search(r'descriptor #(\d+) ',p['note'])
        if m: bydesc.setdefault(int(m.group(1)),[]).append(p); continue
        m=re.match(r'profile key (\d+):',p['note'])
        if m: byprof.setdefault(int(m.group(1)),[]).append(p)
    newp=[]; report=[]; done=set()
    for s in sorted(bydesc):
        ws=dw(s)
        if ws[2]!=3: continue                     # use the 25p rows as templates (each class has one)
        sib=sibling30(s); assert len(sib)==1,(s,sib); t=sib[0]
        if t in done: continue
        done.add(t); wt=dw(t)
        pS=profile(ws[10],ws[0]); pT=profile(wt[10],wt[0])
        rep={'from':s,'to':t,'fmt':hex(wt[0]),'chroma':wt[5],'depth':wt[6],'class':wt[4],'key':wt[10],'profile':hex(pT),'old_diff':[]}
        for p,src,dst in [(p,dbase(s),dbase(t)) for p in bydesc[s]]+[(p,pS,pT) for p in byprof.get(ws[10],[])]:
            off=int(p['file_off'],16); rel=off-src; o2=dst+rel; ln=len(p['old'])//2
            old=AV[o2:o2+ln].hex()
            if old!=p['old']: rep['old_diff'].append((p['kind'],hex(rel),p['old'],old))
            assert old!=p['new'], (p,old)
            note=p['note'].replace('descriptor #%d '%s,'descriptor #%d '%t).replace('key %d'%ws[10],'key %d'%wt[10]).replace(', 25p,',', 29.97p,')
            newp.append({"binary":"av-cam.bin","kind":p['kind'],"file_off":hex(o2),"va":hex(0xffffffc001000000+o2),"old":old,"new":p['new'],
                         "note":note+" [29.97p: moved from the 25p %s #%d / key %d]"%("descriptor" if src==dbase(s) else "profile",s,ws[10]),"code":False})
        report.append(rep)
    # guards: each new descriptor's profile key word (+0x28), as the base library guards the changed descriptors
    gav=[(dbase(t)+0x28,4,0,AV[dbase(t)+0x28:dbase(t)+0x2c],b'') for t in sorted(done)]
    av2=list(av)+[(int(p['file_off'],16),len(p['old'])//2,1,bytes.fromhex(p['old']),bytes.fromhex(p['new'])) for p in newp]+gav
    out={'design':new,'based_on':base+' (Arcane Lantern, https://github.com/ArcaneLantern; GPL-3.0-only)',
         'local':'LOCAL TEST DESIGN 2026-12-12: adds the 29.97p descriptors/profiles (NTSC 30p) with the 25p rows\' changes. Not an Arcane Lantern design. Built and checked offline only.',
         'artifact_sha256':{'av-cam.bin(carved 8 MiB from BODYDATA 6.02 plain.bin @0x1c64b400)':hashlib.sha256(AV).hexdigest(),'libmpr.so':hashlib.sha256(LM).hexdigest()},
         'summary':{'base_sites':len(P),'added_sites':len(newp),'added_guards':len(gav)},
         'descriptors_29_97p':report,'patches':P+newp}
    json.dump(out,open('designs/%s.json'%new,'w'),indent=1)
    fs=mkheader.write('headers/expected_mp_%s.h'%new,new,av2,list(lm),'LOCAL design %s: Arcane Lantern\'s %s plus the 29.97p rows (gen30.py). Based on Arcane Lantern\'s work, GPL-3.0-only.'%(new,base))
    return out,fs
if __name__=='__main__':
    import os; os.makedirs('designs',exist_ok=True)
    for base,new in (('ogfile57r300m1_v4','ogfile57r300m1_30_v1'),('ogfile2560_hs_s_v2','ogfile2560_hs_s_30_v1')):
        o,fs=gen(base,new)
        print('==',new,o['summary'],'pages',[hex(x) for x in fs])
        for r in o['descriptors_29_97p']:
            print('  #%(from)d -> #%(to)d fmt %(fmt)s c%(chroma)d d%(depth)d q%(class)d key %(key)d profile %(profile)s'%r)
            for d in r['old_diff']: print('      stock differs from 25p row:',d)
