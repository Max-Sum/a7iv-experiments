"""Extract mp_av[] / mp_lm[] tables (struct mp_site {u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16];}, 40 bytes w/ padding?) from a pinned level-19 .so."""
import sys,struct,json
from elftools.elf.elffile import ELFFile
def sections(path):
    f=open(path,'rb'); e=ELFFile(f); return {s.name:(s['sh_addr'],s.data()) for s in e.iter_sections()}
def scan(data, av, lm):
    # find runs of entries: size = 4+1+1+16+16 = 38 -> aligned 40
    out=[]
    for size in (38,40):
        best=None
        for start in range(0,len(data)-size,2):
            n=0; o=start
            while o+size<=len(data):
                off,ln,kind=struct.unpack_from('<IBB',data,o)
                if not(1<=ln<=16 and kind in (0,1)): break
                src=av if off<len(av) else None
                n+=1; o+=size
            if n>=5 and (best is None or n>best[1]): best=(start,n)
        out.append((size,best))
    return out
if __name__=='__main__':
    S=sections(sys.argv[1])
    for k,(a,d) in S.items(): print(k,hex(a),len(d))
