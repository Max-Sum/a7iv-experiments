REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from struct import unpack_from
f=open(f'{REPO}/firmware/plain.bin','rb');f.seek(0x2b192000);d=f.read(0xc000)
# unit type map records 16 bytes {ut,?,key,?}
keys={}
for off in range(0x9000,0xb800,4):
  ut,a,key,b=unpack_from('<4I',d,off)
  if ut in (0x369,0x36a,0x498,0x57f) and b==0xffffffff:
    print('map',hex(off),hex(ut),a,hex(key));keys[key]=ut
for key,ut in keys.items():
  for off in range(0,0xb000,4):
    if unpack_from('<I',d,off)[0]==key and off+8<=len(d):
      k0,k1,sz,fl,r=unpack_from('<5I',d,off-4)
      if k0<16 and sz>4096: print(' ut',hex(ut),'rec',hex(off-4),k0,hex(k1),sz,hex(fl),r)
