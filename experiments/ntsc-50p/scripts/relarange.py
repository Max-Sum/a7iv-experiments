"""Print RELATIVE relocations in [lo,hi): slot -> target (+ string if target is a C string)."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct
from elftools.elf.elffile import ELFFile
P=f'{REPO}/firmware/appFw.so'; raw=open(P,'rb').read(); e=ELFFile(open(P,'rb'))
segs=[(s['p_vaddr'],s['p_offset'],s['p_filesz']) for s in e.iter_segments() if s['p_type']=='PT_LOAD']
def rd(va,n):
    for v,o,sz in segs:
        if v<=va<v+sz: return raw[o+va-v:o+va-v+n]
    return b''
lo,hi=int(sys.argv[1],16),int(sys.argv[2],16)
d=e.get_section_by_name('.rela.dyn').data()
rel={}
for i in range(0,len(d),24):
    off,info,add=struct.unpack_from('<QQq',d,i)
    if lo<=off<hi and (info&0xffffffff)==1027: rel[off]=add
for a in range(lo,hi,8):
    if a in rel:
        t=rel[a]; s=rd(t,60).split(b'\0')[0]
        print(hex(a),'->',hex(t),repr(s[:50]) if len(s)>3 and all(32<=c<127 for c in s) else '')
    else:
        print(hex(a),'  ',rd(a,8).hex())
