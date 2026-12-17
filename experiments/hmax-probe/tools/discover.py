"""discover: walk movie settings, record which CP drive mode each combination selects."""
import json, sys, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sweep as S
P = S.P
FMT = {"FILE_FOMRAT_XAVC_S_HD": "setting_movie_rec_frame_rate_xavc_s_hd"}
RATES = {"FILE_FOMRAT_XAVC_S_4K": ["30P", "24P", "60P"], "FILE_FOMRAT_XAVC_HS_4K": ["60P", "30P", "24P"],
         "FILE_FOMRAT_XAVC_S_HD": ["120P", "60P", "30P", "24P"]}
out, seen = [], {}
P.ensure_camera_ready()
for s35 in ["SUPER_35MM_AUTO"]:
    for f, rp in FMT.items():
        for r in RATES[f]:
            A = "/usr/bin/app_monio.elf write param"
            cmd = f"{A} setting_super_35mm {s35}; sleep 1; {A} setting_file_format {f}; sleep 1.5; {A} {rp} REC_FRAME_RATE_{r}; sleep 2; /tmp_wbshd/hp.sh reenter"
            ok, st, rb = S.run_detached(cmd.replace("write param", "write param") + "", wait=50)
            if rb or not ok:
                print("ABORT: camera did not come back from", f, r, st, flush=True); raise SystemExit(1)
            mode = st.split()[1] if st.startswith("mode") else st
            m = hex(int.from_bytes(bytes.fromhex(mode), "little")) if st.startswith("mode") else st
            print(s35, f, r, m, st, flush=True)
            out.append({"s35": s35, "fmt": f, "rate": r, "mode": m, "status": st})
A = "/usr/bin/app_monio.elf write param"
S.run_detached(f"{A} setting_super_35mm SUPER_35MM_AUTO; sleep 1; {A} setting_file_format FILE_FOMRAT_XAVC_S_4K; sleep 1.5; {A} setting_movie_rec_frame_rate_xavc_s_4k REC_FRAME_RATE_24P; sleep 2; /tmp_wbshd/hp.sh reenter", wait=50)
(P.CAP_DIR / "mode_map.json").write_text(json.dumps(out, indent=1))
