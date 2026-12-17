"""Measure SLVS-EC error rate (0x12ba690 check_count, 0x12ba694 RX0, 0x12ba698 RX1)
alongside live-view image quality across HMAX values.

Sets 0x104c4f4 = 0x00 during measurement (keeps 0x345910 counting active while skipping
the null-deref crash at 0x3459d8) and always restores 0x104c4f4 = 0x01 + stock RAM in finally.
"""
import json, struct, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sweep as S

P = S.P
CP, B = P.CP_BYTES, 0x108000
ESD_ADDR = 0x104c4f4
CNT_ADDR = 0x12ba690  # u16 check_count, u16 pad, u32 rx0_sum, u32 rx1_sum


def read_counters():
    rc, out = P.ssh(f"/tmp_wbshd/cpmem r {CNT_ADDR:#x} 12", timeout=10)
    if rc != 0 or len(out.strip()) < 24:
        return None
    raw = bytes.fromhex(out.strip()[:24])
    chk, _pad, rx0, rx1 = struct.unpack("<HHII", raw)
    return chk, rx0, rx1


def sample_errors(seconds=5.0):
    c0 = read_counters()
    if c0 is None:
        return None
    t0 = time.time()
    time.sleep(seconds)
    c1 = read_counters()
    t1 = time.time()
    if c1 is None:
        return None
    dchk = (c1[0] - c0[0]) & 0xFFFF
    drx0 = (c1[1] - c0[1]) & 0xFFFFFFFF
    drx1 = (c1[2] - c0[2]) & 0xFFFFFFFF
    dt = t1 - t0
    rate = (drx0 + drx1) / dchk if dchk > 0 else -1.0
    return {
        "dt": round(dt, 2),
        "dchk": dchk,
        "drx0": drx0,
        "drx1": drx1,
        "err_per_chk": round(rate, 4),
        "err_per_sec": round((drx0 + drx1) / dt, 3),
    }


def eval_visual(paths, ref):
    worst = None
    for p in paths:
        m = P.compare_frame(P.load_rgb(p), ref)
        reasons = []
        if m["mae"] > 8.0: reasons.append(f"mae={m['mae']}")
        if m["max_row"] > 25.0: reasons.append(f"max_row={m['max_row']}")
        if m["chroma"] > 5.0: reasons.append(f"chroma={m['chroma']}")
        if m["col_jump"] > 5.0: reasons.append(f"col_jump={m['col_jump']}")
        if m["std"] < 5.0: reasons.append(f"std={m['std']}")
        m["ok"] = len(reasons) == 0
        m["reason"] = ",".join(reasons) if reasons else "clean"
        if worst is None or (not m["ok"] and worst["ok"]) or m["mae"] > worst["mae"]:
            worst = m
    return worst


