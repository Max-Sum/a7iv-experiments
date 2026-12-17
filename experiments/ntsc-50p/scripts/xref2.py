REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct,re
B=0x108000
d=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read()
def enc(imm,top):
    i=(imm>>11)&1; imm4=imm>>12; imm3=(imm>>8)&7; imm8=imm&0xff
    return 0xf240|(top<<7)|(i<<10)|imm4,(imm3<<12)|imm8
# index all movw/movt pairs once
import array
hw=array.array('H',d[:len(d)//2*2])
movw={}  # (rd,imm)->list
pairs={}
n=len(hw)
for idx in range(n-1):
    h=hw[idx]
    if (h&0xfbf0)==0xf240:
        w=hw[idx+1]
        if w&0x8000: continue
        imm=((h&0xf)<<12)|(((h>>10)&1)<<11)|(((w>>12)&7)<<8)|(w&0xff); rd=(w>>8)&0xf
        for k in range(2,14):
            if idx+k+1>=n: break
            h2=hw[idx+k]
            if (h2&0xfbf0)==0xf2c0:
                w2=hw[idx+k+1]
                if ((w2>>8)&0xf)==rd:
                    hi=((h2&0xf)<<12)|(((h2>>10)&1)<<11)|(((w2>>12)&7)<<8)|(w2&0xff)
                    pairs.setdefault((hi<<16)|imm,[]).append(B+idx*2); break
import pickle; pickle.dump(pairs,open('work/cp_pairs.pkl','wb'))
print(len(pairs))
