"""probe_10b_unblocked: keep 0xD96538+12 at stock 1600 (instead of 2500, which caused a CP assert when
rec+0xb0 dropped to 2499 at H=351!), and find the REAL CMOS timing floor on r01=22 (S35 10-bit, r40=3)."""
import json, struct, sys, time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent)]
import sweep as S
P = S.P

CP, B = P.CP_BYTES, 0x108000
MODE = 0x0880
IDX = P.IDS.index(MODE)
HV = 488 * 2460  # 1,200,480
CAP = P.CAP_DIR

mo = bytes(CP[0xfb33ec - B:0xfb401c - B])

SKIP_OFFS = {
    0x0176, 0x019a, 0x01e2, 0x0202, 0x02ea, 0x0306,
    0x02ae, 0x02b2, 0x02b6, 0x02ba, 0x02be,
    0x02c2, 0x02c6, 0x02ca, 0x02ce,
    0x03ea, 0x03ee,
}
PAIR16_ROWS = {119, 121, 123, 125}
PAIR16_HI_ROWS = {120, 122, 124, 126}

def make_mat_k(r01_val, k_scale=0.0):
    m = bytearray(mo)
    for r in range(130):
        o = r * 24
        off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
        if off == 0x3e:
            m[o + 10] = r01_val
            continue
        if off < 0x13e or r in PAIR16_HI_ROWS:
            continue
        if r in PAIR16_ROWS:
            o_hi = (r + 1) * 24
            v12 = mo[o + 4 + 6] | (mo[o_hi + 4 + 6] << 8)
            v11 = mo[o + 4 + 14] | (mo[o_hi + 4 + 14] << 8)
            v_new = max(16, int(round(v11 - k_scale * (v12 - v11)))) if k_scale > 0 else v11
            m[o + 10] = v_new & 0xff
            m[o_hi + 10] = (v_new >> 8) & 0xff
            continue
        v12 = mo[o + 4 + 6]
        v11 = mo[o + 4 + 14]
        if k_scale > 0 and off not in SKIP_OFFS and v12 > v11:
            m[o + 10] = max(4, int(round(v11 - k_scale * (v12 - v11))))
        else:
            m[o + 10] = v11
    return bytes(m)

T28_ADDR = 0xC98948 + IDX * 12 + 4
SLVS_10B_PATCH = [(T28_ADDR, struct.pack('<I', 3))]
SLVS_10B_RESTORE = [(T28_ADDR, struct.pack('<I', 2))]

def make_cells(bits=10):
    # NOTE: 0xD96538+12 is intentionally left at STOCK 1600 (NOT 2500!)
    c = [
        (0xC98600 + IDX*28 + 10, 0x0100 | bits, 0x010c),
        (0xC99230 + IDX*28 + 4,  402, 518),
        (0xC99230 + IDX*28 + 14, 16832, 16912),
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

def run_point(tag, mat_bytes, hmax):
    vmax = (HV // hmax) - 2
    tp, _ = make_cells(10)
    extra = tp + SLVS_10B_PATCH
    rec = P.compute_record(MODE, hmax, vmax, extra_patches=extra)
    zaf = (hmax * 11) // 2
    patches = [(0xfb33ec, mat_bytes)] + extra + [(ZAF_ADDR, struct.pack('<I', zaf))]
    cmd = write_patches(patches) + "; " + rec_cmd_with_40(MODE, rec) + "; /tmp_wbshd/hp.sh reenter"
    ok, st, rb = S.run_detached(cmd, wait=40)
    entry = {"tag": tag, "h": hmax, "v": vmax, "ok": ok, "status": st, "reboot": rb}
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
    paths = P.grab_frames(str(CAP / f"p10u_{tag}_"), count=1)
    if paths:
        im = P.load_rgb(paths[0])
        act = im[:380, :550, :]
        entry["act_mean"] = round(float(act.mean()), 2)
        entry["act_std"] = round(float(act.std()), 2)
        entry["file"] = str(paths[0])
    print(f"[{tag}] {entry}", flush=True)
    return entry

def is_clean(e):
    return (e["ok"] and not e["reboot"]
            and e.get("drx0", 1) == 0 and e.get("drx1", 1) == 0
            and e.get("act_std", 0) > 15.0)

P.ensure_camera_ready()
results = []
try:
    print("=== Step 1: 100% STOCK 11A timing (k=0) with D96538+12=1600 ===", flush=True)
    m_stock = make_mat_k(22, 0.0)
    stock_min = 356
    for h in [350, 344, 336, 328, 320, 310, 300]:
        e = run_point(f"stock11A_h{h}", m_stock, h)
        results.append(e)
        if is_clean(e):
            stock_min = h
        else:
            break

    print(f"\nStock 11A timing reached H={stock_min}. Now testing gradual k=0.125..0.50...", flush=True)
    tiers = [
        (0.125, [356, 340, 330, 320]),
        (0.250, [356, 320, 310, 300]),
        (0.375, [356, 300, 290, 280]),
        (0.500, [356, 285, 275, 265]),
    ]
    best_h = stock_min
    for k, hs in tiers:
        ktag = f"k{int(round(k*1000)):03d}"
        print(f"\n--- Tier {ktag} (k={k}) ---", flush=True)
        mk = make_mat_k(22, k)
        e_safe = run_point(f"{ktag}_h{hs[0]}", mk, hs[0])
        results.append(e_safe)
        if not is_clean(e_safe):
            print(f"Tier {ktag} failed safe H=356 check; stopping.", flush=True)
            break
        improved = False
        for h in hs[1:]:
            if h >= best_h:
                continue
            e = run_point(f"{ktag}_h{h}", mk, h)
            results.append(e)
            if is_clean(e):
                best_h = h
                improved = True
            else:
                break
        if not improved and stock_min <= hs[-1]:
            continue
        if not improved:
            print(f"Tier {ktag} did not improve below H={best_h}; stopping.", flush=True)
            break
finally:
    print("\nRestoring stock 0x0880...", flush=True)
    _, tr = make_cells(11)
    restore_patches = [(0xfb33ec, mo)] + tr + SLVS_10B_RESTORE + [(ZAF_ADDR, struct.pack('<I', STOCK_ZAF))]
    cmd = write_patches(restore_patches) + "; " + rec_cmd_with_40(MODE, STOCK_REC) + "; /tmp_wbshd/hp.sh reenter"
    S.run_detached(cmd, wait=45)
    (CAP / "p10u_result.json").write_text(json.dumps(results, indent=2))
    print("Done and restored.", flush=True)
