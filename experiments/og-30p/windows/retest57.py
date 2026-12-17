import open_gate_apply as a
import sys,json
c,R,osn=a.one_session_modules()
S='og57n880ntsc_v1'
E='ogfile57r300m1_30_v1'
pins=json.loads((a.HERE/'og57pins.json').read_text())
for name,levels in pins.items():
    R.DESIGN_LIBS[name]={int(k):tuple(v) for k,v in levels.items()}
steps=[a.BASE[0],(5,S,R.DESIGN_LIBS[S][5][1],'level56','NTSC 30p full height'),a.OUT_57,(19,E,R.DESIGN_LIBS[E][19][1],'level1920','5760x3840 30p'),a.LCD_32,a.CYCLE_V7]
a.check_libraries(steps)
ad=osn.DesignAdapter(R,c)
libs=osn.libraries(steps,ad)
good,bad=osn.selftest(steps,libs,ad)
print('session checks',good,bad)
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

