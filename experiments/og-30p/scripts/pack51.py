REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import json,hashlib,zipfile,base64,pathlib
P=pathlib.Path
pins={}
with zipfile.ZipFile('libs/kit51.zip','w',8) as z:
 for f,h in json.load(open('libs/SHA256SUMS51.json')).items():
    if '57n880' not in f and '51' not in f:continue
    name,l=f[:-3].rsplit('_L',1)
    lib=f'libJit_level{l}_{name}.so'
    b=(P('libs')/f).read_bytes()
    assert hashlib.sha256(b).hexdigest()==h
    pins.setdefault(name,{})[l]=[lib,h]
    z.writestr('helper/'+lib,b)
 for n in pins:
    d=json.load(open('designs/'+n+'.json'))
    if '57n880' in n:d['summary']=json.load(open(f'{REPO}/kit/windows/tools/modding/designs/og57n880_v1.json'))['summary']
    z.writestr(n+'.json',json.dumps(d))
 z.writestr('og51pins.json',json.dumps(pins))
 z.write('windows/run51.py','run51.py')
 z.write(f'{REPO}/tools/clip/verify_take.py','verify_take.py')
