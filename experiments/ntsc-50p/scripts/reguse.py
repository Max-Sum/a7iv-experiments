"""Print instructions using REG as a memory base after ADDR until ret. usage: reguse.py ADDR REG [ADDR REG ...]"""
import sys,re
pairs=list(zip(sys.argv[1::2],sys.argv[2::2]))
targets={int(a,16):r for a,r in pairs}
lines=None
import itertools
f=open('work/ap.asm')
active={}
for line in f:
    a=int(line.split(' ',1)[0],16)
    if a in targets: active[a]=(targets[a],0); print('==',hex(a),targets[a])
    for k,(r,n) in list(active.items()):
        p=line.split(' ',2); ops=p[2] if len(p)>2 else ''
        if '[%s'%r in ops: print('  ',line.strip())
        if p[1]=='ret' or n>600 or re.match(r'\s*%s,'%r,ops) and not p[1].startswith(('str','cmp','cbz','cbnz','tst')) and n>1: del active[k]; continue
        active[k]=(r,n+1)
    if not active and a>max(targets): break
