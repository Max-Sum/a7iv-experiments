"""run_all: set a menu-legal movie setting, confirm the drive mode, probe its HMAX floor. Stock modes only."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sweep as S
P = S.P
A = "/usr/bin/app_monio.elf write param"
HD, K4 = ("FILE_FOMRAT_XAVC_S_HD", "setting_movie_rec_frame_rate_xavc_s_hd"), ("FILE_FOMRAT_XAVC_S_4K", "setting_movie_rec_frame_rate_xavc_s_4k")
JOBS = [  # (s35, fmt, rate, expected mode)
    ("SUPER_35MM_AUTO", HD, "24P", 0xbc0), ("SUPER_35MM_AUTO", HD, "120P", 0xae0), ("SUPER_35MM_AUTO", K4, "24P", 0x8c0),
    ("SUPER_35MM_ON", K4, "30P", None), ("SUPER_35MM_ON", K4, "24P", None),
    ("SUPER_35MM_ON", HD, "120P", None), ("SUPER_35MM_ON", HD, "60P", None), ("SUPER_35MM_ON", HD, "24P", None),
]
done = {0x880, 0xb20, 0x821}
def setting(s35, f, r):
    ok, st, rb = S.run_detached(f"{A} setting_super_35mm {s35}; sleep 1; {A} setting_file_format {f[0]}; sleep 1.5; {A} {f[1]} REC_FRAME_RATE_{r}; sleep 2; /tmp_wbshd/hp.sh reenter", wait=50)
    if not ok:
        print("ABORT setting", s35, f[0], r, st, flush=True); raise SystemExit(1)
    return int.from_bytes(bytes.fromhex(st.split()[1]), "little")
try:
    for s35, f, r, exp in JOBS:
        m = setting(s35, f, r)
        print(f"== {s35} {f[0]} {r} -> {m:#x}", flush=True)
        if m in done:
            continue
        done.add(m)
        stock = S.E.records("a7iv_602")[0][m][1]
        sh = int.from_bytes(stock[0x24:0x28], "little")
        S.probe(m, f"{m:04x}_{r}_{s35[11:]}", start_h=sh - 4, step=4)
finally:
    setting("SUPER_35MM_AUTO", K4, "24P")
    print("settings restored: XAVC S 4K 24p, S35 AUTO", flush=True)
