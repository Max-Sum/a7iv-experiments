"""probe_10b_0821_v2: Test our smoking-gun hypothesis on native 0x0821 + r01=22 (S35 10-bit, r40=3):
k=0.125 broke the H=348 blackout wall (sharp image at H=346, just black-level/purple lifted).
Now test k=0.125 at H=349/348/347, then k=0.25/0.375/0.50 starting at safe H=356 -> H=346 -> downward!"""
import json, struct, sys, time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent)]
import sweep as S
P = S.P

CP, B = P.CP_BYTES, 0x108000
MODE = 0x0821
IDX = P.IDS.index(MODE)
HV = 356 * 3374
CAP = P.CAP_DIR
A = "/usr/bin/app_monio.elf write param"

mo = bytes(CP[0xfb33ec - B:0xfb401c - B])

SKIP_OFFS = {
    0x0176, 0x019a, 0x01e2, 0x0202, 0x02ea, 0x0306,
    0x02ae, 0x02b2, 0x02b6, 0x02ba, 0x02be,
    0x02c2, 0x02c6, 0x02ca, 0x02ce,
    0x03ea, 0x03ee,
}
PAIR16_ROWS = {119, 121, 123, 125}
PAIR16_HI_ROWS = {120, 122, 124, 126}

def make_mat_0821(r01_val=22, k_scale=0.0):
    m = bytearray(mo)
    for r in range(130):
        o = r * 24
        off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
        if off == 0x3e:
            m[o + 18] = r01_val
            continue
        if off < 0x13e or r in PAIR16_HI_ROWS:
            continue
        if r in PAIR16_ROWS:
            o_hi = (r + 1) * 24
            v12 = mo[o + 4 + 6] | (mo[o_hi + 4 + 6] << 8)
            v11 = mo[o + 4 + 14] | (mo[o_hi + 4 + 14] << 8)
            v_new = max(16, int(round(v11 - k_scale * (v12 - v11)))) if k_scale > 0 else v11
            m[o + 18] = v_new & 0xff
            m[o_hi + 18] = (v_new >> 8) & 0xff
            continue
        v12 = mo[o + 4 + 6]
        v11 = mo[o + 4 + 14]
        if k_scale > 0 and off not in SKIP_OFFS and v12 > v11:
            m[o + 18] = max(4, int(round(v11 - k_scale * (v12 - v11))))
        else:
            m[o + 18] = v11
    return bytes(m)

T28_ADDR = 0xC98948 + IDX * 12 + 4
BITS_ADDR = 0xC98600 + IDX * 28 + 10
SLVS_10B_PATCH = [
    (T28_ADDR, struct.pack('<I', 3)),
    (BITS_ADDR, struct.pack('<H', 0x010a)),
]
SLVS_10B_RESTORE = [
    (T28_ADDR, struct.pack('<I', 2)),
    (BITS_ADDR, struct.pack('<H', 0x010b)),
]
STOCK_REC = P.compute_record(MODE, 356, 3374)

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

def switch_s35(val):
    ok, st, rb = S.run_detached(f"{A} setting_super_35mm {val}; sleep 1.5; /tmp_wbshd/hp.sh reenter", wait=50)
    print(f"[switch_s35 {val}] ok={ok} st={st} rb={rb}", flush=True)
    return ok, st

def run_point(tag, mat_bytes, hmax, ref_im=None):
    vmax = round(HV / hmax)
    rec = P.compute_record(MODE, hmax, vmax, extra_patches=SLVS_10B_PATCH)
    patches = [(0xfb33ec, mat_bytes)] + SLVS_10B_PATCH
    cmd = write_patches(patches) + "; " + rec_cmd_with_40(MODE, rec) + "; /tmp_wbshd/hp.sh reenter"
    ok, st, rb = S.run_detached(cmd, wait=40)
    entry = {"tag": tag, "h": hmax, "v": vmax, "ok": ok, "status": st, "reboot": rb}
    if rb or not ok:
        print(f"[{tag}] FAIL: {st} rb={rb}", flush=True)
        S.wait_camera()
        return entry, None
    s0 = read_slvs()
    time.sleep(1.5)
    s1 = read_slvs()
    if s0 and s1:
        entry["dchk"] = (s1[0] - s0[0]) & 0xffff
        entry["drx0"] = (s1[1] - s0[1]) & 0xffffffff
        entry["drx1"] = (s1[2] - s0[2]) & 0xffffffff
    paths = P.grab_frames(str(CAP / f"p10v2_{tag}_"), count=1)
    im = None
    if paths:
        im = P.load_rgb(paths[0])
        entry["mean"] = round(float(im.mean()), 2)
        entry["std"] = round(float(im.std()), 2)
        entry["file"] = str(paths[0])
        if ref_im is not None:
            entry["cmp"] = P.compare_frame(im, ref_im)
    print(f"[{tag}] {entry}", flush=True)
    return entry, im

def is_clean(e):
    if not e["ok"] or e["reboot"]:
        return False
    if e.get("drx0", 1) != 0 or e.get("drx1", 1) != 0:
        return False
    if "cmp" in e:
        return e["cmp"]["ok"] and e["cmp"].get("max_row", 0) <= 8.0
    return e.get("std", 0) > 15.0

P.ensure_camera_ready()
results = []
try:
    ok, st = switch_s35("SUPER_35MM_ON")
    if not ok or "21080000" not in st:
        raise RuntimeError(f"Failed to enter 0x0821: {st}")

    m0 = make_mat_0821(22, 0.0)
    e_ref, ref_im = run_point("ref_h356", m0, 356)
    results.append(e_ref)

    tiers = [
        (0.125, [349, 348, 347]),
        (0.250, [356, 346, 340, 334, 328, 322]),
        (0.375, [356, 334, 326, 318, 310, 302]),
        (0.500, [356, 318, 306, 296, 290, 284]),
    ]
    for k, hs in tiers:
        ktag = f"k{int(round(k*1000)):03d}"
        print(f"\n=== Tier {ktag} (k={k}) ===", flush=True)
        mk = make_mat_0821(22, k)
        for idx_h, h in enumerate(hs):
            e, _ = run_point(f"{ktag}_h{h}", mk, h, ref_im=ref_im)
            results.append(e)
            if idx_h == 0 and h == 356 and not is_clean(e):
                print(f"Tier {ktag} failed safe H=356; stopping ALL tiers.", flush=True)
                raise StopIteration
            if not is_clean(e):
                # Stop this tier, move to next tier (unless safe check failed)
                break
except StopIteration:
    pass
finally:
    print("\nRestoring stock 0x0821 and SUPER_35MM_AUTO...", flush=True)
    restore_patches = [(0xfb33ec, mo)] + SLVS_10B_RESTORE
    cmd = write_patches(restore_patches) + "; " + rec_cmd_with_40(MODE, STOCK_REC) + "; /tmp_wbshd/hp.sh reenter"
    S.run_detached(cmd, wait=45)
    switch_s35("SUPER_35MM_AUTO")
    (CAP / "p10v2_result.json").write_text(json.dumps(results, indent=2))
    print("Done and restored.", flush=True)
