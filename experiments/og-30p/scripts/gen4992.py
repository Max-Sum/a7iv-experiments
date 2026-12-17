"""Offline candidate only. Based on Arcane Lantern https://github.com/ArcaneLantern GPL-3.0-only, see NOTICE."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
from fit4992 import *
import gen_sites,gen51,subprocess
from build import build as build_helper
S='og4992n880ntsc_v1'
C='og4992cp_v1'
E='ogfile4992_30_v1'
def special(s,o,p):
    gap=p['seam']-p['colpad']
    cols=p[s+'_cols']
    right=p['L_cols']-gap
    if o in (0x18c,0x18e):return gap
    if o in (0x174,0x17c,0x184):return right
    if o in (0x1ac,0x1c4):return wm.ru(cols//4,8)+(16 if o==0x1c4 else 0)
    if o==0x6d6:return (p['R_src']-p['R_read_start'])//2-8
    if o==0x934:return 2048 if p['seam']==22 else 10240
    if o>=0x844:o-=0xb4
    if o in (0x790,0x7f0):return p['Nout']+p['seam']//2-6
    if o in (0x792,0x79a,0x7a2,0x7ee):return cols//2+p['seam']-1
    if o in (0x79e,0x7a6,0x7b6):return p['seam']//2
    if o in (0x7ce,0x7d6,0x7da,0x7de):
        assert p['seam']==22
        return (cols-{0x7ce:1407,0x7d6:1450,0x7da:1490,0x7de:1507}[o])%(cols//2+22)
    if o==0x7ec:return gap//2-1
    if o==0x7fc:return cols+2*p['seam']
    if o in (0x804,0x808,0x80c,0x810,0x814):return 16384-gap//2 if s=='L' else right//2
    if o==0x824:return gap//2
    raise ValueError((s,hex(o)))
def generate(target=target,S=S):
    d=json.load(open('designs/og57n880ntsc_v1.json'))
    data=list(map(bytearray,rows(d)))
    changes=[]
    for s,o,a,v in fit(samples,target):
        i='LR'.index(s)
        if o in (0x328,0x32a,0x3b8) or 0x948<=o<=0x952:
            assert len(set(a[:2]+a[3:]))==1
            continue
        if len(v)==1: val=next(iter(v));rule='fit'
        else:
            for j,(_,p) in enumerate(samples):
                if j==3 and o in (0x7ce,0x7d6,0x7da,0x7de,0x882,0x88a,0x88e,0x892):continue
                assert special(s,o,p)==a[j],(s,hex(o),j,a[j],special(s,o,p))
            val=special(s,o,target);rule='inferred'
        assert word(data[i],o)==a[0]
        if val!=a[0]:changes.append([s,hex(o),a[0],val,rule])
        struct.pack_into('<H',data[i],o,val)
    for s,b,q in zip('LR',data,[x for x in d['patches'] if x['kind']=='R']):
        for o,k in wm.ANCH[s].items():assert word(b,o)==target[k],(s,k,word(b,o),target[k])
        q.update(new=b.hex(),note=f"A7 IV {target['W']}x{target['H']} "+s+' candidate, offline only')
    d.update(design=S,based_on='og57n880ntsc_v1',local='Offline hypothesis only. Inferred geometry. Not cleared for camera use. Based on Arcane Lantern https://github.com/ArcaneLantern GPL-3.0-only.',summary=dict(expected_working_state=dict(readout=[7032,4688],crop=[7008,4672],front_end=[target['W'],target['H']]),params=target,changes=changes))
    gen51.save(S,d)
    print('changed words:',len(changes))
    return d
def build(target,S,C,E):
    d=generate(target,S)
    hdr='headers/expected_sites_'+S+'.h'
    rec=d['stored_record']
    n,offs=gen_sites.write(hdr,S,d['patches'],bytes.fromhex(rec['stock']),bytes.fromhex(rec['design']),'0x880','/* Experimental geometry, based on Arcane Lantern GPL-3.0-only */')
    assert (n,len(offs))==(13,26)
    build_helper(Path(hdr),out=Path('libs'),name_format='{name}_L{level}.so')
    gen51.W,gen51.H,gen51.C,gen51.E=target['W'],target['H'],C,E
    gen51.words(S)
    gen51.encoder()

if __name__=='__main__':build(target,S,C,E)
