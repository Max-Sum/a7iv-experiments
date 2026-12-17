"""Safe automated V-Blanking (minimum VMAX margin) prober for Sony A7 IV (v6.02).

Method (Constant-FPS V-Blanking Compression):
  Because the A7 IV drives the sensor with a fixed external XVS frame period
  (59.94/29.97/23.98/119.88 Hz), shrinking VMAX alone does not shorten the
  frame period. Instead, we RAISE HMAX while keeping HMAX * VMAX = stock_H * stock_V
  (so VMAX shrinks proportionally as line time increases). This keeps the frame
  rate 100% locked to XVS while physically pushing the end of active sensor
  readout right up against the next XVS deadline — squeezing real V-blanking
  down to the exact breaking point.

Three pass criteria at every (HMAX, VMAX) point:
  1. Live-view image integrity (mean-normalized mae/max_row + chroma/col_jump/std,
     immune to minor global AE drift while catching banding, tearing, black frames,
     and color shifts)
  2. Actual VD rate (`cpmem t 1500 0x11d05d0`, already in Hz) staying locked to
     reference VD rate within tolerance (catches frame-rate halving or stalls)
  3. SLVS-EC error counters (0x012ba690: drx0 == 0 and drx1 == 0)

Safety: RAM-only CP writes, detached execution with reboot detection, immediate
back-off to stock on any failure, guaranteed stock restore in `finally:`.
"""
import argparse
import json
import struct
import sys
import time
from pathlib import Path
import numpy as np

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
HMAX_TOOLS = REPO / "experiments/hmax-probe/tools"
sys.path[:0] = [str(HMAX_TOOLS), f"{REPO}/tools/emu"]

import emu_drvparam as E  # noqa: E402
import probe_hmax as P  # noqa: E402
import sweep as S  # noqa: E402

CAP_DIR = REPO / "experiments/vblank-probe/captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)

CNT_ADDR = 0x12BA690  # u16 chk, u16 pad, u32 rx0, u32 rx1

# Active readout height in VMAX units (approximate active rows + OB/dummy).
# Used only for reporting estimated V-blank margin; does not gate probing.
MODE_META = {
    0x0880: {"name": "FF 4K 30p (1x1 12b)",   "active_rows": 3966, "active_v_est": 2011},
    0x08C0: {"name": "FF 4K 24p (1x1 12b)",   "active_rows": 3966, "active_v_est": 2011},
    0x0821: {"name": "S35 4K 60p (1x1 11b)",  "active_rows": 2628, "active_v_est": 2656},
    0x08C1: {"name": "S35 4K 24p (1x1 11b)",  "active_rows": 2628, "active_v_est": 2656},
    0x0B20: {"name": "FF HD 60p (3x3 12b)",   "active_rows": 1314, "active_v_est": 1340},
    0x0BC0: {"name": "FF HD 24p (3x3 12b)",   "active_rows": 1314, "active_v_est": 1340},
    0x0AE0: {"name": "FF HD 120p (3x3 11b)",  "active_rows": 1314, "active_v_est": 1340},
    0x0AE1: {"name": "S35 HD 120p (3x3 12b)", "active_rows": 876,  "active_v_est": 900},
    0x0B21: {"name": "S35 HD 60p (1x1 11b)",  "active_rows": 2628, "active_v_est": 2656},
    0x0BC1: {"name": "S35 HD 24p (1x1 11b)",  "active_rows": 2628, "active_v_est": 2656},
    0x5002: {"name": "FF LV 60p (2x2 11b)",   "active_rows": 2336, "active_v_est": 2360},
}


def parse_vd_hz(status_line):
    """Extract VD frequency (Hz) from `hp.sh status` (`cpmem t` already outputs Hz)."""
    parts = status_line.split()
    for i, tok in enumerate(parts):
        if tok == "vd" and i + 1 < len(parts):
            try:
                return round(float(parts[i + 1]), 3)
            except ValueError:
                return None
    return None


def read_slvsec():
    rc, out = P.ssh(f"/tmp_wbshd/cpmem r {CNT_ADDR:#x} 12", timeout=10)
    if rc != 0 or len(out.strip()) < 24:
        return None
    raw = bytes.fromhex(out.strip()[:24])
    chk, _pad, rx0, rx1 = struct.unpack("<HHII", raw)
    return chk, rx0, rx1


def sample_slvsec(seconds=1.2):
    c0 = read_slvsec()
    if c0 is None:
        return None
    time.sleep(seconds)
    c1 = read_slvsec()
    if c1 is None:
        return None
    return {
        "dchk": (c1[0] - c0[0]) & 0xFFFF,
        "drx0": (c1[1] - c0[1]) & 0xFFFFFFFF,
        "drx1": (c1[2] - c0[2]) & 0xFFFFFFFF,
    }


