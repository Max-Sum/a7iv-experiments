"""Build offline experiment manifests. Based on Arcane Lantern https://github.com/ArcaneLantern GPL-3.0-only."""
from pathlib import Path
import hashlib,json
import gen30 as g
pins=json.load(open('libs/SHA256SUMS.json'))
for label,sensor,scaler,encoder,front,output in [
    ('A','og57n880ntsc_v1','outsz2560_v1','ogfile2560_hs_s_30_v1',[5760,3840],[3840,2560]),
    ('C','og5376n880ntsc_v1','og5376cp_v1','ogfile5376_30_v1',[5376,3584],[5376,3584]),
    ('B','og4992n880ntsc_v1','og4992cp_v1','ogfile4992_30_v1',[4992,3328],[4992,3328])]:
    stages=[]
    for level,name in [(13,'dmmwb4688_v1'),(5,sensor),(16,scaler),(19,encoder),(16,'lcdfill_v2'),(19,'lcdcycle_v7')]:
        f=Path('libs',f'{name}_L{level}.so')
        if not f.exists():f=Path(g.HELP,f'libJit_level{level}_{name}.so')
        digest=hashlib.sha256(f.read_bytes()).hexdigest()
        if f.name in pins:assert digest==pins[f.name]
        if f.parent==Path(g.HELP):assert digest in (f.parent.parent/'open_gate_apply.py').read_text()
        stages.append(dict(level=level,design=name,sha256=digest))
    plan=dict(status='offline only; unverified on hardware',front_end=front,output=output,steps=stages)
    Path('libs',f'isolation_{label}.json').write_text(json.dumps(plan,indent=2)+'\n')
