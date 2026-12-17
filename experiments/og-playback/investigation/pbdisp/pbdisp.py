# LOCAL 2026-12-12: 5.7K playback display test. pb57disp_v1: av-cam 0x1108a8 (8K playback format request -> QFHD). Level 29 apply, 30 put back.
# Run after pb57.py apply. python pbdisp.py test | apply | undo
import open_gate_apply as a
import sys
c,R,osn=a.one_session_modules()
E='pb57disp_v1'
R.DESIGN_LIBS[E]={29:('libJit_level29_pb57disp_v1.so','52a29f66d9bf34ddbff19e28b658e3734e1b2e671a016ff0bfe5695f77d3ce71'),
                  30:('libJit_level30_pb57disp_v1.so','9607f822fb51457ca72af8ab1be52900d4f87d3a4739933475c9de075c35aa63')}
R.LIBS.setdefault(29,R.DESIGN_LIBS[E][29]); R.LIBS.setdefault(30,R.DESIGN_LIBS[E][30])   # levels 29/30 are not in the runner's choice list
mode=sys.argv[1]
if mode=='test':
    sys.argv=['ct6_level1_run.py','--level','29','--design',E,'--selftest']
else:
    lv={'apply':29,'undo':30}[mode]
    sys.argv=['ct6_level1_run.py','--level',str(lv),'--design',E,'--go','--firmware-shown','6.02','--library-sha256',R.DESIGN_LIBS[E][lv][1]]
    clear=a.last_result_sha()
    if clear: sys.argv.extend(['--clear-result',clear])
R.main()
