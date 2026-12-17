# LOCAL 2026-12-13: Universal wide-AVC playback patch. pball_v1: libmpr 0x10cda8 (b.ne->b.hi) + 0x22578c (b.eq->b.hs).
# Admits AVC widths 4097..7680 (4992, 5248, 5376, 5760, etc.) to playback.
# python pball.py test | read | apply | undo
import open_gate_apply as a
import sys
c, R, osn = a.one_session_modules()
E = 'pball_v1'
R.DESIGN_LIBS[E] = {
    18: ('libJit_level18_pball_v1.so', '18d3f3a6b2f16a9093fccc4a9dcd7a0ff2cb5479f929a5691e6f2073b4a9eb59'),
    19: ('libJit_level19_pball_v1.so', 'a37ddd9193693c8765b37817e8720283b741fa52910301ceabe4970a971605db'),
    20: ('libJit_level20_pball_v1.so', 'd207b49a94a7e8359d90a5767002ca6701d99d5e005220260ef4064c430cf106'),
}
L = {'read': 18, 'apply': 19, 'undo': 20}
mode = sys.argv[1]
if mode == 'test':
    for lv in (18, 19, 20):
        steps = [(lv, E, R.DESIGN_LIBS[E][lv][1], 'level1920', 'Universal wide-AVC playback (libmpr 0x10cda8 + 0x22578c)')]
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
