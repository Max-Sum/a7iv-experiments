import open_gate_apply as a
import sys,json
if 'apply' in sys.argv[1:]:
    raise SystemExit('5088x3392 disabled after image corruption and CAM_VD_SEQUENCE fault. No settings sent.')
c,R,osn=a.one_session_modules()
S='og57n880ntsc_v1'
E='ogfile51_30_v1'
pins=json.loads((a.HERE/'og51pins.json').read_text())
for name,levels in pins.items():
    R.DESIGN_LIBS[name]={int(k):tuple(v) for k,v in levels.items()}
steps=[a.BASE[0],(5,S,R.DESIGN_LIBS[S][5][1],'level56','NTSC 30p full height'),(16,'og51cp_v1',R.DESIGN_LIBS['og51cp_v1'][16][1],'level1617','5088x3392 output'),(19,E,R.DESIGN_LIBS[E][19][1],'level1920','5088x3392 30p'),a.LCD_32,a.CYCLE_V7]
a.check_libraries(steps)
ad=osn.DesignAdapter(R,c)
libs=osn.libraries(steps,ad)
good,bad=osn.selftest(steps,libs,ad)
print('session checks',good,bad)
if bad: raise SystemExit(1)
if sys.argv[1]=='apply':
    a.one_session_apply(steps,'6.02','NTSC',a.last_result_sha())
elif sys.argv[1]=='read':
    R.DESIGN_LIBS[S]={int(k):tuple(v) for k,v in pins[S].items()}
    sys.argv=['ct6_level1_run.py','--level','8','--design',S,'--go','--firmware-shown','6.02','--library-sha256',pins[S]['8'][1]]
    clear=a.last_result_sha()
    if clear: sys.argv.extend(['--clear-result',clear])
    R.main()
