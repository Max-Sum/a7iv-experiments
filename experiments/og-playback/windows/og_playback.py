# LOCAL 2026-12-13: Unified Sony A7 IV (fw 6.02) in-camera playback runner.
# Supports AVC (XAVC S) + HEVC (XAVC HS), 8-bit + 10-bit, custom resolutions with 0x498 buffer guard,
# and cross-region (PAL <-> NTSC) playback.
#
# Usage (from CT6_memory_read_check on Windows):
#   python og_playback.py test     # offline session self-test (touches no camera)
#   python og_playback.py read     # read-only check of libmpr.so and appFw.so (level 18)
#   python og_playback.py apply    # apply av-cam (fmt + meta), libmpr (classifier + guard), appFw (cross-region)
#   python og_playback.py undo     # undo appFw, libmpr, then av-cam (meta + fmt) back to stock
import open_gate_apply as a
import sys

c, R, osn = a.one_session_modules()

MP_DESIGNS = [
    ('ogpb_lm_v1', 'Open-gate playback libmpr + buffer guard', {
        18: ('libJit_level18_ogpb_lm_v1.so', 'a0bea1979c2293536dd2ea8447f6d90f4c697835b1943dfd31f77d21e070d6ad'),
        19: ('libJit_level19_ogpb_lm_v1.so', '11987227ec2cbbbdefffd0c3e3e248cfdc7b6e594c3e7219215b0402a785d1a6'),
        20: ('libJit_level20_ogpb_lm_v1.so', 'eb628bd8ba12d9ee7cc077947df733b33f78fea60b4110a42a63dee12ccffc0c'),
    }),
    ('ogpb_reg_v1', 'Cross-region PAL/NTSC playback unlock (appFw.so)', {
        18: ('libJit_level18_ogpb_reg_v1.so', '8ca806b44b9bba9daff83a44f67cc63c1f66faa04e650e8efc7c4f0cd173cb3b'),
        19: ('libJit_level19_ogpb_reg_v1.so', 'c043b5b310d5802ad5967f6ac2e33fa99919a0689f68330b4292046fa8ce8664'),
        20: ('libJit_level20_ogpb_reg_v1.so', 'b8ef3a301b49cd74386a2c06f14db7837b6ca6d5672c5789f7a1a32c37181a2b'),
    }),
]

AV_DESIGNS = [
    ('ogpb_fmt_v1', {
        29: ('libJit_level29_ogpb_fmt_v1.so', '7c81d8efd3cb006c9c36a8a32329f8139d0dadb08e70eeff79bc7c261e28bbbb'),
        30: ('libJit_level30_ogpb_fmt_v1.so', 'c8c54b2b2a9780ef7ffd1804895d0bc446c56528b0447b88e2c72a510491907e'),
    }),
    ('ogpb_meta_v1', {
        29: ('libJit_level29_ogpb_meta_v1.so', '1868915b22a5f3bc2c5376171fda32bcf9446dc99d4f78240cfeda3f33f4437d'),
        30: ('libJit_level30_ogpb_meta_v1.so', '3d7fc487445efd2f25d3c7551da44f02ff73f30f21b739378523a3c8b7d57d9f'),
    }),
]

for name, _, libs in MP_DESIGNS:
    R.DESIGN_LIBS[name] = libs
for name, libs in AV_DESIGNS:
    R.DESIGN_LIBS[name] = libs
R.LIBS.setdefault(29, AV_DESIGNS[0][1][29])
R.LIBS.setdefault(30, AV_DESIGNS[0][1][30])


def run_one(lv, name, sha):
    sys.argv = [
        'ct6_level1_run.py',
        '--level', str(lv),
        '--design', name,
        '--go',
        '--firmware-shown', '6.02',
        '--library-sha256', sha,
    ]
    clear = a.last_result_sha()
    if clear:
        sys.argv.extend(['--clear-result', clear])
    R.main()


if len(sys.argv) != 2 or sys.argv[1] not in ('test', 'read', 'apply', 'undo'):
    print('Usage: python og_playback.py test | read | apply | undo')
    raise SystemExit(2)

mode = sys.argv[1]
if mode == 'test':
    for name, desc, libs_map in MP_DESIGNS:
        for lv in (18, 19, 20):
            steps = [(lv, name, libs_map[lv][1], 'level1920', desc)]
            a.check_libraries(steps)
            ad = osn.DesignAdapter(R, c)
            libs = osn.libraries(steps, ad)
            good, bad = osn.selftest(steps, libs, ad)
            print(f'{name} level {lv} session checks: {len(good)} pass, {len(bad)} fail')
            if bad:
                raise SystemExit(1)
    for name, _ in AV_DESIGNS:
        sys.argv = ['ct6_level1_run.py', '--level', '29', '--design', name, '--selftest']
        R.main()
elif mode == 'read':
    for name, _, libs in MP_DESIGNS:
        run_one(18, name, libs[18][1])
elif mode == 'apply':
    # Apply av-cam patches first so 8-bit 8K-class uses 0x9 + comp 5 before libmpr/appFw admit clips
    for name, libs in AV_DESIGNS:
        run_one(29, name, libs[29][1])
    for name, _, libs in MP_DESIGNS:
        run_one(19, name, libs[19][1])
elif mode == 'undo':
    for name, _, libs in reversed(MP_DESIGNS):
        run_one(20, name, libs[20][1])
    for name, libs in reversed(AV_DESIGNS):
        run_one(30, name, libs[30][1])