def compare_frame_robust(img, ref, row_limit=12.0):
    """Compare LV frame against reference, removing global scalar luma drift."""
    if img.shape != ref.shape:
        return {"ok": False, "reason": f"shape {img.shape} != {ref.shape}"}
    # Global brightness offset (AE drift) vs chroma shift
    luma_delta = float((img - ref).mean())
    img_adj = np.clip(img - luma_delta, 0.0, 255.0)
    diff = np.abs(img_adj - ref)
    mae = float(diff.mean())
    max_row = float(diff.mean(axis=(1, 2)).max())
    rg_ref = (ref[:, :, 0] - ref[:, :, 1]).mean()
    bg_ref = (ref[:, :, 2] - ref[:, :, 1]).mean()
    rg_img = (img[:, :, 0] - img[:, :, 1]).mean()
    bg_img = (img[:, :, 2] - img[:, :, 1]).mean()
    chroma = float(max(abs(rg_img - rg_ref), abs(bg_img - bg_ref)))
    col_profile = (img_adj - ref).mean(axis=0)
    col_jump = float(np.abs(np.diff(col_profile, axis=0)).max())
    std = float(img.std())

    reasons = []
    if mae > 8.0: reasons.append(f"mae={mae:.2f}")
    if max_row > row_limit: reasons.append(f"max_row={max_row:.2f}")
    if chroma > 6.0: reasons.append(f"chroma={chroma:.2f}")
    if col_jump > 6.0: reasons.append(f"col_jump={col_jump:.2f}")
    if std < 5.0: reasons.append(f"std={std:.2f}")
    return {
        "ok": len(reasons) == 0,
        "reason": ",".join(reasons) if reasons else "clean",
        "mae": round(mae, 2),
        "max_row": round(max_row, 2),
        "chroma": round(chroma, 2),
        "col_jump": round(col_jump, 2),
        "std": round(std, 2),
        "luma_d": round(luma_delta, 2),
    }


