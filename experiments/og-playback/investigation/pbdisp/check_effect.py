# LOCAL 2026-12-12: with pb57disp_v1's word at 0x1108a8, C0792 (property 0x3b) asks the display for QFHD while the decoder keeps 0xd.
import sys; sys.path.insert(0,'../avcam')
from replay_display import *
from replay_av import Clip, avcam, open_channel, start
mpr = Machine((PLAIN.parent / "libmpr.so").read_bytes())
for patched in (False, True):
    m = avcam(); open_channel(m, 0)
    if patched:
        assert m.get(0x1108a8, "I") == (0x321f03e8,); m.put(0x1108a8, "I", 0x321c03e8)
    start(m, Clip("C0792", 2, 10), mpr)
    pb = display(m); fmt = m.get(HANDLER + 0x268F0 + 0x29, "B")[0]
    print("patched" if patched else "stock  ", "clip=%#x" % pb[0], "fmt=%#x" % fmt, "CP:", check(pb))
