"""Unicorn check of the ntscmix_v1 cave getter and patched getter entry, against appFw.so text."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import json, struct
from unicorn import *
from unicorn.arm64_const import *
raw=open(f'{REPO}/firmware/appFw.so','rb').read()
d=json.load(open('designs/ntscmix_v1.json'))
img=bytearray(raw[:0x50bc000])
for p in d['patches']:
    a=int(p['va'],16); n=bytes.fromhex(p['new']); img[a:a+len(n)]=n
PRM=0x7fcd000; FMT=0x7fcdd20+0x1d1b0; NT=0x7fcdd20+0x35828
mu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
mu.mem_map(0,0x50bc000,UC_PROT_READ|UC_PROT_EXEC); mu.mem_write(0,bytes(img))
mu.mem_map(0x7fc0000,0x80000); mu.mem_map(0x10000000,0x10000)
RET=0x10000000
fails=0; n=0
for real in (0,1):
  for fmt in range(4,13):
    for fps in range(0,8):
        mu.mem_write(FMT,struct.pack('<I',fmt))
        for off in (0x228,0x250,0x278,0x2a0,0x2c8): mu.mem_write(0x7fcdd20+0x1d000+off,struct.pack('<I',0xdead))
        if 6<=fmt<=10: mu.mem_write(0x7fcdd20+0x1d000+0x228+(fmt-6)*0x28,struct.pack('<I',fps))
        mu.mem_write(NT,struct.pack('<I',real))
        regs={r:0x1111*(i+1) for i,r in enumerate(range(UC_ARM64_REG_X1,UC_ARM64_REG_X1+28)) if r not in ()}
        for r,v in regs.items(): mu.reg_write(r,v)
        mu.reg_write(UC_ARM64_REG_SP,0x1000f000); mu.reg_write(UC_ARM64_REG_LR,RET)
        mu.reg_write(UC_ARM64_REG_NZCV,0x60000000)
        mu.emu_start(0x290a420,RET,count=200)
        x0=mu.reg_read(UC_ARM64_REG_X0); val=struct.unpack('<I',mu.mem_read(x0,4))[0]
        exp_pal = real==1 or (6<=fmt<=10 and fps in (1,3,6))
        ok = val==(1 if exp_pal else 0) and x0 in (NT,0x3e80548) and (x0==NT if not exp_pal else True)
        ok &= all(mu.reg_read(r)==v for r,v in regs.items() if r!=UC_ARM64_REG_X0)
        ok &= mu.reg_read(UC_ARM64_REG_SP)==0x1000f000 and mu.reg_read(UC_ARM64_REG_NZCV)==0x60000000
        n+=1
        if not ok: fails+=1; print('FAIL real',real,'fmt',fmt,'fps',fps,hex(x0),val)
# ret_true
mu.reg_write(UC_ARM64_REG_LR,RET); mu.emu_start(0x50bbaf0,RET,count=5); assert mu.reg_read(UC_ARM64_REG_X0)&0xffffffff==1
# a patched thunk reaches ret_true
mu.reg_write(UC_ARM64_REG_X0,0); mu.reg_write(UC_ARM64_REG_LR,RET); mu.emu_start(0x1c9df2c,RET,count=5); assert mu.reg_read(UC_ARM64_REG_X0)&0xffffffff==1
print('cases',n,'fails',fails)
