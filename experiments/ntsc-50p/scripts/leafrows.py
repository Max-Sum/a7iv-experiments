"""Dump menu leaf rows (open-gate layout: leaf +0x54 count, +0x58 rows ptr, rows 0x80 bytes, row +0x74 disable idx)."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct
from elftools.elf.elffile import ELFFile
P=f'{REPO}/firmware/appFw.so'; raw=open(P,'rb').read(); e=ELFFile(open(P,'rb'))
segs=[(s['p_vaddr'],s['p_offset'],s['p_filesz']) for s in e.iter_segments() if s['p_type']=='PT_LOAD']
def rd(va,n):
    for v,o,sz in segs:
        if v<=va<v+sz: return raw[o+va-v:o+va-v+n]
    return b'\0'*n
d=e.get_section_by_name('.rela.dyn').data(); rel={}
for i in range(0,len(d),24):
    off,info,add=struct.unpack_from('<QQq',d,i)
    if (info&0xffffffff)==1027: rel[off]=add
for leafslot in [int(x,16) for x in sys.argv[1:]]:
    leaf=rel.get(leafslot,None)
    print('== leaf slot',hex(leafslot),'->',hex(leaf) if leaf else None)
    if leaf is None: continue
    node=rel.get(leaf+16)
    print(' node',hex(node) if node else None)
    li=rel.get(node+40) if node else None
    print(' leaf_image',hex(li) if li else None)
    if not li: continue
    n=struct.unpack_from('<I',rd(li+0x54,4))[0]; rows=rel.get(li+0x58)
    print(' n',n,'rows',hex(rows) if rows else None)
    for k in range(n):
        r=rd(rows+k*0x80,0x80); w=struct.unpack('<32I',r)
        print('  row',k,' '.join('%x'%x for x in w))
