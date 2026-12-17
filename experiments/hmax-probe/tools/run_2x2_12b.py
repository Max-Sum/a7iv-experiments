"""2x2 binning (0x5002) switched to 12-bit: ADC timing rows of matrix column 2 take the 12-bit values (column 6)."""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sweep as S
P = S.P
CP, B = P.CP_BYTES, 0x108000
M = 0x5002; I = P.IDS.index(M); COLM = 2
mo = bytes(CP[0xfb33ec - B:0xfb401c - B]); m12 = bytearray(mo)
n = 0
for r in range(130):
    o = r * 24; v = mo[o + 4:o + 22]
    off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
    if 0x13e <= off <= 0x3ce and v[6] == v[8] and v[COLM] == v[14] and v[COLM] != v[6]:
        m12[o + 4 + COLM] = v[6]; n += 1
print("rows switched:", n, flush=True)
cells = [(0xC98600 + I*28 + 10, 268), (0xC99230 + I*28 + 4, 518), (0xC99230 + I*28 + 14, 16912), (0xD96538 + I*18 + 12, 1600)]
tp = [(a, struct.pack('<H', v)) for a, v in cells]
tr = [(a, CP[a - B:a - B + 2]) for a, _ in cells]
rec = P.compute_record(M, 488, 2461, extra_patches=tp); print("emulated ADC code", hex(rec[0x12]), flush=True)
S.probe(M, "5002_2x2_12b", start_h=486, step=1, ref_h=488, floor=485,
        cp_patches=[(0xfb33ec, bytes(m12))] + tp, cp_restore=[(0xfb33ec, mo)] + tr, table_patches=tp, row_limit=10.0)
