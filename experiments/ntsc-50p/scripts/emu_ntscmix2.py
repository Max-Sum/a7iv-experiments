REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import json, struct
from unicorn import *
from unicorn.arm64_const import *
from capstone import *
raw=open(f'{REPO}/firmware/appFw.so','rb').read()
d=json.load(open('designs/ntscmix_v2.json'))
img=bytearray(raw[:0x50bc000])
for p in d['patches']:
    a=int(p['va'],16); n=bytes.fromhex(p['new']); img[a:a+len(n)]=n
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
# 1) the instruction after each patched ldrb overwrites x0 and does not read x16/x17/flags
for p in json.load(open('work/dis_fps.json')):
    i=next(md.disasm(raw[p['ldrb']+4:p['ldrb']+8],p['ldrb']+4))
    assert i.mnemonic=='mov' and i.op_str=='x0, x19', (hex(p['ldrb']),i.mnemonic,i.op_str)
mu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
mu.mem_map(0,0x50bc000,UC_PROT_READ|UC_PROT_EXEC); mu.mem_write(0,bytes(img))
mu.mem_map(0x7fc0000,0x80000); mu.mem_map(0x10000000,0x10000)
FMT=0x7fcdd20+0x1d1b0; NT=0x7fcdd20+0x35828; META=0x10008000; RET=0x10000000
n=f=0
for real in (0,1):
  for curfps in (0,1,4):          # current S4K frame rate: 60 (NTSC), 50 (PAL), 24 (NTSC)
    for v in range(7):
      for flag in (0,1):
        mu.mem_write(FMT,struct.pack('<I',7)); mu.mem_write(0x7fcdd20+0x1d250,struct.pack('<I',curfps)); mu.mem_write(NT,struct.pack('<I',real))
        mu.mem_write(META,bytes(0x40)); mu.mem_write(META+0x15+v,bytes([flag]))
        mu.reg_write(UC_ARM64_REG_X0,META); mu.reg_write(UC_ARM64_REG_X19,0x1919); mu.reg_write(UC_ARM64_REG_X1,0x11); mu.reg_write(UC_ARM64_REG_X2,0x22)
        mu.reg_write(UC_ARM64_REG_SP,0x1000f000); mu.reg_write(UC_ARM64_REG_LR,RET)
        mu.emu_start(0x50bbb00+8*v,RET,count=300)
        cur_pal = real==1 or curfps in (1,3,6)
        opt_pal = v in (1,3,6)
        exp = flag if (opt_pal==cur_pal) else 0
        got=mu.reg_read(UC_ARM64_REG_X20)&0xffffffff
        ok = got==exp and mu.reg_read(UC_ARM64_REG_X19)==0x1919 and mu.reg_read(UC_ARM64_REG_X1)==0x11 and mu.reg_read(UC_ARM64_REG_X2)==0x22 and mu.reg_read(UC_ARM64_REG_SP)==0x1000f000
        n+=1; f+= (not ok)
        if not ok: print('FAIL',real,curfps,v,flag,got,exp)
print('dis cases',n,'fails',f)
