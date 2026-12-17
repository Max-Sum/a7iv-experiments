REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,re,struct,pickle
from capstone import *
B=0x108000
d=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read()
pairs=pickle.load(open('work/cp_pairs.pkl','rb'))
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
for p in sys.argv[1:]:
  for m in re.finditer(re.escape(p.encode()),d):
    t=B+m.start()
    out=[]
    for st in (t-0x2000,t-0x2000+2):
      for i in md.disasm(d[st-B:t-B],st):
        if i.mnemonic.startswith('adr'):
            imm=int(i.op_str.split('#')[-1],16)
            tgt=((i.address+4)&~3)+imm
            if i.op_str.count('-'): tgt=((i.address+4)&~3)-abs(imm)
            if tgt==t: out.append(hex(i.address))
    print(p,hex(t),'adr',sorted(set(out)),'mw',[hex(x) for x in pairs.get(t,[])],'lit',[hex(B+x.start()) for x in re.finditer(re.escape(struct.pack('<I',t)),d)])
