"""Find adrp+add references in work/ap.asm to strings containing the given substrings."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys,re
raw=open(f'{REPO}/firmware/appFw.so','rb').read()
targets={}
for s in sys.argv[1:]:
    for m in re.finditer(re.escape(s.encode()),raw):
        st=m.start()
        while st>0 and raw[st-1]!=0: st-=1
        targets[st]=raw[st:raw.index(b'\0',st)].decode('latin1')
want={}
for t in targets: want.setdefault(t&~0xfff,{})[t&0xfff]=t
pages={}
hits=[]
for line in open('work/ap.asm'):
    p=line.split(' ',2)
    if len(p)<3: continue
    if p[1]=='adrp':
        r,imm=p[2].split(', #'); v=int(imm.strip(),16)
        if v in want: pages[r]=(v,int(p[0],16))
        else: pages.pop(r,None)
    elif p[1]=='add' and pages:
        ops=[x.strip() for x in p[2].split(',')]
        if len(ops)==3 and ops[1] in pages and ops[2].startswith('#'):
            v,at=pages[ops[1]]
            lo=int(ops[2][1:],16)
            if lo in want[v] and int(p[0],16)-at<0x40: hits.append((p[0],targets[want[v][lo]]))
for h in hits: print(h[0],h[1][:110])
