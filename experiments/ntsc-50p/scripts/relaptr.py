"""Find R_AARCH64_RELATIVE relocations whose addend is one of the given VAs (function pointers in tables)."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct
from elftools.elf.elffile import ELFFile
e=ELFFile(open(f'{REPO}/firmware/appFw.so','rb'))
want={int(x,16) for x in sys.argv[1:]}
res={w:[] for w in want}
rel=e.get_section_by_name('.rela.dyn')
data=rel.data()
for i in range(0,len(data),24):
    off,info,add=struct.unpack_from('<QQq',data,i)
    if (info&0xffffffff)==1027 and add in want: res[add].append(off)
for k,v in res.items(): print(hex(k),len(v),[hex(x) for x in v[:12]])
