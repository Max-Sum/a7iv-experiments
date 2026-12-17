REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import struct
from elftools.elf.elffile import ELFFile
AV=open(f'{REPO}/firmware/av-cam.carved.bin','rb').read()
LM=open(f'{REPO}/firmware/libmpr.so','rb').read()
def rodata(path):
    e=ELFFile(open(path,'rb')); s=e.get_section_by_name('.rodata'); return s.data()
def runs(ro, src):
    res=[]; o=0
    while o+40<=len(ro):
        def ok(p):
            if p+40>len(ro): return False
            off,ln,kind=struct.unpack_from('<IBB',ro,p)
            return 1<=ln<=16 and kind in (0,1) and off+ln<=len(src) and src[off:off+ln]==ro[p+6:p+6+ln]
        if ok(o):
            p=o; ent=[]
            while ok(p):
                off,ln,kind=struct.unpack_from('<IBB',ro,p); ent.append((off,ln,kind,ro[p+6:p+6+ln],ro[p+22:p+22+ln])); p+=40
            if len(ent)>=3: res.append((o,ent)); o=p; continue
        o+=4
    return res
def tables(path):
    ro=rodata(path)
    av=max(runs(ro,AV),key=lambda r:len(r[1])); lm=max(runs(ro,LM),key=lambda r:len(r[1]))
    return av[1],lm[1]
if __name__=='__main__':
    import sys
    av,lm=tables(sys.argv[1]); print('av',len(av),'sites',sum(1 for e in av if e[2]==1),'lm',len(lm),'sites',sum(1 for e in lm if e[2]==1))
    for e in av[:5]+lm[:5]: print(hex(e[0]),e[1],e[2],e[3].hex(),e[4].hex())
