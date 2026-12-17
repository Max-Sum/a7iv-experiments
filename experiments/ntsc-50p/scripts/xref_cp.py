REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct,re
from capstone import *
B=0x108000
d=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read()
def va(off): return off+B
pats=sys.argv[1:]
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
def movwt(addr):
    # find MOVW rX,#lo ; MOVT rX,#hi encodings
    lo,hi=addr&0xffff,addr>>16
    def enc(imm,top):
        i=(imm>>11)&1; imm4=imm>>12; imm3=(imm>>8)&7; imm8=imm&0xff
        h1=0xf240|(top<<7)|(i<<10)|imm4
        return h1,(imm3<<12),imm8
    res=[]
    h1,m,i8=enc(lo,0)
    for mo in re.finditer(re.escape(struct.pack('<H',h1)),d):
        o=mo.start()
        if o%2: continue
        w2=struct.unpack_from('<H',d,o+2)[0]
        if (w2&0x70ff)==(m|i8):
            rd=(w2>>8)&0xf
            # look for movt within 12 bytes
            h1t,mt,i8t=enc(hi,1)
            for k in range(4,24,2):
                if struct.unpack_from('<H',d,o+k)[0]==h1t:
                    w=struct.unpack_from('<H',d,o+k+2)[0]
                    if (w&0x70ff)==(mt|i8t) and ((w>>8)&0xf)==rd: res.append(va(o))
    return res
for p in pats:
    for m in re.finditer(re.escape(p.encode()),d):
        a=va(m.start())
        # literal pool refs
        lits=[va(x.start()) for x in re.finditer(re.escape(struct.pack('<I',a)),d)]
        print(hex(a),repr(d[m.start():m.start()+80].split(b'\0')[0]),'lit',[hex(x) for x in lits],'movw',[hex(x) for x in movwt(a)])
