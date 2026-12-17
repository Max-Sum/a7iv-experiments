# LOCAL 2026-12-13: Universal wide AVC + HEVC (XAVC S + XAVC HS) playback patch.
# pball_v2: libmpr 0x10cda8 (b.ne->b.hi), 0x22578c (AVC b.eq->b.hs), 0x225b6c (HEVC 4:2:2 b.eq->b.hs), 0x225bb0 (HEVC 4:2:0 b.eq->b.hs).
# python pball_v2.py test | read | apply | undo
import open_gate_apply as a
import sys
c, R, osn = a.one_session_modules()
E = 'pball_v2'
R.DESIGN_LIBS[E] = {
    18: ('libJit_level18_pball_v2.so', '7860bddcf35ecf407bce3a96b0ce0d6cca248d9a7c0935e33af78b86ef98226d'),
    19: ('libJit_level19_pball_v2.so', 'a9e84d996802a5addafe05b9fd9a171be4e331bed4b06a3e9c3f0633c8524373'),
    20: ('libJit_level20_pball_v2.so', 'e4094ad89b4971b4946bac67c9b7106a3c539e10ef1afe8a8b36a8134114ad6a'),
}
L = {'read': 18, 'apply': 19, 'undo': 20}
mode = sys.argv[1]
if mode == 'test':
    for lv in (18, 19, 20):
        steps = [(lv, E, R.DESIGN_LIBS[E][lv][1], 'level1920', 'Universal wide AVC + HEVC playback (libmpr 4 sites)')]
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