def align_down(val, unit):
    return (val // unit) * unit


def probe_vblank(
    mode_id,
    tag=None,
    step_v=64,
    start_v=None,
    floor_v=None,
    frames=2,
    row_limit=12.0,
    vd_tol=0.05,
    slvsec_s=1.2,
):
    """Probe the minimum clean VMAX for `mode_id` at constant FPS (HMAX * VMAX = stock_H * stock_V)."""
    P.ensure_camera_ready()
    act, st_init = P.get_active_mode()
    if act != mode_id:
        raise RuntimeError(f"Active mode is {(act or 0):#x}, expected {mode_id:#x} ({st_init})")

    stock_rec = E.records("a7iv_602")[0][mode_id][1]
    stock_h, stock_v = struct.unpack_from("<II", stock_rec, 0x24)
    tick_mult = struct.unpack_from("<H", stock_rec, 0x10)[0]
    stock_c2 = struct.unpack_from("<H", stock_rec, 0xC2)[0]
    v_unit = max(1, round(stock_v / stock_c2))  # 1 for 0x0880/0x08c0, 2 for 0x0821/0x0b20/0x0ae0...
    base_hv = stock_h * stock_v
    stock_frame_us = tick_mult * base_hv / 72.0

    step_v = max(v_unit, align_down(step_v, v_unit))
    meta = MODE_META.get(mode_id, {})
    active_v_est = meta.get("active_v_est")
    if floor_v is None:
        floor_v = max(v_unit * 100, align_down(int((active_v_est or stock_v * 0.4) * 0.85), v_unit))
    if start_v is None:
        start_v = align_down(stock_v - step_v, v_unit)
    else:
        start_v = align_down(start_v, v_unit)

    tag = tag or f"vb_{mode_id:04x}"
    print(
        f"[{tag}] mode={mode_id:#x} ({meta.get('name', '?')}) "
        f"stock H={stock_h} V={stock_v} (c2={stock_c2}, mult={tick_mult}, v_unit={v_unit}, "
        f"frame={stock_frame_us:.1f}us) | start_v={start_v} step_v={step_v} floor_v={floor_v}",
        flush=True,
    )

    def hv_for_v(v):
        v = align_down(v, v_unit)
        # Strictly floor-divide so H*V NEVER exceeds stock_H*stock_V (external XVS period).
        h = stock_h if v == stock_v else (base_hv // v)
        return h, v

    def apply(v):
        h, v = hv_for_v(v)
        rec = P.compute_record(mode_id, h, v)
        c2 = struct.unpack_from("<H", rec, 0xC2)[0]
        cmd = S.rec_cmd(mode_id, rec) + "; /tmp_wbshd/hp.sh reenter"
        ok, st, rb = S.run_detached(cmd, wait=45)
        return ok, st, rb, h, v, c2

    def restore_stock():
        ok, st, rb = S.run_detached(S.rec_cmd(mode_id, stock_rec) + "; /tmp_wbshd/hp.sh reenter", wait=45)
        if rb or not ok:
            S.wait_camera()
        return st

    tested = {}
    last_ok = stock_v
    first_fail = None

    try:
        ok, st, rb, h_ref, v_ref, c2_ref = apply(stock_v)
        if not ok:
            raise RuntimeError(f"Reference setup failed at stock: {st}")
        time.sleep(0.4)
        ref_paths = P.grab_frames(CAP_DIR / f"{tag}_ref_", count=2)
        if not ref_paths:
            raise RuntimeError("Failed to grab reference LV frames")
        ref_img = P.load_rgb(ref_paths[0])
        self_m = compare_frame_robust(P.load_rgb(ref_paths[1]), ref_img, row_limit=row_limit)
        ref_vd = parse_vd_hz(st)
        print(f"[{tag}] REF H={h_ref} V={v_ref} c2={c2_ref} vd={ref_vd}Hz self={self_m}", flush=True)
        if not self_m["ok"]:
            raise RuntimeError(f"Reference frame not clean: {self_m}")
        tested[stock_v] = {
            "ok": True,
            "reason": "ref",
            "hmax": h_ref,
            "c2": c2_ref,
            "vd_hz": ref_vd,
            "line_us": round(tick_mult * h_ref / 72.0, 4),
            "metrics": self_m,
            "status": st,
        }

        def test_v(v):
            v = align_down(v, v_unit)
            if v in tested:
                return tested[v]["ok"]

            ok, st, rb, h, v, c2 = apply(v)
            line_us = tick_mult * h / 72.0
            vb_lines = (v - active_v_est) if active_v_est is not None else None
            vb_us = round(vb_lines * line_us, 1) if vb_lines is not None else None
            readout_us = round(active_v_est * line_us, 1) if active_v_est is not None else None

            if not ok:
                tested[v] = {
                    "ok": False,
                    "reason": "reboot" if rb else st,
                    "hmax": h,
                    "c2": c2,
                    "line_us": round(line_us, 4),
                    "vblank_est_lines": vb_lines,
                    "vblank_est_us": vb_us,
                    "readout_est_us": readout_us,
                }
                print(
                    f"[{tag}] H={h:4d} V={v:4d} c2={c2:4d} (vb~{vb_lines}L/{vb_us}us) -> "
                    f"FAIL {tested[v]['reason']}",
                    flush=True,
                )
                if rb:
                    S.wait_camera()
                    cur_act, _ = P.get_active_mode()
                    if cur_act != mode_id:
                        raise RuntimeError(f"After reboot camera is in {cur_act:#x}, not {mode_id:#x}")
                    apply(stock_v)
                else:
                    restore_stock()
                    apply(stock_v)
                return False

            time.sleep(0.35)
            vd_hz = parse_vd_hz(st)
            slv = sample_slvsec(slvsec_s) if slvsec_s > 0 else None
            paths = P.grab_frames(CAP_DIR / f"{tag}_v{v}_", count=frames)

            reasons = []
            worst_img = None
            if not paths:
                reasons.append("lv_fail")
            else:
                ms = [compare_frame_robust(P.load_rgb(p), ref_img, row_limit=row_limit) for p in paths]
                if not all(m["ok"] for m in ms):
                    time.sleep(1.2)
                    again = P.grab_frames(CAP_DIR / f"{tag}_v{v}_c", count=2)
                    if again:
                        ms = [compare_frame_robust(P.load_rgb(p), ref_img, row_limit=row_limit) for p in again]
                worst_img = max(ms, key=lambda m: (not m["ok"], m.get("max_row", 0)))
                if not all(m["ok"] for m in ms):
                    reasons.append(f"img({worst_img['reason']})")

            # Check actual VD rate stays locked to ref_vd (catches halving/stalling)
            if vd_hz is not None and ref_vd is not None and ref_vd > 0:
                if abs(vd_hz - ref_vd) / ref_vd > vd_tol:
                    reasons.append(f"vd_drop({vd_hz:.2f}vs{ref_vd:.2f}Hz)")

            # Check SLVS-EC errors
            if slv is not None and (slv["drx0"] > 0 or slv["drx1"] > 0):
                reasons.append(f"slvsec(rx0={slv['drx0']},rx1={slv['drx1']})")

            passed = len(reasons) == 0
            tested[v] = {
                "ok": passed,
                "reason": ",".join(reasons) if reasons else "clean",
                "hmax": h,
                "c2": c2,
                "vd_hz": vd_hz,
                "line_us": round(line_us, 4),
                "vblank_est_lines": vb_lines,
                "vblank_est_us": vb_us,
                "readout_est_us": readout_us,
                "slvsec": slv,
                "metrics": worst_img,
                "status": st,
            }
            mark = "PASS" if passed else "FAIL"
            print(
                f"[{tag}] H={h:4d} V={v:4d} c2={c2:4d} vd={vd_hz}Hz "
                f"vb~{vb_lines}L/{vb_us}us slv={slv} -> {mark} ({tested[v]['reason']})",
                flush=True,
            )
            if not passed:
                apply(stock_v)  # back off immediately
            return passed

        # Phase 1: coarse step-down in VMAX (raising HMAX at constant H*V)
        cur = start_v
        while cur >= floor_v:
            if test_v(cur):
                last_ok = cur
                cur = align_down(cur - step_v, v_unit)
            else:
                first_fail = cur
                break

        # Phase 2: binary search strictly inside (first_fail, last_ok) aligned to v_unit
        if first_fail is not None:
            lo, hi = first_fail, last_ok
            while hi - lo > v_unit:
                mid = align_down((lo + hi) // 2, v_unit)
                if mid <= lo:
                    mid = lo + v_unit
                if mid >= hi:
                    break
                if test_v(mid):
                    hi = mid
                else:
                    lo = mid
            last_ok, first_fail = hi, lo
    finally:
        print(f"[{tag}] restoring stock H={stock_h} V={stock_v}...", flush=True)
        try:
            print(f"[{tag}] restored: {restore_stock()}", flush=True)
        except Exception as e:
            print(f"[{tag}] WARNING restore error: {e}", flush=True)

    max_clean_h, _ = hv_for_v(last_ok)
    min_line_us = tick_mult * max_clean_h / 72.0
    min_vb_lines = (last_ok - active_v_est) if active_v_est is not None else None
    min_vb_us = round(min_vb_lines * min_line_us, 1) if min_vb_lines is not None else None
    max_duty_pct = round((active_v_est / last_ok) * 100.0, 2) if active_v_est else None

    summary = {
        "tag": tag,
        "mode": hex(mode_id),
        "mode_name": meta.get("name", ""),
        "stock_hmax": stock_h,
        "stock_vmax": stock_v,
        "tick_mult": tick_mult,
        "v_unit": v_unit,
        "stock_frame_us": round(stock_frame_us, 2),
        "active_v_est": active_v_est,
        "min_clean_vmax": last_ok,
        "max_clean_hmax": max_clean_h,
        "max_fail_vmax": first_fail,
        "line_us_at_limit": round(min_line_us, 4),
        "min_vblank_est_lines": min_vb_lines,
        "min_vblank_est_us": min_vb_us,
        "max_readout_duty_pct": max_duty_pct,
        "tested": {str(k): v for k, v in sorted(tested.items(), reverse=True)},
    }
    out_json = CAP_DIR / f"{tag}_result.json"
    out_json.write_text(json.dumps(summary, indent=2))
    print(
        f"=== RESULT [{tag}] mode={mode_id:#x}: stock V={stock_v} -> min_clean_V={last_ok} "
        f"(H={max_clean_h}, {min_line_us:.3f}us/vtick, vb~{min_vb_lines}L / {min_vb_us}us, "
        f"duty~{max_duty_pct}%), first_fail_V={first_fail} ===",
        flush=True,
    )
    return summary


def main():
    ap = argparse.ArgumentParser(description="Constant-FPS V-Blanking floor prober for Sony A7 IV (6.02)")
    ap.add_argument("mode", type=lambda x: int(x, 0), help="Drive mode ID (e.g. 0x0880, 0x0821, 0x0b20, 0x0ae0)")
    ap.add_argument("--start-v", type=int, default=None, help="Starting VMAX for downward sweep")
    ap.add_argument("--step", type=int, default=64, help="Coarse downward VMAX step (default: 64)")
    ap.add_argument("--floor", type=int, default=None, help="Safety floor VMAX")
    ap.add_argument("--tag", default=None, help="Run tag for output files")
    ap.add_argument("--frames", type=int, default=2, help="LV frames to grab per point")
    ap.add_argument("--slvsec-s", type=float, default=1.2, help="SLVS-EC error sampling duration in seconds (0=skip)")
    args = ap.parse_args()
    probe_vblank(
        args.mode,
        tag=args.tag,
        step_v=args.step,
        start_v=args.start_v,
        floor_v=args.floor,
        frames=args.frames,
        slvsec_s=args.slvsec_s,
    )


if __name__ == "__main__":
    main()
