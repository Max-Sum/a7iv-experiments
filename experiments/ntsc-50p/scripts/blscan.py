import sys,struct
from elftools.elf.elffile import ELFFile
f=open(sys.argv[1],'rb'); e=ELFFile(f)
targets=[int(x,16) for x in sys.argv[2:]]
res={t:[] for t in targets}
for seg in e.iter_segments():
    if seg['p_type']!='PT_LOAD' or not (seg['p_flags']&1): continue
    data=seg.data(); va=seg['p_vaddr']
    import array
    w=array.array('I',data[:len(data)//4*4])
    for i,x in enumerate(w):
        if (x&0xfc000000) in (0x94000000,0x14000000):
            off=x&0x3ffffff
            if off&0x2000000: off-=0x4000000
            t=va+i*4+off*4
            if t in res: res[t].append(va+i*4)
for t,v in res.items(): print(hex(t),len(v),[hex(a) for a in v[:80]])
