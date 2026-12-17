import open_gate_apply as a
import sys,json
c,R,osn=a.one_session_modules()
S='og4992n880ntsc_v1'
E='ogfile4992_30_v1'
pins=json.loads((a.HERE/'og4992pins.json').read_text())
for name,levels in pins.items():
    R.DESIGN_LIBS[name]={int(k):tuple(v) for k,v in levels.items()}
steps=[a.BASE[0],(5,S,R.DESIGN_LIBS[S][5][1],'level56','NTSC 30p full height'),(16,'og4992cp_v1',R.DESIGN_LIBS['og4992cp_v1'][16][1],'level1617','4992x3328 scaler'),(19,E,R.DESIGN_LIBS[E][19][1],'level1920','4992x3328 30p'),a.LCD_32,a.CYCLE_V7]
expected=[[13, 'dmmwb4688_v1', '938f9baf7d9d77a4163cc3568341614e1023dea1a4c4210bc85975ae437a6009'], [5, 'og4992n880ntsc_v1', 'e98f80cc6e0121fcfe979c1555cc66653334be01a342a9ea9e0892b92f11734d'], [16, 'og4992cp_v1', '5ea8031baf36a9abf8240438969d143f467df1b04cc8cf6056c4bf4a890e0e90'], [19, 'ogfile4992_30_v1', 'e2d4c56fed9dec003c1c5ae113ffba3a2feee3df9ded5b858d0037cf098804b7'], [16, 'lcdfill_v2', '1393e38434ac21b2f1050cde5534fb06feed459bd9c837e0d5d69a0a0bd2f22c'], [19, 'lcdcycle_v7', '306b255606bd39454785e40e9244ab004db6646d362f524eb6c45008fbe748ae']]
if [list(t[:3]) for t in steps]!=expected: raise SystemExit('Plan mismatch')
a.check_libraries(steps)
ad=osn.DesignAdapter(R,c)
libs=osn.libraries(steps,ad)
good,bad=osn.selftest(steps,libs,ad)
print('Experimental B: 4992x3328 -> 4992x3328. Offline checks:',len(good),bad)
if bad: raise SystemExit(1)
if sys.argv[1]=='apply':
    a.one_session_apply(steps,'6.02','NTSC',a.last_result_sha())
elif sys.argv[1] in ('read','encoder'):
    level,S=(18,E) if sys.argv[1]=='encoder' else (8,S)
    R.DESIGN_LIBS[S]={int(k):tuple(v) for k,v in pins[S].items()}
    sys.argv=['ct6_level1_run.py','--level',str(level),'--design',S,'--go','--firmware-shown','6.02','--library-sha256',pins[S][str(level)][1]]
    clear=a.last_result_sha()
    if clear: sys.argv.extend(['--clear-result',clear])
    R.main()

