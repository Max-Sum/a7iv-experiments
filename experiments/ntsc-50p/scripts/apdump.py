"""Dump appFw.so executable text to work/ap.asm (address mnemonic ops)."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from elftools.elf.elffile import ELFFile
from capstone import *
P=f'{REPO}/firmware/appFw.so'; raw=open(P,'rb').read(); e=ELFFile(open(P,'rb'))
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM); md.skipdata=True
out=open('work/ap.asm','w')
for s in e.iter_segments():
    if s['p_type']=='PT_LOAD' and s['p_flags']&1:
        for (a,sz,m,o) in md.disasm_lite(raw[s['p_offset']:s['p_offset']+s['p_filesz']],s['p_vaddr']):
            out.write('%x %s %s\n'%(a,m,o))
