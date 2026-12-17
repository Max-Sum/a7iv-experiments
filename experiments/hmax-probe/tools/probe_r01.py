"""probe_r01: safely probe unused reg 0x0001 mode IDs on 0x0880 (RAM-only, 1 byte)."""
import json, struct, sys, time
from pathlib import Path
import numpy as np

sys.path[:0] = [str(Path(__file__).parent)]
import sweep as S
P = S.P

CP, B = P.CP_BYTES, 0x108000
mo = bytes(CP[0xfb33ec - B:0xfb401c - B])
r01_addr = None
for r in range(130):
    o = r * 24
    off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
    if off == 0x3e:
        assert mo[o + 10] == 16, f"unexpected col6 r01: {mo[o + 10]}"
        r01_addr = 0xfb33ec + o + 10
        break
assert r01_addr is not None
print(f"r01_addr (col 6 / 0x0880) = {r01_addr:#x}", flush=True)

GAPS = list(range(1, 32))
CAP = P.CAP_DIR
results = []

def read_slvs():
    rc, out = P.ssh("/tmp_wbshd/cpmem r 0x12ba690 12", timeout=8)
    if rc != 0 or len(out.strip()) < 24:
        return None
    b = bytes.fromhex(out.strip()[:24])
    return struct.unpack('<H2xII', b)  # chk, rx0, rx1

def img_stats(path):
    im = P.load_rgb(path)
    return {"mean": round(float(im.mean()), 2), "std": round(float(im.std()), 2)}

def restore_stock():
    S.run_detached(f"/tmp_wbshd/cpmem w {r01_addr:#x} 10 >/dev/null; /tmp_wbshd/hp.sh reenter", wait=40)

P.ensure_camera_ready()
# Verify live byte is 0x10
rc, cur = P.ssh(f"/tmp_wbshd/cpmem r {r01_addr:#x} 1", timeout=8)
print(f"live r01 byte = {cur.strip()}", flush=True)
assert cur.strip().lower() == "10", f"unexpected live r01: {cur}"

# Grab reference frame (stock r01=16)
ref_paths = P.grab_frames(str(CAP / "r01_ref16_"), count=1)
ref_st = img_stats(ref_paths[0]) if ref_paths else None
print(f"REF r01=16: {ref_st}", flush=True)

try:
    for val in GAPS:
        print(f"\n--- Testing reg 0x0001 = {val} (0x{val:02x}) ---", flush=True)
        ok, st, rb = S.run_detached(
            f"/tmp_wbshd/cpmem w {r01_addr:#x} {val:02x} >/dev/null; /tmp_wbshd/hp.sh reenter",
            wait=35,
        )
        entry = {"r01": val, "ok": ok, "status": st, "reboot": rb}
        if rb or not ok:
            print(f"  -> {st} (reboot={rb})", flush=True)
            results.append(entry)
            S.wait_camera()
            # Ensure back in 0x0880
            act, st2 = P.get_active_mode()
            if act != 0x0880:
                S.run_detached(
                    "A=/usr/bin/app_monio.elf; $A write param setting_super_35mm SUPER_35MM_AUTO >/dev/null 2>&1; "
                    "sleep 1; $A write param setting_file_format FILE_FOMRAT_XAVC_S_4K >/dev/null 2>&1; "
                    "sleep 1.5; $A write param setting_movie_rec_frame_rate_xavc_s_4k REC_FRAME_RATE_30P >/dev/null 2>&1; "
                    "sleep 1.5; /tmp_wbshd/hp.sh reenter",
                    wait=45,
                )
            continue

        s0 = read_slvs()
        time.sleep(1.5)
        s1 = read_slvs()
        if s0 and s1:
            entry["dchk"] = (s1[0] - s0[0]) & 0xffff
            entry["drx0"] = (s1[1] - s0[1]) & 0xffffffff
            entry["drx1"] = (s1[2] - s0[2]) & 0xffffffff
        paths = P.grab_frames(str(CAP / f"r01_all_{val:02d}_"), count=1)
        if paths:
            entry["img"] = img_stats(paths[0])
            entry["file"] = str(paths[0])
        else:
            entry["img"] = None
        print(f"  -> {entry}", flush=True)
        results.append(entry)
finally:
    print("\nRestoring r01 = 16 (stock)...", flush=True)
    restore_stock()
    rc, cur2 = P.ssh(f"/tmp_wbshd/cpmem r {r01_addr:#x} 1", timeout=8)
    print(f"restored live r01 byte = {cur2.strip()}", flush=True)
    (CAP / "r01_all_result.json").write_text(json.dumps({"ref": ref_st, "results": results}, indent=2))
    print("Saved r01_all_result.json", flush=True)
