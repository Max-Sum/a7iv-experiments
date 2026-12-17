"""run_width: 11-bit 1x1 (mode 0x821) with the sensor window widened or narrowed; HMAX floor per width."""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sweep as S
P = S.P
CP, B = P.CP_BYTES, 0x108000
T = {0x14: (0xC983A8, 20), 0x18: (0xD95AA8, 38), 0x20: (0xD96394, 14), 0x38: (0xD95F20, 38)}
M = int(sys.argv[1], 0)
def cell(t, f): b, s = T[t]; return b + P.IDS.index(M) * s + 2 * f
def u16(a): return CP[a - B:a - B + 2]
def width_patches(W):
    off = (7008 - W) // 2; ln = (W + 384) // 2
    new = [(cell(0x14, 2), off), (cell(0x20, 3), off), (cell(0x18, 6), W), (cell(0x38, 4), ln), (cell(0x38, 8), ln + 4)]
    return [(a, struct.pack('<H', v)) for a, v in new], [(a, u16(a)) for a, _ in new]
A = "/usr/bin/app_monio.elf write param"
def setting(f, rp, r):
    ok, st, rb = S.run_detached(f"{A} setting_super_35mm SUPER_35MM_AUTO; sleep 1; {A} setting_file_format {f}; sleep 1.5; {A} {rp} REC_FRAME_RATE_{r}; sleep 2; /tmp_wbshd/hp.sh reenter", wait=50)
    print("setting", f, r, st, flush=True); return st
plan = [int(x) for x in sys.argv[2:]]
P.ensure_camera_ready()
try:
    act, st = P.get_active_mode(); assert act == M, st
    for W in plan:
        tp, tr = width_patches(W)
        sh = int.from_bytes(S.E.records('a7iv_602')[0][M][1][0x24:0x28], 'little'); ref = sh
        try:
            S.probe(M, f"m{M:04x}_w{W}", start_h=ref - 4, step=4, ref_h=ref, cp_patches=tp, cp_restore=tr, table_patches=tp, floor=300)
        except Exception as e:
            print(f"W={W} aborted: {e}", flush=True)
            S.run_detached(S.writes_cmd(tr) + "; " + S.rec_cmd(M, S.E.records('a7iv_602')[0][M][1]) + "; /tmp_wbshd/hp.sh reenter")
finally:
    pass
