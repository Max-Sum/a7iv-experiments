import sys, struct
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sweep as S
P = S.P
stock = S.E.records("a7iv_602")[0][0x880][1]
P.ensure_camera_ready()
for i in range(6):
    ok, st, rb = S.run_detached(S.rec_cmd(0x880, stock) + "; /tmp_wbshd/hp.sh reenter")
    print(i, ok, st, rb, flush=True)
    if rb: S.wait_camera()
