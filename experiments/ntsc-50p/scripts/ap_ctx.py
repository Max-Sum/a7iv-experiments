"""For each AArch64 call site in appFw.so, print the enclosing function start and strings it references."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct
from elftools.elf.elffile import ELFFile
from capstone import *
raw=open(f'{REPO}/firmware/appFw.so','rb').read()
e=ELFFile(open(f'{REPO}/firmware/appFw.so','rb'))
segs=[(s['p_vaddr'],s['p_offset'],s['p_filesz']) for s in e.iter_segments() if s['p_type']=='PT_LOAD']
def rd(va,n):
    for v,o,sz in segs:
        if v<=va<v+sz: return raw[o+va-v:o+va-v+n]
    return b''
def cstr(va):
    s=rd(va,240).split(b'\0')[0]
    return s.decode('latin1') if len(s)>=4 and all(32<=c<127 for c in s) else None
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
def func_start(a):
    x=a
    for _ in range(8000):
        x-=4
        if struct.unpack('<I',rd(x,4))[0]==0xd65f03c0: return x+4
    return a-0x400
def func_end(a):
    x=a
    for _ in range(8000):
        if struct.unpack('<I',rd(x,4))[0]==0xd65f03c0: return x+4
        x+=4
    return a+0x400
def strings_in(a0,a1):
    out=[];regs={}
    for i in md.disasm(rd(a0,a1-a0),a0):
        if i.mnemonic=='adrp':
            r,imm=i.op_str.split(', #'); regs[r]=int(imm,16)
        elif i.mnemonic=='add' and i.op_str.count('#')==1:
            p=[x.strip() for x in i.op_str.split(',')]
            if len(p)==3 and p[1] in regs:
                s=cstr(regs[p[1]]+int(p[2].lstrip('#'),16))
                if s and s not in out: out.append(s)
    return out
args=sys.argv[1:]
if args and args[0].startswith('@'): args=open(args[0][1:]).read().split()
for a in [int(x,16) for x in args]:
    s=func_start(a); t=func_end(a)
    ss=strings_in(s,min(t,s+0x3000))
    print(hex(a),'fn',hex(s),'-',hex(t),' || '+' | '.join(x[:120] for x in ss[:5]))
