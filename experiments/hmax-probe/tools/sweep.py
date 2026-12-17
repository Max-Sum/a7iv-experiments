"""sweep: careful HMAX descent with reboot detection. RAM-only camera writes.

Each step runs detached on the camera (nohup) so an SSH drop during the playback
re-entry does not abort it. A step counts as FAIL when the picture is broken,
the live view cannot be grabbed, or the camera rebooted (uptime went backwards).
After any FAIL the stock record is put back before the next step.
"""
import json, struct, sys, time
from pathlib import Path
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[3] / "tools/emu")]
import probe_hmax as P
import emu_drvparam as E

LOG = "/tmp_wbshd/ap.log"


def uptime():
    rc, out = P.ssh("cat /proc/uptime", timeout=10)
    try:
        return float(out.split()[0]) if rc == 0 else None
    except (ValueError, IndexError):
        return None


def run_detached(cmd, wait=40):
    """Run cmd on the camera in the background; return (ok, status_line, rebooted)."""
    t0 = uptime()
    body = "trap '' HUP\n" + cmd + "\n/tmp_wbshd/hp.sh status\necho DONE\n"
    import subprocess
    subprocess.run(["ssh", "-o", "ConnectTimeout=6", "-o", "BatchMode=yes", P.CAM_HOST, "cat > /tmp_wbshd/job.sh"],
                   input=body, text=True, capture_output=True, timeout=20)
    P.ssh(f"rm -f {LOG}; (trap '' HUP; sh /tmp_wbshd/job.sh > {LOG} 2>&1 < /dev/null &) ", timeout=15)
    end = time.time() + wait
    while time.time() < end:
        time.sleep(0.7)
        rc, out = P.ssh(f"cat {LOG} 2>/dev/null", timeout=10)
        if rc == 0 and "DONE" in out:
            st = next((l for l in out.splitlines() if l.startswith("mode ")), "")
            return True, st, False
        t1 = uptime()
        if t0 is not None and t1 is not None and t1 < t0:
            return False, "REBOOT", True
    t1 = uptime()
    return False, "TIMEOUT", (t0 is not None and t1 is not None and t1 < t0)


def wait_camera():
    for _ in range(60):
        if uptime() is not None:
            break
        time.sleep(3)
    time.sleep(4)
    P.ensure_camera_ready()


def rec_cmd(mode, rec):
    i = P.IDS.index(mode)
    R = 0x1FD1224 + i * 0x15C
    return "; ".join([
        f"/tmp_wbshd/cpmem w {R+0x12:#x} {rec[0x12:0x14].hex()} >/dev/null",
        f"/tmp_wbshd/cpmem w {R+0x24:#x} {rec[0x24:0x3c].hex()} >/dev/null",
        f"/tmp_wbshd/cpmem w {R+0xac:#x} {rec[0xac:0x15c].hex()} >/dev/null",
    ])


def writes_cmd(plist):
    return "; ".join(f"/tmp_wbshd/cpmem w {a:#x} {b.hex()} >/dev/null" for a, b in plist)


