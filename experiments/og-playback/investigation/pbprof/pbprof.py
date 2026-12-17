# LOCAL 2026-12-13: AVC profile width gate clear. pbprof_v1: libmpr 0x22578c b.eq -> b.hs (admits widths >= 4096).
# python pbprof.py test | read | apply | undo   (disjoint from pb4992_v1 and pb57map_v1)
import open_gate_apply as a
import sys
c, R, osn = a.one_session_modules()
E = 'pbprof_v1'
R.DESIGN_LIBS[E] = {
    18: ('libJit_level18_pbprof_v1.so', 'f5010d16c829be5acc1be3c03cca58ba5c0ebd15b36870ff5a7d0c90d7b1a51d'),
    19: ('libJit_level19_pbprof_v1.so', 'ce9f782fe9df1ad6c835d1573042e2b7d1beda36d4169e26dcfbf847bd74804c'),
    20: ('libJit_level20_pbprof_v1.so', '7df26659ec5c0862bd28d0f6f91b2e0c88b5542bc57699185ccdb5f7eb34976c'),
}
L = {'read': 18, 'apply': 19, 'undo': 20}
mode = sys.argv[1]
if mode == 'test':
    for lv in (18, 19, 20):
        steps = [(lv, E, R.DESIGN_LIBS[E][lv][1], 'level1920', 'AVC profile width gate clear (libmpr 0x22578c)')]
        a.check_libraries(steps)
        ad = osn.DesignAdapter(R, c)
        libs = osn.libraries(steps, ad)
        good, bad = osn.selftest(steps, libs, ad)
        print('level', lv, 'session checks', good, bad)
        if bad:
            raise SystemExit(1)
else:
    lv = L[mode]
    sys.argv = ['ct6_level1_run.py', '--level', str(lv), '--design', E, '--go', '--firmware-shown', '6.02', '--library-sha256', R.DESIGN_LIBS[E][lv][1]]
    clear = a.last_result_sha()
    if clear:
        sys.argv.extend(['--clear-result', clear])
    R.main()
