REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from unicorn import *
from unicorn.arm64_const import *
d=open(f'{REPO}/firmware/av-cam.carved.bin','rb').read()
BASE=0;SZ=(len(d)+0xfff)&~0xfff
mu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
mu.mem_map(BASE,SZ);mu.mem_write(0,d)
mu.mem_map(0x10000000,0x10000);STK=0x1000f000
RET=0x10000000
def stride(fmt,w):
  mu.reg_write(UC_ARM64_REG_SP,STK);mu.reg_write(UC_ARM64_REG_X0,0x10000100)
  mu.reg_write(UC_ARM64_REG_X1,fmt);mu.reg_write(UC_ARM64_REG_X2,w)
  mu.reg_write(UC_ARM64_REG_LR,RET)
  mu.emu_start(0x23532c,RET,count=200)
  return mu.reg_read(UC_ARM64_REG_W0) if mu.reg_read(UC_ARM64_REG_PC)==RET else None
pools={'0x36a':3317760,'0x369':13271040,'0x498':30824400}
def ut(w,h):
  p=w*h
  return '0x36a' if p<0x21c001 else ('0x369' if p<0x870001 else '0x498')
for name,fmt in [('8-bit  fmt 0xa',0xa),('10-bit fmt 0xe',0xe),('10-bit 8K fmt 0xd',0xd)]:
  for w,h in [(1920,1080),(3840,2160),(4096,2160),(5760,3840),(7680,4320)]:
    s=stride(fmt,w);need=s*h;u=ut(w,h)
    print(f'{name:18} {w}x{h} stride={s} need={need:,} unit={u} pool={pools[u]:,} margin={pools[u]-need:+,}')
