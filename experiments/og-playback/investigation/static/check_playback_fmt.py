REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from unicorn import *
from unicorn.arm64_const import *
import struct
d=open(f'{REPO}/firmware/av-cam.carved.bin','rb').read()
mu=Uc(UC_ARCH_ARM64,UC_MODE_ARM);mu.mem_map(0,len(d));mu.mem_write(0,d)
H=0x20000000;mu.mem_map(H,0x100000)
THIS=H;OUT=H+0x40000;SP=H+0x60000;ARG=H+0x70000;PRM=H+0x71000
def sel(bitdepth,w,h,mode=0):
  mu.mem_write(H,b'\0'*0x80000)
  mu.mem_write(THIS+0x26930,struct.pack('<I',mode))
  mu.mem_write(ARG+0x10,struct.pack('<Q',PRM))
  mu.mem_write(PRM+0x48,struct.pack('<I',bitdepth))
  mu.mem_write(PRM+0x5c,struct.pack('<HH',w,h))
  for r,v in [(UC_ARM64_REG_X0,THIS),(UC_ARM64_REG_X1,OUT),(UC_ARM64_REG_X2,OUT+0x100),(UC_ARM64_REG_X3,ARG),(UC_ARM64_REG_SP,SP)]:mu.reg_write(r,v)
  mu.emu_start(0x20fb64,0x20fc50,count=100)
  return mu.mem_read(OUT+0x29,1)[0]
for bd in (0,1):
  for w,h in [(3840,2160),(5760,3840),(7680,4320),(8192,4320)]:
    print('bitdepth',bd,f'{w}x{h}','OutputFormat',hex(sel(bd,w,h)))
print('mode 0x11 ->',hex(sel(1,5760,3840,0x11)))
