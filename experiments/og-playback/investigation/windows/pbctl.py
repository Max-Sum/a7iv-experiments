# LOCAL 2026-12-12: control for the 5.7K playback test. pb57ctl_v1: libmpr 0x10cd50 3840 compare -> 3841 (3840-wide clips unplayable).
# python pbctl.py test | read | apply | undo
import open_gate_apply as a
import sys
c,R,osn=a.one_session_modules()
E='pb57ctl_v1'
R.DESIGN_LIBS[E]={18:('libJit_level18_pb57ctl_v1.so','74c81c2e9943884eaa0a7406052c6990d9957688e3408caaeeabc2e0e42b074f'),
                  19:('libJit_level19_pb57ctl_v1.so','755f8e4b6007e6da370aa63269bc01beb82a706e1ba8865638c3123d6c3452c4'),
                  20:('libJit_level20_pb57ctl_v1.so','7c54f4edc85df61f1cd7dcdf213ac85af6824bb0b2651c42932c700a548954c9')}
mode=sys.argv[1]
if mode=='test':
    for lv in (18,19,20):
        steps=[(lv,E,R.DESIGN_LIBS[E][lv][1],'level1920','control: 3840 unplayable')]
        a.check_libraries(steps); ad=osn.DesignAdapter(R,c); libs=osn.libraries(steps,ad)
        good,bad=osn.selftest(steps,libs,ad); print('level',lv,'checks',len(good),'bad',bad)
        if bad: raise SystemExit(1)
else:
    lv={'read':18,'apply':19,'undo':20}[mode]
    sys.argv=['ct6_level1_run.py','--level',str(lv),'--design',E,'--go','--firmware-shown','6.02','--library-sha256',R.DESIGN_LIBS[E][lv][1]]
    clear=a.last_result_sha()
    if clear: sys.argv.extend(['--clear-result',clear])
    R.main()