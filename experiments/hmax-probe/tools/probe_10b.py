"""probe_10b: test if r01=22 and r01=4 are true 10-bit ADC modes (HMAX < 350 + 0x010a unpack)."""
import json, struct, sys, time
from pathlib import Path
import numpy as np

sys.path[:0] = [str(Path(__file__).parent)]
import sweep as S
P = S.P

CP, B = P.CP_BYTES, 0x108000
MODE = 0x0880
IDX = P.IDS.index(MODE)
HV = 488 * 2460  # 1,200,480
CAP = P.CAP_DIR

mo = bytes(CP[0xfb33ec - B:0xfb401c - B])
def make_mat(r01_val):
    m = bytearray(mo)
    for r in range(130):
        o = r * 24
        off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
        if off == 0x3e:
            m[o + 10] = r01_val
        elif off >= 0x13e:
            m[o + 10] = mo[o + 18]  # col 14 11-bit timing
    return bytes(m)

def make_cells(bits):
    c = [
        (0xC98600 + IDX*28 + 10, 0x0100 | bits, 0x010c),
        (0xC99230 + IDX*28 + 4,  402, 518),
        (0xC99230 + IDX*28 + 14, 16832, 16912),
        (0xD96538 + IDX*18 + 12, 2500, 1600),
    ]
    return ([(a, struct.pack('<H', n)) for a, n, _ in c],
            [(a, struct.pack('<H', o)) for a, _, o in c])

ZAF_ADDR = 0xC12A40 + 0x13c
STOCK_ZAF = struct.unpack_from('<I', CP, ZAF_ADDR - B)[0]
STOCK_REC = P.compute_record(MODE, 488, 2460)

def read_slvs():
    rc, out = P.ssh("/tmp_wbshd/cpmem r 0x12ba690 12", timeout=8)
    if rc != 0 or len(out.strip()) < 24:
        return None
    b = bytes.fromhex(out.strip()[:24])
    return struct.unpack('<H2xII', b)

def write_patches(patches):
    cmds = []
    for a, b in patches:
        cmds.append(f"/tmp_wbshd/cpmem w {a:#x} {b.hex()} >/dev/null")
    return "; ".join(cmds)

def run_point(tag, r01_val, bits, hmax):
    vmax = (HV // hmax) - 2
    tp, _ = make_cells(bits)
    rec = P.compute_record(MODE, hmax, vmax, extra_patches=tp)
    zaf = (hmax * 11) // 2
    patches = [(0xfb33ec, make_mat(r01_val))] + tp + [(ZAF_ADDR, struct.pack('<I', zaf))]
    cmd = write_patches(patches) + "; " + S.rec_cmd(MODE, rec) + "; /tmp_wbshd/hp.sh reenter"
    ok, st, rb = S.run_detached(cmd, wait=40)
    entry = {"tag": tag, "r01": r01_val, "bits": bits, "h": hmax, "v": vmax, "ok": ok, "status": st, "reboot": rb}
    if rb or not ok:
        print(f"[{tag}] FAIL: {st} rb={rb}", flush=True)
        S.wait_camera()
        return entry
    s0 = read_slvs()
    time.sleep(1.5)
    s1 = read_slvs()
    if s0 and s1:
        entry["dchk"] = (s1[0] - s0[0]) & 0xffff
        entry["drx0"] = (s1[1] - s0[1]) & 0xffffffff
        entry["drx1"] = (s1[2] - s0[2]) & 0xffffffff
    paths = P.grab_frames(str(CAP / f"p10b_{tag}_"), count=1)
    if paths:
        im = P.load_rgb(paths[0])
        entry["mean"] = round(float(im.mean()), 2)
        entry["std"] = round(float(im.std()), 2)
        entry["file"] = str(paths[0])
    print(f"[{tag}] {entry}", flush=True)
    return entry

P.ensure_camera_ready()
results = []
try:
    # Phase 1: Test r01=22 HMAX descent with safe bits=11 receiver first
    for h in [400, 356, 350, 340, 320, 300, 280]:
        e = run_point(f"r22_b11_h{h}", 22, 11, h)
        results.append(e)
        if e["reboot"] or not e["ok"] or e.get("std", 0) < 5.0:
            break

    # Phase 2: Test bits=10 (0x010a) receiver on r01=4 and r01=22 at safe H=400!
    for r01_val in [4, 22]:
        e = run_point(f"r{r01_val:02d}_b10_h400", r01_val, 10, 400)
        results.append(e)
        if e["reboot"]:
            break
finally:
    print("\nRestoring stock 0x0880...", flush=True)
    _, tr = make_cells(11)
    restore_patches = [(0xfb33ec, mo)] + tr + [(ZAF_ADDR, struct.pack('<I', STOCK_ZAF))]
    cmd = write_patches(restore_patches) + "; " + S.rec_cmd(MODE, STOCK_REC) + "; /tmp_wbshd/hp.sh reenter"
    S.run_detached(cmd, wait=45)
    (CAP / "p10b_result.json").write_text(json.dumps(results, indent=2))
    print("Done and restored.", flush=True)
