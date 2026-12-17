REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,struct,re,pickle
B=0x108000
d=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read()
pairs=pickle.load(open('work/cp_pairs.pkl','rb'))
for p in sys.argv[1:]:
    for m in re.finditer(re.escape(p.encode()),d):
        s=m.start()
        while s>0 and d[s-1]!=0 and s>m.start()-200: s-=1
        a=B+s
        lits=[hex(B+x.start()) for x in re.finditer(re.escape(struct.pack('<I',a)),d)]
        print(hex(a),repr(d[s:s+90].split(b'\0')[0]),'lit',lits,'mw',[hex(x) for x in pairs.get(a,[])])
