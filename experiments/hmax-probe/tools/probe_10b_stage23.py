"""probe_10b_stage23: Careful, staged 10-bit ADC timing compression on r01=22 (S35 10-bit, r40=3).
Stage 2: Shift ONLY the 18 edge regs Sony itself shifted in 11A->11B (by -4 from 11A), test H=356, 350, 346.
Stage 3: Gradually extrapolate pure digital timing regs (k=0.125 -> 0.25 -> 0.375 -> 0.50),
         NEVER touching analog bias regs (0x0176, 0x03ea, 0x03ee).
         Each k-tier verifies clean image at safe H=356 before lowering HMAX."""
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

# Exact 18 edge regs Sony shifted by -2 between 11A (c14) and 11B (c07)
EDGE_11B_OFFS = {
    0x014a, 0x0152, 0x015e, 0x0166,
    0x01de, 0x01fe, 0x02e6, 0x0302,
    0x021e, 0x031e,
    0x0226, 0x022a, 0x022e, 0x023a, 0x0246, 0x03be,
    0x0322, 0x032a,
}

# Analog bias/current & small config regs — NEVER touch in Stage 3
SKIP_OFFS = {
    0x0176, 0x019a, 0x01e2, 0x0202, 0x02ea, 0x0306,
    0x02ae, 0x02b2, 0x02b6, 0x02ba, 0x02be,
    0x02c2, 0x02c6, 0x02ca, 0x02ce,
    0x03ea, 0x03ee,
}
PAIR16_ROWS = {119, 121, 123, 125}  # 0x03fa/fe, 0x0402/06, 0x040a/0e, 0x0412/16
PAIR16_HI_ROWS = {120, 122, 124, 126}

def make_mat_stage2(r01_val, edge_delta=4):
    """Base = stock 11A (c14); only shift the 18 Sony 11B edge regs by -edge_delta and 0x03fa -> 288."""
    m = bytearray(mo)
    for r in range(130):
        o = r * 24
        off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
        if off == 0x3e:
            m[o + 10] = r01_val
        elif off >= 0x13e:
            v11 = mo[o + 4 + 14]
            if off in EDGE_11B_OFFS:
                m[o + 10] = max(4, v11 - edge_delta)
            elif r == 119:
                m[o + 10] = 288 & 0xff
            elif r == 120:
                m[o + 10] = (288 >> 8) & 0xff
            else:
                m[o + 10] = v11
    return bytes(m)

def make_mat_k(r01_val, k_scale):
    """Base = stock 11A (c14); extrapolate v = v11A - k*(v12 - v11A) on pure digital timing regs."""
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
            v_new = max(16, int(round(v11 - k_scale * (v12 - v11))))
            m[o + 10] = v_new & 0xff
            m[o_hi + 10] = (v_new >> 8) & 0xff
            continue
        v12 = mo[o + 4 + 6]
        v11 = mo[o + 4 + 14]
        if off not in SKIP_OFFS and v12 > v11:
            m[o + 10] = max(4, int(round(v11 - k_scale * (v12 - v11))))
        else:
            m[o + 10] = v11
    return bytes(m)

T28_ADDR = 0xC98948 + IDX * 12 + 4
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
    paths = P.grab_frames(str(CAP / f"p10s23_{tag}_"), count=1)
    if paths:
        im = P.load_rgb(paths[0])
        entry["mean"] = round(float(im.mean()), 2)
        entry["std"] = round(float(im.std()), 2)
        # Active S35 region inside 1024x576 LV is roughly left 56% x top 69%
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
    print("=== Stage 2: Only 18 Sony 11B edge regs shifted -4 from 11A ===", flush=True)
    m_s2 = make_mat_stage2(22, edge_delta=4)
    for h in [356, 350, 346]:
        e = run_point(f"s2_e4_h{h}", m_s2, h)
        results.append(e)
        if not is_clean(e):
            break

    print("\n=== Stage 3: Gradual digital timing extrapolation ===", flush=True)
    tiers = [
        (0.125, [356, 350, 344, 338]),
        (0.250, [356, 336, 328, 320]),
        (0.375, [356, 316, 308, 300]),
        (0.500, [356, 296, 290, 284]),
    ]
    for k, hs in tiers:
        ktag = f"k{int(round(k*1000)):03d}"
        print(f"\n--- Tier {ktag} (k={k}) ---", flush=True)
        mk = make_mat_k(22, k)
        # Always verify safe H=356 first!
        e_safe = run_point(f"s3_{ktag}_h{hs[0]}", mk, hs[0])
        results.append(e_safe)
        if not is_clean(e_safe):
            print(f"Tier {ktag} failed safe H=356 check; stopping Stage 3.", flush=True)
            break
        tier_broke_below_351 = False
        for h in hs[1:]:
            e = run_point(f"s3_{ktag}_h{h}", mk, h)
            results.append(e)
            if is_clean(e):
                tier_broke_below_351 = True
            else:
                break
        if not tier_broke_below_351:
            print(f"Tier {ktag} did not improve HMAX; stopping Stage 3.", flush=True)
            break
finally:
    print("\nRestoring stock 0x0880...", flush=True)
    _, tr = make_cells(11)
    restore_patches = [(0xfb33ec, mo)] + tr + SLVS_10B_RESTORE + [(ZAF_ADDR, struct.pack('<I', STOCK_ZAF))]
    cmd = write_patches(restore_patches) + "; " + rec_cmd_with_40(MODE, STOCK_REC) + "; /tmp_wbshd/hp.sh reenter"
    S.run_detached(cmd, wait=45)
    (CAP / "p10s23_result.json").write_text(json.dumps(results, indent=2))
    print("Done and restored.", flush=True)