def run_curve(mode_id, tag, hmax_list, ref_h=None, cp_patches=(), cp_restore=(), table_patches=(), sample_s=5.0, full_rec=False):
    P.ensure_camera_ready()
    act, st = P.get_active_mode()
    assert act == mode_id, f"Expected {mode_id:#x}, got {(act or 0):#x} ({st})"

    idx = P.IDS.index(mode_id)
    rec_addr = 0x1FD1224 + idx * 0x15C
    stock = S.E.records("a7iv_602")[0][mode_id][1]
    sh, sv = struct.unpack_from("<II", stock, 0x24)
    hv = sh * sv
    ref_h = ref_h or sh

    def write_rec(rec):
        if full_rec:
            return "; ".join([
                f"/tmp_wbshd/cpmem w {rec_addr+0x12:#x} {rec[0x12:0x14].hex()} >/dev/null",
                f"/tmp_wbshd/cpmem w {rec_addr+0x24:#x} {rec[0x24:0x15c].hex()} >/dev/null",
            ])
        return S.rec_cmd(mode_id, rec)

    def apply(h, with_setup=False):
        v = sv if h == sh else round(hv / h)
        rec = P.compute_record(mode_id, h, v, extra_patches=list(table_patches))
        parts = [S.writes_cmd([(ESD_ADDR, b"\x00")])]
        if with_setup and cp_patches:
            parts.insert(0, S.writes_cmd(list(cp_patches)))
        parts.append(write_rec(rec))
        parts.append("/tmp_wbshd/hp.sh reenter")
        return S.run_detached("; ".join(parts)), v

    def restore():
        parts = []
        if cp_restore:
            parts.append(S.writes_cmd(list(cp_restore)))
        parts.append(S.writes_cmd([(ESD_ADDR, b"\x01")]))
        parts.append(write_rec(stock))
        parts.append("/tmp_wbshd/hp.sh reenter")
        ok, st, rb = S.run_detached("; ".join(parts))
        if rb or not ok:
            S.wait_camera()
            P.ssh(S.writes_cmd([(ESD_ADDR, b"\x01")]))
        return st

    results = []
    try:
        (ok, st, rb), v = apply(ref_h, with_setup=True)
        assert ok and not rb, f"ref failed: {st}"
        time.sleep(0.4)
        refp = P.grab_frames(P.CAP_DIR / f"slvs_{tag}_ref_", count=2)
        assert refp, "ref grab failed"
        ref = P.load_rgb(refp[0])
        err_ref = sample_errors(sample_s)
        vis_ref = eval_visual([refp[1]], ref)
        print(f"[{tag}] REF H={ref_h:4d} V={v:4d} | dchk={err_ref['dchk']:3d} dRX0={err_ref['drx0']:5d} dRX1={err_ref['drx1']:5d} err/chk={err_ref['err_per_chk']:6.4f} | vis={vis_ref['reason']}", flush=True)
        results.append({"h": ref_h, "v": v, "err": err_ref, "vis": vis_ref, "status": st})

        for h in hmax_list:
            if h == ref_h:
                continue
            (ok, st, rb), v = apply(h, with_setup=False)
            if rb or not ok:
                print(f"[{tag}]     H={h:4d} V={v:4d} | {'REBOOT' if rb else st}", flush=True)
                results.append({"h": h, "v": v, "reboot": rb, "status": st})
                if rb:
                    S.wait_camera()
                break
            time.sleep(0.4)
            err = sample_errors(sample_s)
            paths = P.grab_frames(P.CAP_DIR / f"slvs_{tag}_h{h}_", count=2)
            vis = eval_visual(paths, ref) if paths else {"ok": False, "reason": "lv_fail"}
            print(f"[{tag}]     H={h:4d} V={v:4d} | dchk={err['dchk']:3d} dRX0={err['drx0']:5d} dRX1={err['drx1']:5d} err/chk={err['err_per_chk']:6.4f} | vis={'OK' if vis['ok'] else 'BAD'} ({vis['reason']}) mae={vis.get('mae')} col={vis.get('col_jump')}", flush=True)
            results.append({"h": h, "v": v, "err": err, "vis": vis, "status": st})
            # Stop immediately once visual corruption appears!
            if not vis["ok"]:
                print(f"[{tag}] Visual corruption reached at H={h}, backing off immediately.", flush=True)
                break
    finally:
        st = restore()
        print(f"[{tag}] Restored stock + ESD=0x01: {st}", flush=True)

    out_path = P.CAP_DIR / f"slvs_{tag}.json"
    out_path.write_text(json.dumps({"tag": tag, "mode": hex(mode_id), "results": results}, indent=2))
    return results


if __name__ == "__main__":
    # 1) Stock 0x0880 (7008px 1x1 12-bit) around 488..480
    print("=== GROUP 1: 0x0880 (7008px 1x1 12-bit) ===", flush=True)
    run_curve(0x0880, "0880_7008_1x1_12b", [486, 485, 484, 483, 482, 480], ref_h=488, sample_s=5.0)

    # 2) 0x0880 -> r01=3 + col 14 11-bit + ZAF OFF (7008px 1x1 11-bit)
    print("\n=== GROUP 2: 0x0880 -> r01=3 11-bit ZAF-off (7008px 1x1 11-bit) ===", flush=True)
    idx = P.IDS.index(0x0880)
    mo = bytes(CP[0xfb33ec - B : 0xfb401c - B])
    m11 = bytearray(mo)
    overrides = {0x3e: 3, 0x4a: 0, 0x4e: 1, 0x52: 0, 0x56: 0, 0x5a: 0, 0x5e: 0, 0x72: 0, 0x7a: 0, 0x9e: 0}
    for r in range(130):
        o = r * 24
        off = struct.unpack_from('<I', mo, o)[0] - 0x1033c40
        if off in overrides:
            m11[o + 4 + 6] = overrides[off]
        elif off >= 0x13e:
            m11[o + 4 + 6] = mo[o + 4 + 14]
    t14, t20, t24, t1c, t38, t44 = (
        0xC983A8 + idx*20, 0xD96394 + idx*14, 0xC98600 + idx*28,
        0xC99230 + idx*28, 0xD95F20 + idx*38, 0xD96538 + idx*18,
    )
    cells = [(t24+10, 267), (t1c+4, 402), (t1c+14, 16832), (t44+12, 2500),
             (t38+26, 0), (t44+8, 0), (t14+18, 0), (t20+12, 0)]
    tp = [(a, struct.pack('<H', v)) for a, v in cells]
    tr = [(a, CP[a - B : a - B + 2]) for a, _ in cells]
    run_curve(0x0880, "7008_1x1_11b_r01_3", [460, 440, 420, 410, 400, 390, 380, 370, 360, 352],
              ref_h=488, cp_patches=[(0xfb33ec, bytes(m11))] + tp, cp_restore=[(0xfb33ec, mo)] + tr,
              table_patches=tp, sample_s=5.0, full_rec=True)
