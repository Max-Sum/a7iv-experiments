# LOCAL 2026-12-13: 8-bit 5.7K playback experiment (av-cam 0x20fc08 -> 0x9, 0x233094 -> nop).
# python pb8bit.py test | apply | undo
import open_gate_apply as a
import sys
c, R, osn = a.one_session_modules()
DESIGNS = [
    ('pb8fmt_v1', {
        29: ('libJit_level29_pb8fmt_v1.so', 'b80924b8c4122148e906fcb26f0b4d6e2a477860b52180ee344ce1f2caa60578'),
        30: ('libJit_level30_pb8fmt_v1.so', '249938db024fc01974a616dfeb2aacfdc16a9becc57fc3bad13548c8b2cac1a5'),
    }),
    ('pb8meta_v1', {
        29: ('libJit_level29_pb8meta_v1.so', '92c5d438b11525d8f4dfd56fbd8e142aeb1546c702463727a8936599c7701d79'),
        30: ('libJit_level30_pb8meta_v1.so', 'ceae8bc1dede89588c90360a74842d1d5ff8e85af18183e37f6716212a2e0600'),
    }),
]
for name, libs in DESIGNS:
    R.DESIGN_LIBS[name] = libs
R.LIBS.setdefault(29, DESIGNS[0][1][29])
R.LIBS.setdefault(30, DESIGNS[0][1][30])

mode = sys.argv[1]
if mode == 'test':
    for name, _ in DESIGNS:
        sys.argv = ['ct6_level1_run.py', '--level', '29', '--design', name, '--selftest']
        R.main()
else:
    lv = {'apply': 29, 'undo': 30}[mode]
    order = DESIGNS if mode == 'apply' else list(reversed(DESIGNS))
    for name, libs in order:
        sys.argv = ['ct6_level1_run.py', '--level', str(lv), '--design', name, '--go', '--firmware-shown', '6.02', '--library-sha256', libs[lv][1]]
        clear = a.last_result_sha()
        if clear:
            sys.argv.extend(['--clear-result', clear])
        R.main()
