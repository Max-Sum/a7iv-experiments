"""Disassemble appFw.so VA range with string annotations: apdis.py START LEN"""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct
from elftools.elf.elffile import ELFFile
from capstone import *
P=sys.argv[3] if len(sys.argv)>3 else f'{REPO}/firmware/appFw.so'
raw=open(P,'rb').read(); e=ELFFile(open(P,'rb'))
segs=[(s['p_vaddr'],s['p_offset'],s['p_filesz']) for s in e.iter_segments() if s['p_type']=='PT_LOAD']
def rd(va,n):
    for v,o,sz in segs:
        if v<=va<v+sz: return raw[o+va-v:o+va-v+n]
    return b''
def cstr(va):
    s=rd(va,160).split(b'\0')[0]
    return s.decode('latin1') if len(s)>=4 and all(32<=c<127 for c in s) else None
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
a=int(sys.argv[1],16); n=int(sys.argv[2],16); regs={}
for i in md.disasm(rd(a,n),a):
    note=''
    if i.mnemonic=='adrp': r,imm=i.op_str.split(', #'); regs[r]=int(imm,16)
    elif i.mnemonic=='add' and i.op_str.count('#')==1:
        p=[x.strip() for x in i.op_str.split(',')]
        if len(p)==3 and p[1] in regs:
            t=regs[p[1]]+int(p[2].lstrip('#'),16); s=cstr(t); note='; %s %s'%(hex(t),repr(s[:70]) if s else '')
    print('%x  %-8s %s%s'%(i.address,i.mnemonic,i.op_str,note))
