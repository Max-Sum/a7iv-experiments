"""Scan the menu disable-predicate table (0x510d408, 0x1086 entries) for per-frame-rate predicates:
   bl <fps flag-block getter>; ldrb w20, [x0, #0x15+v]. Prints idx, function, ldrb address, format, value."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import struct, json
from elftools.elf.elffile import ELFFile
P=f'{REPO}/firmware/appFw.so'; raw=open(P,'rb').read(); e=ELFFile(open(P,'rb'))
d=e.get_section_by_name('.rela.dyn').data(); rel={}
for i in range(0,len(d),24):
    off,info,add=struct.unpack_from('<QQq',d,i)
    if (info&0xffffffff)==1027: rel[off]=add
META={0x28f3f6c:'HS4K',0x28f3f94:'S4K',0x28f3fbc:'SHD',0x28f3fe4:'SI4K',0x28f400c:'SIHD'}
def w(a): return struct.unpack_from('<I',raw,a)[0]
def bl_t(a):
    x=w(a)
    if (x&0xfc000000)!=0x94000000: return None
    o=x&0x3ffffff
    if o&0x2000000: o-=0x4000000
    return a+o*4
out=[]; seen={}
for idx in range(0x1086):
    f=rel.get(0x510d408+idx*8)
    if not f: continue
    for k in range(0,0x40,4):
        t=bl_t(f+k)
        if t in META:
            x=w(f+k+4)
            # ldrb w20, [x0, #imm]  : 0x39400000 | imm<<10 | rn<<5 | rt
            if (x&0xffc003ff)==(0x39400000|20) and ((x>>5)&31)==0:
                imm=(x>>10)&0xfff
                if 0x15<=imm<=0x1b:
                    out.append((idx,f,f+k+4,META[t],imm-0x15))
            break
for o in out:
    seen.setdefault(o[2],[]).append(o[0])
for idx,f,ld,fmt,v in out:
    print(hex(idx),hex(f),hex(ld),fmt,'v=%d'%v,['60','50','30','25','24','120','100'][v],'shared' if len(seen[ld])>1 else '')
json.dump([dict(idx=i,fn=f,ldrb=l,fmt=m,v=v) for i,f,l,m,v in out],open('work/dis_fps.json','w'))
print(len(out),'predicates,',len(seen),'distinct ldrb sites')
