REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import struct,sys
cp=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read(); BASE=0x108000
T={0x14:(0xC983A8,20),0x24:(0xC98600,28),0x28:(0xC98948,12),0x2C:(0xC98AB0,24),0x30:(0xC98D80,24),0x3C:(0xC99050,16),0x1C:(0xC99230,28),
   0x34:(0xD95AAC,38),0x38:(0xD95F20,38),0x20:(0xD96394,14),0x44:(0xD96538,18)}
ids=struct.unpack_from('<30I',cp,0xC98330-BASE)
cm=struct.unpack_from('<30I',cp,0xfb401c-BASE)
def row(t,i):
    a,n=T[t]; o=a+i*n; return o,cp[o-BASE:o-BASE+n]
sel=[int(x,16) for x in sys.argv[1:]] or ids
for t in sorted(T):
    a,n=T[t]; print('table +%#x at %#x rowbytes %d' % (t,a,n))
    for i,m in enumerate(ids):
        if m not in sel: continue
        o,r=row(t,i)
        print('  %#06x i%2d col%2d @%#x %s' % (m,i,cm[i],o,' '.join('%5d'%x for x in struct.unpack('<%dH'%(n//2),r))))
