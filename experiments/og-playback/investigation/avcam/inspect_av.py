"""Read-only av-cam disassembly. Addresses are hex image offsets. See REPORT.md."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import re, sys, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

ROOT = Path(__file__).resolve().parents[2]
PLAIN = ROOT / f'{REPO}/firmware/plain.bin'
BASE = 0xffffffc001000000
START = 0x1c64b400
with PLAIN.open('rb') as f:
    f.seek(START)
    data = f.read(0xc00000)
cs = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
cs.skipdata = True

def u32(p): return struct.unpack_from('<I',data,p)[0]
def u64(p): return struct.unpack_from('<Q',data,p)[0]
def at(p):
    if p >= BASE: p -= BASE
    if p<0 or p>=len(data): return ''
    s=data[p:p+160].split(b'\0',1)[0]
    return s.decode().strip() if len(s)>2 and all(c in (9,10,13) or 32<=c<127 for c in s) else ''
def dis(a,b):
    regs={}
    for p,n,m,o in cs.disasm_lite(data[a:b],a):
        ops=o.split(', ')
        extra=''
        if m=='adrp' and len(ops)>1:
            regs[ops[0]]=int(ops[1][1:],0)
        elif m=='add' and len(ops)==3 and ops[1] in regs and ops[2].startswith('#'):
            dst=regs[ops[1]]+int(ops[2][1:],0)
            extra=f'  @{dst:x} '+at(dst)
            if ops[0]==ops[1]: del regs[ops[0]]
        elif m=='adr':
            dst=int(ops[1][1:],0)
            extra=' '+at(dst)
        elif m.startswith('ldr') and len(ops)>1 and ops[1][1:].strip(']') in regs:
            dst=regs[ops[1][1:].strip(']')]+(int(ops[2][1:].strip(']'),0) if len(ops)==3 and ops[2].startswith('#') else 0)
            extra=f'  [{dst:x}]'
        elif ops[0] in regs and not m.startswith(('st','cmp','tst','cb','tb','b.')):
            del regs[ops[0]]
        print(f'{p:06x} {m:7} {o}{extra}'.rstrip())
def refs(targets):
    pages={t&~4095 for t in targets}
    for p,(w,) in enumerate(struct.iter_unpack('<I',data[:0x300000])):
        p*=4
        if w&0x7c000000==0x14000000:
            to=p+((w&0x3ffffff)^0x2000000)*4-0x8000000
            if to in targets: print(f'{p:x} {"bl" if w>>31 else "b"} {to:x}')
        elif w&0x1f000000==0x10000000:
            rel=((((w>>5)&0x7ffff)<<2)|((w>>29)&3)) 
            rel=(rel^0x100000)-0x100000
            if not w>>31:
                if p+rel in targets: print(f'{p:x} adr {p+rel:x}')
                continue
            to=(p&~4095)+(rel<<12)
            if to not in pages: continue
            reg=w&31
            for q in range(p+4,p+100,4):
                v=u32(q)
                if (v>>5)&31!=reg: continue
                if v&0xffc00000==0x91000000: dst=to+((v>>10)&4095)
                elif v&0x3b000000==0x39000000: dst=to+(((v>>10)&4095)<<(v>>30))
                else: continue
                if dst in targets: print(f'{p:x} / {q:x} -> {dst:x} {at(dst)}')
                if v&31==reg: break
    for t in sorted(targets):
        ptr=struct.pack('<Q',BASE+t)
        idx=data.find(ptr)
        while idx!=-1:
            print(f'{idx:x} ptr {t:x}')
            idx=data.find(ptr,idx+1)
def strings(regex):
    for mat in re.finditer(rb'[ -~]{4,}',data):
        if re.search(regex,mat[0].decode(),re.I): print(f'{mat.start():x}',mat[0].decode())
def dump(a,b):
    for p in range(a,b,16):
        print(f'{p:06x}',data[p:p+16].hex(' ',4),' '.join(f'{u32(p+j):08x}' for j in range(0,16,4)),at(p))
def main(args):
    targets=set()
    for x in args:
        if x.startswith('/'): strings(x[1:])
        elif x.startswith('@'): targets.add(int(x[1:],16))
        else:
            raw=x.startswith('=')
            x=x.lstrip('=')
            a=int(re.split('[-+]',x)[0],16)
            b=int(x.split('-')[1],16) if '-' in x else a+(int(x.split('+')[1],16) if '+' in x else 0x60)
            (dump if raw else dis)(a,b)
    if targets: refs(targets)
if __name__=='__main__': main(sys.argv[1:])
