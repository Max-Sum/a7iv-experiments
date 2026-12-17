# LOCAL 2026-12-12: 5.7K in-camera playback test. pb57map_v1: libmpr 0x10cda0 width compare 7680 -> 5760 (stream property 0x3b).
# python pb57.py test | read | apply | undo
import open_gate_apply as a
import sys,json
c,R,osn=a.one_session_modules()
E='pb57map_v1'
pins=json.loads((a.HERE/'pb57pins.json').read_text())
R.DESIGN_LIBS[E]={int(k):tuple(v) for k,v in pins[E].items()}
L={'read':18,'apply':19,'undo':20}
mode=sys.argv[1]
if mode=='test':
    for lv in (18,19,20):
        steps=[(lv,E,R.DESIGN_LIBS[E][lv][1],'level1920','5.7K playback map (libmpr 0x10cda0)')]
        a.check_libraries(steps)
        ad=osn.DesignAdapter(R,c)
        libs=osn.libraries(steps,ad)
        good,bad=osn.selftest(steps,libs,ad)
        print('level',lv,'session checks',good,bad)
        if bad: raise SystemExit(1)
else:
    lv=L[mode]
    sys.argv=['ct6_level1_run.py','--level',str(lv),'--design',E,'--go','--firmware-shown','6.02','--library-sha256',R.DESIGN_LIBS[E][lv][1]]
    clear=a.last_result_sha()
    if clear: sys.argv.extend(['--clear-result',clear])
    R.main()