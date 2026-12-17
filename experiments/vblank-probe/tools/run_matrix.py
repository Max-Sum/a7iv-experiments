"""run_matrix: sweep constant-FPS V-Blanking (VMAX floor) across modes and frame rates.

Tests two orthogonal questions on the A7 IV (v6.02, NTSC) by raising HMAX at
constant HMAX * VMAX = stock_H * stock_V (keeping XVS frame rate 100% locked):
  1. Same readout mode, different frame rates (different line_us at same VMAX!):
       - 0x0880 (FF 4K 30p 12b) vs 0x08c0 (FF 4K 24p 12b)
       - 0x0821 (S35 4K 60p 11b) vs 0x08c1 (S35 4K 24p 11b)
       - 0x0b20 (FF HD 60p 12b) vs 0x0bc0 (FF HD 24p 12b)
     -> Same min VMAX across 30p/24p or 60p/24p => FIXED-LINES limit.
     -> Same min V-blank us across 30p/24p or 60p/24p => FIXED-TIME (us) limit.
  2. Different readout modes / bit depths / binning:
       - 0x0880 (12-bit 1x1 FF)
       - 0x0821 (11-bit 1x1 S35)
       - 0x0b20 (12-bit 3x3 FF 60p)
       - 0x0ae0 (11-bit 3x3 FF 120p)
       - 0x0ae1 (12-bit 3x3 S35 120p)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import probe_vblank as VB  # noqa: E402
import sweep as S  # noqa: E402

A = "/usr/bin/app_monio.elf write param"
K4 = ("FILE_FOMRAT_XAVC_S_4K", "setting_movie_rec_frame_rate_xavc_s_4k")
HD = ("FILE_FOMRAT_XAVC_S_HD", "setting_movie_rec_frame_rate_xavc_s_hd")

# (tag, s35, fmt_tuple, rate, expected_mode, start_v, step_v)
MATRIX = [
    # Group A: FF 4K 1x1 12-bit (30p vs 24p) — active ~2011
    ("0880_30p", "SUPER_35MM_AUTO", K4, "30P",  0x0880, 2200, 60),
    ("08c0_24p", "SUPER_35MM_AUTO", K4, "24P",  0x08C0, 2120, 40),
    # Group B: S35 1x1 11-bit (60p via 0x0b21 vs 24p via 0x08c1) — active 2628 rows
    ("0b21_60p", "SUPER_35MM_ON",   HD, "60P",  0x0B21, 2900, 100),
    ("08c1_24p", "SUPER_35MM_ON",   K4, "24P",  0x08C1, 3400, 200),
    # Group C: FF HD 3x3 12-bit (60p vs 24p) & 11-bit (120p) — active ~1340
    ("0b20_60p", "SUPER_35MM_AUTO", HD, "60P",  0x0B20, 1800, 120),
    ("0bc0_24p", "SUPER_35MM_AUTO", HD, "24P",  0x0BC0, 2000, 160),
    ("0ae0_120p","SUPER_35MM_AUTO", HD, "120P", 0x0AE0, 1560, 60),
    # Group D: S35 HD 3x3 12-bit (120p) — active ~900
    ("0ae1_120p","SUPER_35MM_ON",   HD, "120P", 0x0AE1, 1120, 60),
]


def set_camera_mode(s35, fmt_tuple, rate):
    cmd = (
        f"{A} setting_super_35mm {s35}; sleep 1; "
        f"{A} setting_file_format {fmt_tuple[0]}; sleep 1.5; "
        f"{A} {fmt_tuple[1]} REC_FRAME_RATE_{rate}; sleep 2; "
        f"/tmp_wbshd/hp.sh reenter"
    )
    ok, st, rb = S.run_detached(cmd, wait=50)
    if not ok or rb or not st.startswith("mode "):
        raise RuntimeError(f"Failed to set {s35} {fmt_tuple[0]} {rate}: ok={ok} rb={rb} st={st}")
    return int.from_bytes(bytes.fromhex(st.split()[1]), "little")


def write_summary_md(results, path):
    lines = [
        "# A7M4 (IMX510 / v6.02) V-Blanking (VMAX Floor) Data Summary",
        "",
        "Method: Constant-FPS V-blanking compression (`HMAX * VMAX = stock_H * stock_V`).",
        "",
        "| Tag | Mode | Frame (µs) | Stock V | Min Clean V | First Fail V | HMAX @ Limit | Line (µs) | Est. Min V-Blank (L) | Est. Min V-Blank (µs) | Max Duty (%) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        lines.append(
            f"| `{r['tag']}` | `{r['mode']}` ({r['mode_name']}) | {r['stock_frame_us']:.1f} | "
            f"{r['stock_vmax']} | {r['min_clean_vmax']} | {r['max_fail_vmax']} | "
            f"{r['max_clean_hmax']} | {r['line_us_at_limit']:.3f} | "
            f"{r['min_vblank_est_lines']} | {r['min_vblank_est_us']} | {r['max_readout_duty_pct']}% |"
        )
    path.write_text("\n".join(lines) + "\n")


def load_all_results():
    order = [row[0] for row in MATRIX]
    by_tag = {}
    for p in VB.CAP_DIR.glob("*_result.json"):
        try:
            d = json.loads(p.read_text())
            if "tag" in d and "min_clean_vmax" in d:
                by_tag[d["tag"]] = d
        except Exception:
            pass
    ordered = [by_tag[t] for t in order if t in by_tag]
    for t, d in sorted(by_tag.items()):
        if t not in order:
            ordered.append(d)
    return ordered


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="Only run specific tags from MATRIX")
    args = ap.parse_args()

    selected = [row for row in MATRIX if not args.only or row[0] in args.only]
    VB.P.ensure_camera_ready()
    try:
        for tag, s35, fmt_tuple, rate, exp_mode, start_v, step_v in selected:
            print(f"\n>>> Setting {tag}: {s35} {fmt_tuple[0]} {rate} (expect {exp_mode:#x})", flush=True)
            mode_id = set_camera_mode(s35, fmt_tuple, rate)
            if mode_id != exp_mode:
                print(f"WARNING: expected {exp_mode:#x}, got {mode_id:#x} — probing actual mode", flush=True)
            VB.probe_vblank(mode_id, tag=tag, start_v=start_v, step_v=step_v)
            # Incrementally write merged summary across all completed tags
            all_res = load_all_results()
            out_dir = VB.CAP_DIR.parent
            (out_dir / "matrix_results.json").write_text(json.dumps(all_res, indent=2))
            write_summary_md(all_res, out_dir / "DATA_SUMMARY.md")
    finally:
        try:
            set_camera_mode("SUPER_35MM_AUTO", K4, "30P")
            print("\nRestored camera setting to XAVC S 4K 30p, S35 AUTO.", flush=True)
        except Exception as e:
            print(f"\nWARNING restoring camera setting: {e}", flush=True)

    print(f"Wrote {VB.CAP_DIR.parent / 'DATA_SUMMARY.md'}", flush=True)


if __name__ == "__main__":
    main()
