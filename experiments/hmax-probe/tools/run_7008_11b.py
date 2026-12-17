import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sweep as S
P = S.P
CP, B = P.CP_BYTES, 0x108000
MODE = 0x0880; IDX = P.IDS.index(MODE)
mo = bytes(CP[0xfb33ec - B:0xfb401c - B]); m11 = bytearray(mo)
for r in range(130):
    o = r * 24; off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
    if off == 0x3e: m11[o + 10] = 3
    elif off >= 0x13e: m11[o + 10] = mo[o + 18]
cells = [(0xC98600 + IDX*28 + 10, 267, 268), (0xC99230 + IDX*28 + 4, 402, 518),
         (0xC99230 + IDX*28 + 14, 16832, 16912), (0xD96538 + IDX*18 + 12, 2500, 1600)]
tp = [(a, struct.pack('<H', n)) for a, n, _ in cells]
tr = [(a, struct.pack('<H', o)) for a, _, o in cells]
P.ensure_camera_ready()
P.ssh("A=/usr/bin/app_monio.elf; $A write param setting_super_35mm SUPER_35MM_OFF >/dev/null 2>&1; sleep 1; $A write param setting_file_format FILE_FOMRAT_XAVC_S_4K >/dev/null 2>&1; sleep 2; $A write param setting_movie_rec_frame_rate_xavc_s_4k REC_FRAME_RATE_30P >/dev/null 2>&1; sleep 2; /tmp_wbshd/hp.sh reenter", timeout=40)
act, st = P.get_active_mode(); print(st, flush=True); assert act == MODE
S.probe(MODE, "7008_1x1_11b_v2", start_h=int(sys.argv[1]) if len(sys.argv) > 1 else 460, step=4, ref_h=488,
        cp_patches=[(0xfb33ec, bytes(m11))] + tp, cp_restore=[(0xfb33ec, mo)] + tr, table_patches=tp)
