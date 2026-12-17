# LOCAL 2026-12-12: 4992 in-camera playback test. pb4992_v1: libmpr 0x10cda0/0x10cdac, width 4992 takes the 3840 branch.
# python pb4992.py test | read | apply | undo   (pb57map_v1 must be undone first: pb57.py undo)
import open_gate_apply as a
import sys
c,R,osn=a.one_session_modules()
E='pb4992_v1'
R.DESIGN_LIBS[E]={18:('libJit_level18_pb4992_v1.so','e4e05f618cba708f0e7b54239836047377c929283f91cca0dc5f1ef71c0d92de'),
                  19:('libJit_level19_pb4992_v1.so','fca68fe3772e1170248155c3ed22a5a78db4444a3c697cef59ccc97bc0355617'),
                  20:('libJit_level20_pb4992_v1.so','fa1db78f92ec07dd5d40694cf5e5c4f9269b7e4ce6b717c45edac6099aa61d52')}
L={'read':18,'apply':19,'undo':20}
mode=sys.argv[1]
if mode=='test':
    for lv in (18,19,20):
        steps=[(lv,E,R.DESIGN_LIBS[E][lv][1],'level1920','4992 playback map (libmpr 0x10cda0/0x10cdac)')]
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
