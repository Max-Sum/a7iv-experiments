import sys
from capstone import *
B=int(sys.argv[2],16) if len(sys.argv)>2 and sys.argv[2] else 0x108000
f=sys.argv[1]
d=open(f,'rb').read()
a=int(sys.argv[3],16); n=int(sys.argv[4],16)
mode=sys.argv[5] if len(sys.argv)>5 else 'thumb'
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB) if mode=='thumb' else Cs(CS_ARCH_ARM64,CS_MODE_ARM)
for i in md.disasm(d[a-B:a-B+n],a):
    print(hex(i.address),i.mnemonic,i.op_str)
