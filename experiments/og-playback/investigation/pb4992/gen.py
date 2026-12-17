# LOCAL 2026-12-12: pb4992_v1. libmpr classifier 0x10ccec: width 4992 takes the 3840 branch (4K stream properties), 7680 -> 0.
# Same route as 3840x2560 open-gate clips, which play in camera (NTSC). Playback test only.
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path.insert(0,'.')
L=open(f'{REPO}/firmware/libmpr.so','rb').read()
S=[(0x10cda0,'00c08352','00708252'),(0x10cdac,'7f404671','2c000014')]
G=[(0x0,16),(0x10cd90,16),(0x10cdb0,16)]
for o,a,b in S: assert L[o:o+4].hex()==a
b=lambda x:', '.join('0x%02x'%c for c in x.ljust(16,b'\0'))
rows=[(o,16,0,L[o:o+16],b'') for o,n in G]+[(o,4,1,bytes.fromhex(a),bytes.fromhex(c)) for o,a,c in S]
rows.sort(key=lambda r:(r[2],r[0]))   # guards, then sites in apply order (mov before the branch)
out=['/* LOCAL design pb4992_v1 (2026-12-12), og-30p/pb4992/gen.py: libmpr 0x10cda0 mov w0,#0x1e00 -> #0x1380; 0x10cdac cmp -> b 0x10ce5c.',
     '   4992-wide clips get the 3840 branch\'s stream properties. Uses the level 19/20 code of readcheck.c (Arcane Lantern, GPL-3.0-only). */',
     '#define MP_DESIGN "pb4992_v1"','#define MP_LM_ORDERED 1','#define MP_AV_FIRST 0x381000UL','#define MP_AV_BYTES 0x3000UL',
     'struct mp_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };','static const struct mp_site mp_av[] = {','};',
     'static const struct mp_site mp_lm[] = {']
out+=['    { 0x%x, %d, %d, { %s }, { %s } },'%(o,n,k,b(s),b(c)) for o,n,k,s,c in rows]+['};']
open('expected_mp_pb4992_v1.h','w').write('\n'.join(out)+'\n')
# classifier check: run 0x10ccec stock and patched for each width and rate seen in the function
from unicorn import *; from unicorn.arm64_const import *
def cls(img,w,r):
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM); u.mem_map(0,(len(img)+0xfff)&~0xfff); u.mem_write(0,img)
    u.reg_write(UC_ARM64_REG_W1,w); u.reg_write(UC_ARM64_REG_W3,r); u.reg_write(UC_ARM64_REG_LR,0x10)
    u.emu_start(0x10ccec,0x10,count=100); return u.reg_read(UC_ARM64_REG_W0)
P=bytearray(L)
for o,a,c in S: P[o:o+4]=bytes.fromhex(c)
rates=[0x180000,0x190000,0x1df853,0x17f9dc,0x320000,0x3bf0a6,0x640000]
ok=True
for w in (1920,3840,4096,4992,5760,7680):
    st=[cls(L,w,r) for r in rates]; pt=[cls(bytes(P),w,r) for r in rates]
    print(w,'stock',[hex(x) for x in st],'patched',[hex(x) for x in pt])
    if w in (1920,3840,4096,5760): ok&=st==pt
ok&=[cls(bytes(P),4992,r) for r in rates]==[cls(L,3840,r) for r in rates]
ok&=all(cls(bytes(P),7680,r)==0 for r in rates)
print('CLASSIFIER OK' if ok else 'CLASSIFIER FAIL')
