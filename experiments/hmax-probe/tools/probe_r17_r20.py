"""probe_r17_r20: verify hidden r01=17 (FF 16:9 11-bit) and r01=20 (S35 16:9 12-bit)."""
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
def make_mat(r01_val, use_11b_timing):
    m = bytearray(mo)
    for r in range(130):
        o = r * 24
        off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
        if off == 0x3e:
            m[o + 10] = r01_val
        elif use_11b_timing and off >= 0x13e:
            m[o + 10] = mo[o + 18]  # col 14 11-bit timing
    return bytes(m)

def make_cells(bits):
    if bits == 11:
        c = [
            (0xC98600 + IDX*28 + 10, 0x010b, 0x010c),
            (0xC99230 + IDX*28 + 4,  402, 518),
            (0xC99230 + IDX*28 + 14, 16832, 16912),
            (0xD96538 + IDX*18 + 12, 2500, 1600),
        ]
    else:
        c = [
            (0xC98600 + IDX*28 + 10, 0x010c, 0x010c),
            (0xC99230 + IDX*28 + 4,  518, 518),
            (0xC99230 + IDX*28 + 14, 16912, 16912),
            (0xD96538 + IDX*18 + 12, 1600, 1600),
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

def measure_valid_x(im, ref):
    # Find rightmost column where frame matches ref (or has normal chroma, not purple/dead bar)
    diff = np.abs(im - ref).mean(axis=(0, 2))  # (1024,)
    # Also check vertical gradient (dead bar has near-zero vertical grad)
    vgrad = np.abs(np.diff(im, axis=0)).mean(axis=(0, 2))
    x_clean = 1024
    for x in range(100, 1014):
        if np.all(vgrad[x:x+10] < 1.5) or np.mean(diff[x:x+10]) > 25.0:
            x_clean = x
            break
    return x_clean

def run_point(tag, r01_val, bits, hmax, ref_im=None):
    vmax = (HV // hmax) - 2
    tp, _ = make_cells(bits)
    rec = P.compute_record(MODE, hmax, vmax, extra_patches=tp)
    zaf = (hmax * 11) // 2
    patches = [(0xfb33ec, make_mat(r01_val, bits == 11))] + tp + [(ZAF_ADDR, struct.pack('<I', zaf))]
    cmd = write_patches(patches) + "; " + S.rec_cmd(MODE, rec) + "; /tmp_wbshd/hp.sh reenter"
    ok, st, rb = S.run_detached(cmd, wait=40)
    entry = {"tag": tag, "r01": r01_val, "bits": bits, "h": hmax, "v": vmax, "ok": ok, "status": st, "reboot": rb}
    if rb or not ok:
        print(f"[{tag}] FAIL: {st} rb={rb}", flush=True)
        S.wait_camera()
        return entry
    s0 = read_slvs()
    time.sleep(2.0)
    s1 = read_slvs()
    if s0 and s1:
        entry["dchk"] = (s1[0] - s0[0]) & 0xffff
        entry["drx0"] = (s1[1] - s0[1]) & 0xffffffff
        entry["drx1"] = (s1[2] - s0[2]) & 0xffffffff
    paths = P.grab_frames(str(CAP / f"pr1720_{tag}_"), count=1)
    if paths:
        im = P.load_rgb(paths[0])
        entry["mean"] = round(float(im.mean()), 2)
        entry["std"] = round(float(im.std()), 2)
        entry["file"] = str(paths[0])
        if ref_im is not None:
            xc = measure_valid_x(im, ref_im)
            entry["x_clean"] = xc
            entry["w_px"] = round(xc / 1024 * 7008)
    print(f"[{tag}] {entry}", flush=True)
    return entry

P.ensure_camera_ready()
ref_paths = P.grab_frames(str(CAP / "pr1720_ref_"), count=1)
ref_im = P.load_rgb(ref_paths[0]) if ref_paths else None

results = []
try:
    # Part 1: r01 = 17 (FF 16:9 11-bit)
    for h in [440, 420, 400, 380, 356]:
        e = run_point(f"r17_11b_h{h}", 17, 11, h, ref_im=ref_im)
        results.append(e)
        if e["reboot"] or not e["ok"]:
            break

    # Part 2: r01 = 20 (S35 16:9 12-bit)
    for h in [488, 484, 483, 482]:
        e = run_point(f"r20_12b_h{h}", 20, 12, h)
        results.append(e)
        if e["reboot"] or not e["ok"]:
            break
finally:
    print("\nRestoring stock 0x0880...", flush=True)
    _, tr = make_cells(11)
    restore_patches = [(0xfb33ec, mo)] + tr + [(ZAF_ADDR, struct.pack('<I', STOCK_ZAF))]
    cmd = write_patches(restore_patches) + "; " + S.rec_cmd(MODE, STOCK_REC) + "; /tmp_wbshd/hp.sh reenter"
    S.run_detached(cmd, wait=45)
    (CAP / "pr1720_result.json").write_text(json.dumps(results, indent=2))
    print("Done and restored.", flush=True)
