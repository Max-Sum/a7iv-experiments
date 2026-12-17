"""Additional consistency tests for the inferred A7 IV records. Based on Arcane Lantern https://github.com/ArcaneLantern."""
from fit4992 import *
width=int(sys.argv[1]) if len(sys.argv)>1 else 4992
assert width in (4992,5376)
target=dict(wm.params(width,width*2//3),seam=22)
d=json.load(open(f'designs/og{width}n880ntsc_v1.json'))
p=d['summary']['params']
assert p==target
l,r=rows(d)
w,h=p['W'],p['H']
assert w%128==h%64==0 and w*2==3*h and w*h*5//4<30824400
assert p['hstep']==p['vstep']==round(7008*4096/w)
assert p['L_cols']+p['R_cols']==w
for s,b in zip('LR',(l,r)):
    for o,k in wm.ANCH[s].items():assert word(b,o)==p[k]
    assert p[s+'_out']==p[s+'_cols']+p['seam']+p['colpad']
    assert p[s+'_phase']+(p[s+'_out']-1)*p['hstep'] < p[s+'_srcw']*4096
    assert word(b,0x7fc)==p[s+'_cols']+2*p['seam']
    assert word(b,0x1ac)==w//8
assert p['L_srcw']+32<=p['L_read']
assert p['R_src']+p['R_srcw']==7032
assert p['R_read_start']+p['R_read_w']==7040
assert p['v_phase']+(p['Nout']-1)*p['vstep']<4688*4096
assert p['L_phase']+(p['L_cols']+p['colpad'])*p['hstep']==p['R_src']*4096+p['R_phase']+p['seam']*p['hstep']
for i in range(4,len(samples)):
    assert p['L_read']==samples[i][1]['L_read']
for s,b in zip('LR',(l,r)):
    for o in (0x328,0x32a,0x3b8,0x948,0x94a,0x94c,0x94e,0x950,0x952):
        assert word(b,o)==word(samples[0][0]['LR'.index(s)],o)
print('Q12 seam, source bounds, alignment, history, buffer capacity and A7 IV-specific words passed')
