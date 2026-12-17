#!/usr/bin/env python3
"""Build fast offline instruction-level xref SQLite indices for Sony A7 IV firmware.

Supports:
- AArch64 ELF64 (appFw.so): ADRP+ADD, ADRP+LDR (with .got -> .rela.dyn resolution),
  and .rela.dyn R_AARCH64_RELATIVE pointer-table entries.
- ARM Thumb-2 flat binary (CPAPP-B.BIN, base 0x108000): 16-bit & 32-bit PC-relative
  literal pool loads and MOVW+MOVT 32-bit constant constructions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import struct
import time
from pathlib import Path


def _init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA synchronous = OFF")
    conn.execute("PRAGMA journal_mode = OFF")
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE TABLE xrefs (target INTEGER NOT NULL, from_va INTEGER NOT NULL, kind TEXT NOT NULL)")
    return conn


def _finalize_db(conn: sqlite3.Connection, meta: dict) -> None:
    conn.executemany("INSERT INTO meta(key, value) VALUES (?, ?)", [(k, str(v)) for k, v in meta.items()])
    conn.execute("CREATE INDEX idx_xrefs_target ON xrefs(target)")
    conn.commit()
    conn.close()


def build_aarch64_elf(binary: Path, db_path: Path) -> dict:
    t0 = time.time()
    data = binary.read_bytes()
    sha = hashlib.sha256(data).hexdigest()

    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shstr_off = struct.unpack_from("<Q", data, e_shoff + e_shstrndx * e_shentsize + 24)[0]

    sections = {}
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, sh_type, _flags, sh_addr, sh_offset, sh_size, _link, _info, _align, sh_entsize = struct.unpack_from(
            "<IIQQQQIIQQ", data, off
        )
        name = data[shstr_off + sh_name:data.find(b"\x00", shstr_off + sh_name)].decode("utf-8", "replace")
        sections[name] = (sh_addr, sh_offset, sh_size, sh_entsize)

    conn = _init_db(db_path)
    cur = conn.cursor()

    # 1. Parse .rela.dyn R_AARCH64_RELATIVE
    _, rela_off, rela_sz, rela_es = sections[".rela.dyn"]
    got_lo, _, got_sz, _ = sections.get(".got", (0, 0, 0, 0))
    got_hi = got_lo + got_sz
    got_rel: dict[int, int] = {}

    batch = []
    rela_count = 0
    for off in range(rela_off, rela_off + rela_sz, rela_es):
        r_offset, r_info, r_addend = struct.unpack_from("<QQq", data, off)
        if (r_info & 0xFFFFFFFF) == 1027 and r_addend > 0:
            if got_lo <= r_offset < got_hi:
                got_rel[r_offset] = r_addend
            batch.append((r_addend, r_offset, "rela_rel"))
            rela_count += 1
            if len(batch) >= 50000:
                cur.executemany("INSERT INTO xrefs VALUES (?, ?, ?)", batch)
                batch.clear()

    # 2. Scan .text for ADRP + ADD / ADRP + LDR (64-bit & 32-bit)
    text_va, text_off, text_sz, _ = sections[".text"]
    insns = struct.unpack_from(f"<{text_sz // 4}I", data, text_off)
    reg_page: list[int | None] = [None] * 32
    reg_pos = [0] * 32
    adrp_add_count = 0
    adrp_ldr_count = 0
    got_load_count = 0

    for i, w in enumerate(insns):
        top8 = w & 0x9F000000
        if top8 == 0x90000000:  # ADRP
            rd = w & 31
            imm = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3)
            if imm & (1 << 20):
                imm -= (1 << 21)
            reg_page[rd] = ((text_va + i * 4) & ~0xFFF) + (imm << 12)
            reg_pos[rd] = i
        elif (w & 0xFFC00000) == 0x91000000:  # ADD Xd, Xn, #imm12 (shift=0)
            rn = (w >> 5) & 31
            pg = reg_page[rn]
            if pg is not None and i - reg_pos[rn] <= 8:
                target = pg + ((w >> 10) & 0xFFF)
                if target > 0:
                    batch.append((target, text_va + i * 4, "adrp_add"))
                    adrp_add_count += 1
            rd = w & 31
            if rd != rn:
                reg_page[rd] = None
        elif (w & 0xFFC00000) == 0xF9400000:  # LDR Xt, [Xn, #pimm*8]
            rn = (w >> 5) & 31
            pg = reg_page[rn]
            if pg is not None and i - reg_pos[rn] <= 8:
                slot = pg + (((w >> 10) & 0xFFF) * 8)
                if slot in got_rel:
                    batch.append((got_rel[slot], text_va + i * 4, "got_load"))
                    got_load_count += 1
                else:
                    batch.append((slot, text_va + i * 4, "adrp_ldr"))
                    adrp_ldr_count += 1
            rd = w & 31
            if rd != rn:
                reg_page[rd] = None
        elif (w & 0xFFC00000) == 0xB9400000:  # LDR Wt, [Xn, #pimm*4]
            rn = (w >> 5) & 31
            pg = reg_page[rn]
            if pg is not None and i - reg_pos[rn] <= 8:
                slot = pg + (((w >> 10) & 0xFFF) * 4)
                batch.append((slot, text_va + i * 4, "adrp_ldr"))
                adrp_ldr_count += 1

        if len(batch) >= 50000:
            cur.executemany("INSERT INTO xrefs VALUES (?, ?, ?)", batch)
            batch.clear()

    if batch:
        cur.executemany("INSERT INTO xrefs VALUES (?, ?, ?)", batch)
        batch.clear()

    stats = {
        "sha256": sha,
        "arch": "aarch64",
        "rela_rel": rela_count,
        "adrp_add": adrp_add_count,
        "adrp_ldr": adrp_ldr_count,
        "got_load": got_load_count,
        "total": rela_count + adrp_add_count + adrp_ldr_count + got_load_count,
        "elapsed_s": round(time.time() - t0, 2),
    }
    _finalize_db(conn, stats)
    return stats


def build_thumb2_cpapp(binary: Path, db_path: Path, base: int = 0x108000) -> dict:
    t0 = time.time()
    data = binary.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    size = len(data)
    hi = base + size

    def valid_target(v: int) -> bool:
        return (base <= v < hi) or (0x90000000 <= v <= 0x9FFFFFFF)

    conn = _init_db(db_path)
    cur = conn.cursor()
    batch = []
    litpool_count = 0
    movw_movt_count = 0

    # Track MOVW per register (r0..r12) within a 16-halfword window
    movw_val = [-1] * 16
    movw_pos = [0] * 16

    halfs = struct.unpack_from(f"<{size // 2}H", data, 0)
    n = len(halfs)
    i = 0
    while i < n:
        h1 = halfs[i]
        # Check if 32-bit Thumb-2 instruction
        top5 = h1 >> 11
        if top5 in (0x1D, 0x1E, 0x1F) and i + 1 < n:
            h2 = halfs[i + 1]
            # MOVW T3: 11110 i 10 0100 imm4 | 0 imm3 Rd imm8
            if (h1 & 0xFBF0) == 0xF240 and (h2 & 0x8000) == 0:
                rd = (h2 >> 8) & 0xF
                imm16 = ((h1 & 0xF) << 12) | (((h1 >> 10) & 1) << 11) | (((h2 >> 12) & 7) << 8) | (h2 & 0xFF)
                movw_val[rd] = imm16
                movw_pos[rd] = i
            # MOVT T1: 11110 i 10 1100 imm4 | 0 imm3 Rd imm8
            elif (h1 & 0xFBF0) == 0xF2C0 and (h2 & 0x8000) == 0:
                rd = (h2 >> 8) & 0xF
                if movw_val[rd] >= 0 and (i - movw_pos[rd]) <= 16:
                    hi16 = ((h1 & 0xF) << 12) | (((h1 >> 10) & 1) << 11) | (((h2 >> 12) & 7) << 8) | (h2 & 0xFF)
                    val = (hi16 << 16) | movw_val[rd]
                    if valid_target(val):
                        batch.append((val, base + i * 2, "movw_movt"))
                        movw_movt_count += 1
                    movw_val[rd] = -1
            # LDR.W Rt, [PC, #±imm12]: 11111 000 U 101 1111 | Rt imm12
            elif (h1 & 0xFF7F) == 0xF85F:
                imm12 = h2 & 0xFFF
                add = bool(h1 & 0x0080)
                pc = ((base + i * 2 + 4) & ~3)
                pool_va = pc + imm12 if add else pc - imm12
                pool_off = pool_va - base
                if 0 <= pool_off <= size - 4:
                    val = struct.unpack_from("<I", data, pool_off)[0]
                    if valid_target(val):
                        batch.append((val, base + i * 2, "litpool"))
                        litpool_count += 1
            i += 2
        else:
            # 16-bit Thumb LDR Rt, [PC, #imm8*4]: 01001 Rt imm8
            if (h1 & 0xF800) == 0x4800:
                imm = (h1 & 0xFF) * 4
                pc = (base + i * 2 + 4) & ~3
                pool_off = (pc + imm) - base
                if 0 <= pool_off <= size - 4:
                    val = struct.unpack_from("<I", data, pool_off)[0]
                    if valid_target(val):
                        batch.append((val, base + i * 2, "litpool"))
                        litpool_count += 1
            i += 1

        if len(batch) >= 50000:
            cur.executemany("INSERT INTO xrefs VALUES (?, ?, ?)", batch)
            batch.clear()

    if batch:
        cur.executemany("INSERT INTO xrefs VALUES (?, ?, ?)", batch)
        batch.clear()

    stats = {
        "sha256": sha,
        "arch": "thumb2",
        "litpool": litpool_count,
        "movw_movt": movw_movt_count,
        "total": litpool_count + movw_movt_count,
        "elapsed_s": round(time.time() - t0, 2),
    }
    _finalize_db(conn, stats)
    return stats


def main() -> int:
    repo = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--firmware-dir", type=Path, default=repo / "firmware")
    p.add_argument("--cfw-inputs-dir", type=Path, default=None, help="Optional directory containing CFW inputs (appFw.so, libmpr.so, CPAPP-B.BIN)")
    p.add_argument("--out-dir", type=Path, default=repo / "analysis/offline-xrefs")
    p.add_argument("--only", nargs="*", default=None, help="Optional subset of target names to build")
    args = p.parse_args()

    targets = [
        ("appfw", "aarch64", args.firmware_dir / "appFw.so"),
        ("mpr", "aarch64", args.firmware_dir / "libmpr.so"),
        ("cpapp", "thumb2", args.firmware_dir / "CPAPP-B.BIN"),
    ]
    if args.cfw_inputs_dir:
        targets.extend([
            ("cfw_appfw", "aarch64", args.cfw_inputs_dir / "appFw.so"),
            ("cfw_mpr", "aarch64", args.cfw_inputs_dir / "libmpr.so"),
            ("cfw_cpapp", "thumb2", args.cfw_inputs_dir / "CPAPP-B.BIN"),
        ])
    only_set = set(args.only) if args.only else None
    summary = {}
    for name, arch, path in targets:
        if only_set is not None and name not in only_set:
            continue
        if not path.is_file():
            continue
        db = args.out_dir / f"{name}-xrefs.sqlite"
        if arch == "aarch64":
            summary[name] = build_aarch64_elf(path, db)
        else:
            summary[name] = build_thumb2_cpapp(path, db)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
