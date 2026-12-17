import open_gate_apply as a
import sys,json
c,R,osn=a.one_session_modules()
S='og5376n880ntsc_v1'
E='ogfile5376_30_v1'
pins=json.loads((a.HERE/'og5376pins.json').read_text())
for name,levels in pins.items():
    R.DESIGN_LIBS[name]={int(k):tuple(v) for k,v in levels.items()}
steps=[a.BASE[0],(5,S,R.DESIGN_LIBS[S][5][1],'level56','NTSC 30p full height'),(16,'og5376cp_v1',R.DESIGN_LIBS['og5376cp_v1'][16][1],'level1617','5376x3584 scaler'),(19,E,R.DESIGN_LIBS[E][19][1],'level1920','5376x3584 30p'),a.LCD_32,a.CYCLE_V7]
expected=[[13, 'dmmwb4688_v1', '938f9baf7d9d77a4163cc3568341614e1023dea1a4c4210bc85975ae437a6009'], [5, 'og5376n880ntsc_v1', 'b12f088b801decb16b67422e27132e5ed7698a54acdb0af98e7b27ee7f7ed8d3'], [16, 'og5376cp_v1', '1cf81a07ba435355fea946f3af312f1af7bfe81ff19c61cfd6afb4bd5a5bb45d'], [19, 'ogfile5376_30_v1', '87bc130ff03a49237074c1d85e2ea1dfbe1799b4ccfe39c787c4160f5abd37d6'], [16, 'lcdfill_v2', '1393e38434ac21b2f1050cde5534fb06feed459bd9c837e0d5d69a0a0bd2f22c'], [19, 'lcdcycle_v7', '306b255606bd39454785e40e9244ab004db6646d362f524eb6c45008fbe748ae']]
if [list(t[:3]) for t in steps]!=expected: raise SystemExit('Plan mismatch')
a.check_libraries(steps)
ad=osn.DesignAdapter(R,c)
libs=osn.libraries(steps,ad)
good,bad=osn.selftest(steps,libs,ad)
print('Experimental C: 5376x3584 -> 5376x3584. Offline checks:',len(good),bad)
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

