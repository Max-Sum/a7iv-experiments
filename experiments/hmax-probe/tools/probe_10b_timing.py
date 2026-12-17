"""probe_10b_timing: measure 10-bit (r40=3) exact HMAX floor on r01=4 (7008px) and test
whether synthesized 10-bit digital ADC timing breaks the H=351 wall on r01=22 (S35)."""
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

# Pure digital timing registers that monotonically decrease from 12b (c06) -> 11A (c14)
# Excludes analog bias/current regs (0x0176, 0x03ea, 0x03ee) and small config regs (0x02ae..0x02ce, 0x019a, 0x01e2..0x0306)
SKIP_OFFS = {
    0x0176, 0x019a, 0x01e2, 0x0202, 0x02ea, 0x0306,
    0x02ae, 0x02b2, 0x02b6, 0x02ba, 0x02be,
    0x02c2, 0x02c6, 0x02ca, 0x02ce,
    0x03ea, 0x03ee,
}
PAIR16_ROWS = {119, 121, 123, 125}  # 0x03fa/fe, 0x0402/06, 0x040a/0e, 0x0412/16
PAIR16_HI_ROWS = {120, 122, 124, 126}

def make_mat(r01_val, base_col=14, k_scale=0.0):
    """Build 0xfb33ec matrix with col 6 (0x0880) patched to r01_val + timing.
    base_col: 14 (11-bit Set A) or 7 (11-bit Set B).
    k_scale: 0.0 = stock base_col timing; >0 = extrapolate 11A - k*(12b - 11A) on digital timing regs."""
    m = bytearray(mo)
    for r in range(130):
        o = r * 24
        off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
        if off == 0x3e:
            m[o + 10] = r01_val
            continue
        if off < 0x13e:
            continue
        if r in PAIR16_HI_ROWS:
            continue
        if r in PAIR16_ROWS:
            o_hi = (r + 1) * 24
            v12 = mo[o + 4 + 6] | (mo[o_hi + 4 + 6] << 8)
            v11 = mo[o + 4 + base_col] | (mo[o_hi + 4 + base_col] << 8)
            if k_scale > 0.0:
                v_new = max(16, int(round(v11 - k_scale * (v12 - v11))))
            else:
                v_new = v11
            m[o + 10] = v_new & 0xff
            m[o_hi + 10] = (v_new >> 8) & 0xff
            continue
        v12 = mo[o + 4 + 6]
        v11 = mo[o + 4 + base_col]
        if k_scale > 0.0 and off not in SKIP_OFFS and v12 > v11:
            v_new = max(4, int(round(v11 - k_scale * (v12 - v11))))
            m[o + 10] = v_new
        else:
            m[o + 10] = v11
    return bytes(m)

T28_ADDR = 0xC98948 + IDX * 12 + 4  # 0xC989B8 -> rec+0x40 (2=12-bit, 3=10-bit)
SLVS_10B_PATCH = [(T28_ADDR, struct.pack('<I', 3))]
SLVS_10B_RESTORE = [(T28_ADDR, struct.pack('<I', 2))]

def make_cells(bits=10):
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
    return "; ".join(f"/tmp_wbshd/cpmem w {a:#x} {b.hex()} >/dev/null" for a, b in patches)

def rec_cmd_with_40(mode, rec):
    i = P.IDS.index(mode)
    R = 0x1FD1224 + i * 0x15C
    return S.rec_cmd(mode, rec) + f"; /tmp_wbshd/cpmem w {R+0x40:#x} {rec[0x40:0x44].hex()} >/dev/null"

def run_point(tag, r01_val, hmax, base_col=14, k_scale=0.0):
    vmax = (HV // hmax) - 2
    tp, _ = make_cells(10)
    extra = tp + SLVS_10B_PATCH
    rec = P.compute_record(MODE, hmax, vmax, extra_patches=extra)
    zaf = (hmax * 11) // 2
    patches = [(0xfb33ec, make_mat(r01_val, base_col=base_col, k_scale=k_scale))] + extra + [(ZAF_ADDR, struct.pack('<I', zaf))]
    cmd = write_patches(patches) + "; " + rec_cmd_with_40(MODE, rec) + "; /tmp_wbshd/hp.sh reenter"
    ok, st, rb = S.run_detached(cmd, wait=40)
    entry = {
        "tag": tag, "r01": r01_val, "h": hmax, "v": vmax,
        "base_col": base_col, "k": k_scale, "ok": ok, "status": st, "reboot": rb,
    }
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
    paths = P.grab_frames(str(CAP / f"p10t_{tag}_"), count=1)
    if paths:
        im = P.load_rgb(paths[0])
        entry["mean"] = round(float(im.mean()), 2)
        entry["std"] = round(float(im.std()), 2)
        entry["right8_mean"] = round(float(im[:, -8:, :].mean()), 2)
        entry["right8_b_minus_g"] = round(float(im[:, -8:, 2].mean() - im[:, -8:, 1].mean()), 2)
        entry["file"] = str(paths[0])
    print(f"[{tag}] {entry}", flush=True)
    return entry

P.ensure_camera_ready()
results = []
try:
    print("=== Phase A: r01=4 (7008px 10-bit) exact HMAX wall (stock 11A timing) ===", flush=True)
    for h in [408, 404, 402, 401]:
        e = run_point(f"r04_h{h}", 4, h, base_col=14, k_scale=0.0)
        results.append(e)
        if e["reboot"]:
            break

    print("\n=== Phase B: r01=22 (S35 10-bit) stock 11B timing floor ===", flush=True)
    for h in [356, 352, 351]:
        e = run_point(f"r22_11B_h{h}", 22, h, base_col=7, k_scale=0.0)
        results.append(e)
        if e["reboot"]:
            break

    print("\n=== Phase C: r01=22 (S35 10-bit) synthesized k=0.25 timing ===", flush=True)
    k25_ok = False
    for h in [356, 340, 330, 320]:
        e = run_point(f"r22_k25_h{h}", 22, h, base_col=14, k_scale=0.25)
        results.append(e)
        if e["reboot"] or not e["ok"] or e.get("std", 0) < 5.0:
            break
        if h <= 340 and e.get("drx0", 1) == 0 and e.get("drx1", 1) == 0:
            k25_ok = True

    if k25_ok:
        print("\n=== Phase D: r01=22 (S35 10-bit) synthesized k=0.50 timing ===", flush=True)
        for h in [356, 320, 305, 295, 285]:
            e = run_point(f"r22_k50_h{h}", 22, h, base_col=14, k_scale=0.50)
            results.append(e)
            if e["reboot"] or not e["ok"] or e.get("std", 0) < 5.0:
                break
finally:
    print("\nRestoring stock 0x0880...", flush=True)
    _, tr = make_cells(11)
    restore_patches = [(0xfb33ec, mo)] + tr + SLVS_10B_RESTORE + [(ZAF_ADDR, struct.pack('<I', STOCK_ZAF))]
    cmd = write_patches(restore_patches) + "; " + rec_cmd_with_40(MODE, STOCK_REC) + "; /tmp_wbshd/hp.sh reenter"
    S.run_detached(cmd, wait=45)
    (CAP / "p10t_result.json").write_text(json.dumps(results, indent=2))
    print("Done and restored.", flush=True)
