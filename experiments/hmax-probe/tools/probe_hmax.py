"""Safe automated HMAX prober for Sony A7 IV (6.02).

Uses:
  - tools/emu/emu_drvparam.py (Unicorn) to compute the exact 0x15c drive record for any (HMAX, VMAX)
  - /tmp_wbshd/cpmem + /tmp_wbshd/hp.sh over SSH to patch CP RAM (RAM-only, never flashes)
  - sonylv.py over SSH-forwarded PTP/IP (127.0.0.1:15740) to grab live-view JPEGs
  - ffmpeg + numpy to detect any image corruption (vertical banding, horizontal glitch lines, chroma shift, blank frame)

Safety strategy:
  - Always step down conservatively from stock HMAX (default step=4).
  - Stop going lower IMMEDIATELY on the first failure; never push past a failure.
  - Binary-search only between (first_fail, last_ok) to pinpoint the exact minimum clean HMAX.
  - Always restore stock record bytes in a finally block.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path
import numpy as np

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
sys.path[:0] = [f"{REPO}/tools/emu"]
import emu_drvparam as E

CAM_HOST = os.environ.get("CAM_HOST", "service@<camera-ip>")
TOOLS_DIR = REPO / "experiments/hmax-probe/tools"
CAP_DIR = REPO / "experiments/hmax-probe/captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)

CP_BYTES = (REPO / "firmware/CPAPP-B.BIN").read_bytes()
BASE = 0x108000
IDS = struct.unpack_from("<30I", CP_BYTES, 0xC98330 - BASE)


def ssh(cmd, timeout=25):
    try:
        r = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=6", "-o", "BatchMode=yes", CAM_HOST, cmd],
            capture_output=True, text=True, timeout=timeout,
        )
        lines = [
            l for l in (r.stdout + "\n" + r.stderr).splitlines()
            if l.strip() and not any(w in l for w in ("WARN", "session", "upgraded", "openssh", "Permanently added"))
        ]
        return r.returncode, "\n".join(lines)
    except subprocess.TimeoutExpired:
        return 254, "TIMEOUT"


def ensure_camera_ready():
    """Ensure SSH is up, /tmp_wbshd tools exist, and PTP/IP SSH tunnel is alive."""
    for _ in range(15):
        rc, out = ssh("test -x /tmp_wbshd/cpmem && test -x /tmp_wbshd/hp.sh && echo OK || echo NEED_UPLOAD", timeout=10)
        if rc == 0 and ("OK" in out or "NEED_UPLOAD" in out):
            if "NEED_UPLOAD" in out:
                subprocess.run(
                    ["scp", "-q", str(TOOLS_DIR / "cpmem"), str(TOOLS_DIR / "hp.sh"), f"{CAM_HOST}:/tmp_wbshd/"],
                    check=True, stderr=subprocess.DEVNULL,
                )
                ssh("chmod +x /tmp_wbshd/cpmem /tmp_wbshd/hp.sh")
            break
        time.sleep(2)
    else:
        raise RuntimeError("Camera SSH unreachable")

    # Ensure tunnel on 127.0.0.1:15740
    if subprocess.run(["nc", "-z", "-w1", "127.0.0.1", "15740"], capture_output=True).returncode != 0:
        subprocess.run(["pkill", "-f", "15740:127.0.0.1:15740"], capture_output=True)
        time.sleep(0.3)
        subprocess.run(
            ["ssh", "-f", "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=15",
             "-L", "15740:127.0.0.1:15740", CAM_HOST],
            check=True, stderr=subprocess.DEVNULL,
        )
        time.sleep(0.8)


def grab_frames(prefix, count=2):
    """Grab `count` live-view JPEGs via sonylv.py. Returns list of Paths or None on failure."""
    r = subprocess.run(
        ["python3", str(TOOLS_DIR / "sonylv.py"), str(prefix), str(count)],
        capture_output=True, text=True, timeout=25,
    )
    if r.returncode != 0:
        # Retry once after restarting tunnel
        subprocess.run(["pkill", "-f", "15740:127.0.0.1:15740"], capture_output=True)
        time.sleep(0.5)
        ensure_camera_ready()
        r = subprocess.run(
            ["python3", str(TOOLS_DIR / "sonylv.py"), str(prefix), str(count)],
            capture_output=True, text=True, timeout=25,
        )
        if r.returncode != 0:
            return None
    paths = [Path(f"{prefix}{i}.jpg") for i in range(count)]
    if all(p.is_file() and p.stat().st_size > 1000 for p in paths):
        return paths
    return None


def load_rgb(path):
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    w, h = map(int, p.stdout.strip().split(","))
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).astype(np.float32)


def compare_frame(img, ref):
    if img.shape != ref.shape:
        return {"ok": False, "reason": f"shape {img.shape} != {ref.shape}"}
    diff = np.abs(img - ref)
    mae = float(diff.mean())
    max_row = float(diff.mean(axis=(1, 2)).max())
    rg_ref = (ref[:, :, 0] - ref[:, :, 1]).mean()
    bg_ref = (ref[:, :, 2] - ref[:, :, 1]).mean()
    rg_img = (img[:, :, 0] - img[:, :, 1]).mean()
    bg_img = (img[:, :, 2] - img[:, :, 1]).mean()
    chroma = float(max(abs(rg_img - rg_ref), abs(bg_img - bg_ref)))
    col_profile = (img - ref).mean(axis=0)
    col_jump = float(np.abs(np.diff(col_profile, axis=0)).max())
    std = float(img.std())

    reasons = []
    if mae > 8.0: reasons.append(f"mae={mae:.2f}")
    if max_row > 15.0: reasons.append(f"max_row={max_row:.2f}")
    if chroma > 5.0: reasons.append(f"chroma={chroma:.2f}")
    if col_jump > 5.0: reasons.append(f"col_jump={col_jump:.2f}")
    if std < 5.0: reasons.append(f"std={std:.2f}")
    return {
        "ok": len(reasons) == 0,
        "reason": ",".join(reasons) if reasons else "clean",
        "mae": round(mae, 2),
        "max_row": round(max_row, 2),
        "chroma": round(chroma, 2),
        "col_jump": round(col_jump, 2),
        "std": round(std, 2),
    }


def compute_record(mode_id, hmax, vmax, extra_patches=None):
    idx = IDS.index(mode_id)
    t2c = 0xC98AB0 + idx * 24
    patches = list(extra_patches or [])
    patches.append((t2c + 0, struct.pack("<II", hmax, vmax)))
    patches.append((t2c + 12, struct.pack("<II", hmax, vmax)))
    recs, log = E.records("a7iv_602", patches)
    if log or recs[mode_id][2] is not None:
        raise RuntimeError(f"Unicorn error for mode {mode_id:#x} H={hmax} V={vmax}: {log} {recs[mode_id][2]}")
    return recs[mode_id][1]


def patch_record_cmd(mode_id, rec_bytes):
    idx = IDS.index(mode_id)
    rec_addr = 0x1FD1224 + idx * 0x15C
    # Patch +0x24..+0x3b and +0xac..+0x15b (preserves runtime fields at +0x00..+0x23)
    return (
        f"/tmp_wbshd/cpmem w {rec_addr + 0x24:#x} {rec_bytes[0x24:0x3c].hex()} >/dev/null; "
        f"/tmp_wbshd/cpmem w {rec_addr + 0xac:#x} {rec_bytes[0xac:0x15c].hex()} >/dev/null"
    )


def get_active_mode():
    rc, out = ssh("/tmp_wbshd/hp.sh status")
    if rc != 0:
        return None, out
    parts = out.split()
    if len(parts) >= 2 and parts[0] == "mode":
        mode_hex = parts[1]
        mode_id = struct.unpack("<I", bytes.fromhex(mode_hex))[0]
        return mode_id, out
    return None, out


def probe_mode(mode_id, step=4, min_hmax=100, tag=None, frames=2, dry_hi=None):
    ensure_camera_ready()
    active, status = get_active_mode()
    print(f"Active camera status: {status} (mode={(active or 0):#x})", flush=True)
    if active != mode_id:
        raise RuntimeError(f"Expected active mode {mode_id:#x}, got {(active or 0):#x}")

    stock_recs, _ = E.records("a7iv_602")
    stock_rec = stock_recs[mode_id][1]
    stock_h, stock_v = struct.unpack_from("<II", stock_rec, 0x24)
    base_hv = stock_h * stock_v
    tag = tag or f"m{mode_id:04x}"
    print(f"Probing mode {mode_id:#x} ({tag}): stock HMAX={stock_h} VMAX={stock_v} (H*V={base_hv}), step={step}", flush=True)

    # Grab reference frames at stock
    ref_paths = grab_frames(CAP_DIR / f"{tag}_ref_", count=2)
    if not ref_paths:
        raise RuntimeError("Failed to grab stock reference frames")
    ref_img = load_rgb(ref_paths[0])
    # Sanity check ref[1] vs ref[0]
    sanity = compare_frame(load_rgb(ref_paths[1]), ref_img)
    print(f"  stock self-check: {sanity}", flush=True)

    tested = {stock_h: {"ok": True, "reason": "stock_ref", "metrics": sanity}}

    def restore_stock_now():
        ensure_camera_ready()
        ssh(patch_record_cmd(mode_id, stock_rec) + "; /tmp_wbshd/hp.sh reenter", timeout=30)

    def test_hmax(h):
        if h in tested:
            return tested[h]["ok"]
        v = stock_v if h == stock_h else round(base_hv / h)
        rec = compute_record(mode_id, h, v)
        cmd = patch_record_cmd(mode_id, rec) + "; /tmp_wbshd/hp.sh reenter; /tmp_wbshd/hp.sh status"
        rc, out = ssh(cmd, timeout=30)
        if rc != 0:
            print(f"  HMAX={h:4d} VMAX={v:4d} -> SSH/CAM ERROR rc={rc}: {out}", flush=True)
            tested[h] = {"ok": False, "reason": f"ssh_err_{rc}", "status": out}
            time.sleep(5)
            ensure_camera_ready()
            return False
        time.sleep(0.8)
        paths = grab_frames(CAP_DIR / f"{tag}_h{h}_", count=frames)
        if not paths:
            print(f"  HMAX={h:4d} VMAX={v:4d} -> LV GRAB FAILED (restoring stock immediately)", flush=True)
            tested[h] = {"ok": False, "reason": "lv_grab_fail", "status": out}
            restore_stock_now()
            return False
        worst = None
        all_ok = True
        for p in paths:
            m = compare_frame(load_rgb(p), ref_img)
            if not m["ok"]:
                all_ok = False
            if worst is None or (not m["ok"] and worst["ok"]) or m.get("mae", 0) > worst.get("mae", 0):
                worst = m
        res = {"ok": all_ok, "reason": worst["reason"], "metrics": worst, "status": out}
        tested[h] = res
        mark = "PASS" if all_ok else "FAIL"
        print(f"  HMAX={h:4d} VMAX={v:4d} -> {mark} ({worst['reason']}) mae={worst.get('mae')} row={worst.get('max_row')} chr={worst.get('chroma')} col={worst.get('col_jump')}", flush=True)
        if not all_ok:
            # Back off to stock immediately so we never transition out of a corrupted sensor state
            restore_stock_now()
        return all_ok

    last_ok = stock_h
    first_fail = None
    try:
        # Phase 1: conservative step-down until first failure
        cur = (dry_hi if dry_hi is not None else stock_h) - step
        while cur >= min_hmax:
            ok = test_hmax(cur)
            if ok:
                last_ok = cur
                cur -= step
            else:
                first_fail = cur
                break

        # Phase 2: binary search strictly inside (first_fail, last_ok)
        if first_fail is not None:
            lo, hi = first_fail, last_ok
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if test_hmax(mid):
                    hi = mid
                else:
                    lo = mid
            last_ok = hi
            first_fail = lo
    finally:
        # Always restore stock record!
        print(f"Restoring stock mode {mode_id:#x} (HMAX={stock_h} VMAX={stock_v})...", flush=True)
        try:
            ensure_camera_ready()
            rc, out = ssh(patch_record_cmd(mode_id, stock_rec) + "; /tmp_wbshd/hp.sh reenter; /tmp_wbshd/hp.sh status", timeout=30)
            print(f"  restored: rc={rc} {out}", flush=True)
        except Exception as e:
            print(f"  WARNING restore error: {e}", flush=True)

    summary = {
        "mode": hex(mode_id),
        "tag": tag,
        "stock_hmax": stock_h,
        "stock_vmax": stock_v,
        "min_clean_hmax": last_ok,
        "max_fail_hmax": first_fail,
        "min_line_us": round(last_ok / 72.0, 4),
        "stock_line_us": round(stock_h / 72.0, 4),
        "tested": {str(k): v for k, v in sorted(tested.items(), reverse=True)},
    }
    out_json = CAP_DIR / f"{tag}_result.json"
    out_json.write_text(json.dumps(summary, indent=2))
    print(f"=== RESULT {tag} ({mode_id:#x}): stock={stock_h} -> min_clean={last_ok} ({last_ok/72:.3f} us), max_fail={first_fail} ===", flush=True)
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", type=lambda x: int(x, 0), help="Drive mode ID (e.g. 0x880)")
    ap.add_argument("--step", type=int, default=4, help="Conservative downward step (default 4)")
    ap.add_argument("--min-hmax", type=int, default=100)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--frames", type=int, default=2)
    args = ap.parse_args()
    probe_mode(args.mode, step=args.step, min_hmax=args.min_hmax, tag=args.tag, frames=args.frames)
