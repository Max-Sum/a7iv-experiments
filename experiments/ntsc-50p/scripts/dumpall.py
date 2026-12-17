REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from capstone import *
B=0x108000
d=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read()
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); md.skipdata=True
out=open('work/cp.asm','w')
end=min(len(d),0xe00000-B)  # code roughly below strings
for i in md.disasm(d[:end],B):
    out.write('%x %s %s\n'%(i.address,i.mnemonic,i.op_str))