def probe(mode, tag, start_h, step=4, ref_h=None, cp_patches=(), cp_restore=(), table_patches=(),
          floor=200, frames=1, row_limit=6.0):
    """cp_patches: live CP RAM writes that define the custom mode (and cp_restore undoes them).
    table_patches: the same, fed to the emulator so the record is rebuilt consistently."""
    P.ensure_camera_ready()
    stock = E.records("a7iv_602")[0][mode][1]
    sh, sv = struct.unpack_from("<II", stock, 0x24)
    hv = sh * sv
    ref_h = ref_h or sh
    setup = writes_cmd(list(cp_patches))

    def apply(h, with_setup=False):
        v = sv if h == sh else round(hv / h)
        rec = P.compute_record(mode, h, v, extra_patches=list(table_patches))
        parts = ([setup] if with_setup and setup else []) + [rec_cmd(mode, rec), "/tmp_wbshd/hp.sh reenter"]
        return run_detached("; ".join(parts)), v

    def restore_stock():
        cmd = "; ".join(p for p in [writes_cmd(list(cp_restore)), rec_cmd(mode, stock), "/tmp_wbshd/hp.sh reenter"] if p)
        ok, st, rb = run_detached(cmd)
        if rb or not ok:
            wait_camera()  # a reboot already restored stock
        return st

    tested = {}
    def strict(m):
        if m["ok"] and m.get("max_row", 0) > row_limit:
            m = dict(m, ok=False, reason=f"max_row={m['max_row']}")
        return m

    try:
        act, _ = P.get_active_mode()
        if act != mode:
            raise RuntimeError(f"active mode {act:#x} is not {mode:#x}")
        (ok, st, rb), v = apply(ref_h, with_setup=True)
        if not ok:
            raise RuntimeError(f"reference setup failed: {st}")
        time.sleep(0.3)
        refp = P.grab_frames(P.CAP_DIR / f"{tag}_ref_", count=2)
        if not refp:
            raise RuntimeError("no reference frames")
        ref = P.load_rgb(refp[0])
        selfm = strict(P.compare_frame(P.load_rgb(refp[1]), ref))
        print(f"[{tag}] ref H={ref_h} {st} self={selfm}", flush=True)
        if not selfm["ok"]:
            raise RuntimeError("reference picture not clean")
        tested[ref_h] = {"ok": True, "reason": "ref", "metrics": selfm}

        def test(h):
            if h in tested:
                return tested[h]["ok"]
            (ok, st, rb), v = apply(h)
            if not ok:
                tested[h] = {"ok": False, "reason": "reboot" if rb else st}
                print(f"[{tag}] H={h} V={v} -> FAIL {tested[h]['reason']}", flush=True)
                if rb:
                    wait_camera()
                    act, _ = P.get_active_mode()
                    if act != mode:
                        raise RuntimeError(f"after reboot the camera is in mode {act:#x}, not {mode:#x}")
                    apply(ref_h, with_setup=True)
                else:
                    restore_stock(); apply(ref_h, with_setup=True)
                return False
            time.sleep(0.3)
            paths = P.grab_frames(P.CAP_DIR / f"{tag}_h{h}_", count=frames)
            if not paths:
                tested[h] = {"ok": False, "reason": "lv_fail", "status": st}
            else:
                ms = [strict(P.compare_frame(P.load_rgb(p), ref)) for p in paths]
                if not all(m["ok"] for m in ms):  # confirm: the first grab may land mid-transition
                    time.sleep(1.5)
                    again = P.grab_frames(P.CAP_DIR / f"{tag}_h{h}_c", count=2)
                    if again:
                        ms = [strict(P.compare_frame(P.load_rgb(p), ref)) for p in again]
                w = max(ms, key=lambda m: (not m["ok"], m.get("max_row", 0)))
                tested[h] = {"ok": all(m["ok"] for m in ms), "reason": w["reason"], "metrics": w, "status": st}
            r = tested[h]
            print(f"[{tag}] H={h} V={v} -> {'PASS' if r['ok'] else 'FAIL'} {r['reason']} {r.get('metrics', '')}", flush=True)
            if not r["ok"]:
                apply(ref_h)  # back off at once
            return r["ok"]

        last_ok, first_fail, cur = ref_h, None, start_h
        while cur >= floor:
            if test(cur):
                last_ok, cur = cur, cur - step
            else:
                first_fail = cur
                break
        if first_fail is not None:
            lo, hi = first_fail, last_ok
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if test(mid): hi = mid
                else: lo = mid
            last_ok, first_fail = hi, lo
    finally:
        print(f"[{tag}] restore: {restore_stock()}", flush=True)

    res = {"tag": tag, "mode": hex(mode), "stock_hmax": sh, "stock_vmax": sv, "min_clean_hmax": last_ok,
           "max_fail_hmax": first_fail, "min_line_us": round(last_ok / 72.0, 4),
           "tested": {str(k): t for k, t in sorted(tested.items(), reverse=True)}}
    (P.CAP_DIR / f"{tag}_result.json").write_text(json.dumps(res, indent=2))
    print(f"=== {tag}: min_clean={last_ok} ({last_ok/72:.3f} us) first_fail={first_fail}", flush=True)
    return res
