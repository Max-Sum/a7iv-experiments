"""Local experimental build based on Arcane Lantern https://github.com/ArcaneLantern GPL-3.0-only."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from pathlib import Path
import json,zipfile,hashlib
plan=json.load(open('libs/isolation_C.json'))
steps=[[s['level'],s['design'],s['sha256']] for s in plan['steps']]
src=Path('windows/run_isolation_A.py').read_text()
src=src[:src.index('expected=')]+'expected='+repr(steps)+'\n'+src[src.index('if [list'):]
src=src.replace('og57n880ntsc','og5376n880ntsc').replace('ogfile2560_hs_s','ogfile5376').replace('og30pins','og5376pins')
src=src.replace("pins[S]=json.loads((a.HERE/'og57pins.json').read_text())[S]\n",'').replace("a.OUT_2560","(16,'og5376cp_v1',R.DESIGN_LIBS['og5376cp_v1'][16][1],'level1617','5376x3584 scaler')")
src=src.replace('Plan A: 5760x3840','Experimental C: 5376x3584').replace('3840x2560','5376x3584')
Path('windows/run_isolation_C.py').write_text(src)
pins={}
with zipfile.ZipFile('libs/kit5376.zip','w',8) as z:
 for f in sorted(Path('libs').glob('og*5376*_L*.so')):
    name,l=f.stem.rsplit('_L',1)
    lib=f'libJit_level{l}_{name}.so'
    digest=hashlib.sha256(f.read_bytes()).hexdigest()
    pins.setdefault(name,{})[l]=[lib,digest]
    z.write(f,'helper/'+lib)
 for l,n,h in steps:
    if '5376' in n:assert pins[n][str(l)][1]==h
 for n in pins:z.write('designs/'+n+'.json',n+'.json')
 z.writestr('og5376pins.json',json.dumps(pins))
 z.write('windows/run_isolation_C.py','run_isolation_C.py')
 z.write(f'{REPO}/tools/clip/verify_take.py','verify_take.py')
