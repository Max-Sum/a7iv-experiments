"""Resolve menu predicate table entries: table VA, index list -> function (following b-thunks)."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct
from elftools.elf.elffile import ELFFile
from capstone import *
P=f'{REPO}/firmware/appFw.so'; raw=open(P,'rb').read(); e=ELFFile(open(P,'rb'))
segs=[(s['p_vaddr'],s['p_offset'],s['p_filesz']) for s in e.iter_segments() if s['p_type']=='PT_LOAD']
def rd(va,n):
    for v,o,sz in segs:
        if v<=va<v+sz: return raw[o+va-v:o+va-v+n]
    return b''
def foff(va):
    for v,o,sz in segs:
        if v<=va<v+sz: return o+va-v
d=e.get_section_by_name('.rela.dyn').data(); rel={}
for i in range(0,len(d),24):
    off,info,add=struct.unpack_from('<QQq',d,i)
    if (info&0xffffffff)==1027: rel[off]=add
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
NAMES={0x1c24e50:'is_pal',0x1c24e90:'is_ntsc'}
def follow(f):
    chain=[f]
    for _ in range(3):
        w=struct.unpack('<I',rd(f,4))[0]
        if (w&0xfc000000)==0x14000000:
            off=w&0x3ffffff
            if off&0x2000000: off-=0x4000000
            f=f+off*4; chain.append(f)
        else: break
    body=' ; '.join('%s %s'%(i.mnemonic,i.op_str) for i in md.disasm(rd(f,12),f))
    return chain,body
tab=int(sys.argv[1],16)
for idx in [int(x,16) for x in sys.argv[2:]]:
    slot=tab+idx*8; f=rel.get(slot)
    if f is None: print(hex(idx),'slot',hex(slot),'no reloc', rd(slot,8).hex()); continue
    ch,body=follow(f)
    print(hex(idx),'slot',hex(slot),'foff',hex(foff(slot)),'->',' -> '.join(hex(c) for c in ch),NAMES.get(ch[-1],''),'|',body[:80])
