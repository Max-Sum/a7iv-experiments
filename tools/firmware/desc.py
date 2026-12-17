REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import struct,json,re,collections
b=open(f'{REPO}/firmware/av-cam.carved.bin','rb').read()
B0=0x383c0c-5*0x90
def desc(n): o=B0+n*0x90; return o,struct.unpack_from('<36I',b,o)
VALID=[n for n in range(0,800) if desc(n)[1][11]==0xffffffff]
D=f'{REPO}/kit/windows/tools/modding/designs/'
def patched(name):
    s=set()
    for p in json.load(open(D+name+'.json'))['patches']:
        m=re.search(r'descriptor #(\d+)',p['note'])
        if m: s.add(int(m.group(1)))
    return s
