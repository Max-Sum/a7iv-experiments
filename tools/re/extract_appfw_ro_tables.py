#!/usr/bin/env python3
"""Extract enum/ID catalogs, DS_SCREEN_ID table, and BKID->BSS global mappings from appFw.so .data.rel.ro."""

import argparse
import hashlib
import json
import os
import struct
from collections import Counter
from elftools.elf.elffile import ELFFile


def read_cstr(ro_bytes: bytes, ro_lo: int, ro_sz: int, va: int) -> str | None:
    if not (ro_lo <= va < ro_lo + ro_sz):
        return None
    off = va - ro_lo
    end = ro_bytes.find(b"\x00", off, min(off + 200, ro_sz))
    if end <= off:
        return None
    raw = ro_bytes[off:end]
    if all(32 <= b < 127 for b in raw):
        return raw.decode("ascii")
    return None


def infer_family(names: list[str]) -> str:
    if not names:
        return "UNKNOWN"
    # Find longest common prefix by underscore tokens across majority of names
    tok_counts: Counter[str] = Counter()
    for n in names[:40]:
        parts = n.split("_")
        if len(parts) >= 2:
            tok_counts["_".join(parts[:2])] += 1
        else:
            tok_counts[parts[0]] += 1
    top, cnt = tok_counts.most_common(1)[0]
    if cnt >= max(2, len(names[:40]) // 3):
        return top
    # Fallback to first token
    tok1: Counter[str] = Counter(n.split("_")[0] for n in names[:40])
    return tok1.most_common(1)[0][0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", required=True, help="Path to appFw.so")
    ap.add_argument("--props", required=True, help="Path to appfw-properties.json")
    ap.add_argument("--out-enums", required=True, help="Output JSON for enum catalog")
    ap.add_argument("--out-bkid", required=True, help="Output JSON for BKID->BSS mapping")
    args = ap.parse_args()

    with open(args.props, "r", encoding="utf-8") as f:
        props_data = json.load(f)
    prop_by_id: dict[int, str] = {}
    for k, v in props_data.get("properties", {}).items():
        pid = int(k, 16)
        prop_by_id[pid] = v["name"] if isinstance(v, dict) else str(v)

    with open(args.elf, "rb") as f:
        sha256 = hashlib.sha256(f.read()).hexdigest()
        f.seek(0)
        elf = ELFFile(f)
        ro = elf.get_section_by_name(".rodata")
        dr = elf.get_section_by_name(".data.rel.ro")
        bs = elf.get_section_by_name(".bss")
        rel_sec = elf.get_section_by_name(".rela.dyn")

        ro_lo, ro_sz = ro["sh_addr"], ro["sh_size"]
        dr_lo, dr_sz = dr["sh_addr"], dr["sh_size"]
        bs_lo, bs_sz = bs["sh_addr"], bs["sh_size"]
        ro_bytes = ro.data()
        dr_bytes = dr.data()

        rel_map: dict[int, int] = {}
        for r in rel_sec.iter_relocations():
            if r["r_info_type"] == 1027:  # R_AARCH64_RELATIVE
                off = r["r_offset"]
                if dr_lo <= off < dr_lo + dr_sz:
                    rel_map[off] = r["r_addend"]

    # 1. Extract 16-byte {uint32 id, uint32 strlen, const char* name} enum tables in 0x5798a70..0x5850000
    # Group contiguous entries (16B stride) into sub-tables; split when gap > 16B or id resets sharply with prefix change
    raw_enum_rows: list[tuple[int, int, str]] = []
    for a in range(0x5798a70, 0x5850000, 8):
        rv = rel_map.get(a)
        if rv is None:
            continue
        s = read_cstr(ro_bytes, ro_lo, ro_sz, rv)
        if not s:
            continue
        if a - 8 < dr_lo:
            continue
        eid, slen = struct.unpack_from("<II", dr_bytes, (a - 8) - dr_lo)
        # Verify strlen matches (often len(s) or len(s)+1)
        if abs(slen - len(s)) <= 2:
            raw_enum_rows.append((a - 8, eid, s))

    # Split into contiguous sub-tables
    subtables: list[list[tuple[int, int, str]]] = []
    for row in raw_enum_rows:
        if not subtables:
            subtables.append([row])
            continue
        prev_a, prev_id, prev_s = subtables[-1][-1]
        cur_a, cur_id, cur_s = row
        # Split on address gap > 16B, OR if prefix family changes AND cur_id <= prev_id
        same_tok = prev_s.split("_")[0] == cur_s.split("_")[0]
        if (cur_a - prev_a) != 16:
            subtables.append([row])
        elif not same_tok and cur_id <= prev_id and cur_id <= 2:
            subtables.append([row])
        else:
            subtables[-1].append(row)

    enum_tables = []
    total_enum_entries = 0
    for tbl in subtables:
        if len(tbl) < 2:
            continue
        fam = infer_family([r[2] for r in tbl])
        entries = [[eid, name] for _, eid, name in tbl]
        enum_tables.append({
            "family": fam,
            "table_va": f"0x{tbl[0][0]:x}",
            "count": len(entries),
            "entries": entries,
        })
        total_enum_entries += len(entries)

    # 2. Extract DS_SCREEN_ID table at 0x5115ea0..0x5118520 (1,232 entries)
    scr_entries = []
    idx = 0
    a = 0x5115ea0
    while a < 0x5118530:
        rv = rel_map.get(a)
        if rv is None:
            break
        s = read_cstr(ro_bytes, ro_lo, ro_sz, rv)
        if not s:
            break
        scr_entries.append([idx, s])
        idx += 1
        a += 8
    if scr_entries:
        enum_tables.append({
            "family": "DS_SCREEN_ID",
            "table_va": "0x5115ea0",
            "count": len(scr_entries),
            "entries": scr_entries,
        })
        total_enum_entries += len(scr_entries)

    # 3. Extract VAL_* / DFS_FACTOR_* index-based string table at 0x575de40..0x5798a70
    # Scan contiguous string-pointer arrays in 0x575d000..0x5798a70
    val_runs: list[list[tuple[int, str]]] = []
    for a in range(0x575d000, 0x5798a70, 8):
        rv = rel_map.get(a)
        if rv is None:
            continue
        s = read_cstr(ro_bytes, ro_lo, ro_sz, rv)
        if not s:
            continue
        if not val_runs or (a - val_runs[-1][-1][0]) != 8:
            val_runs.append([(a, s)])
        else:
            val_runs[-1].append((a, s))

    for run in val_runs:
        if len(run) < 10:
            continue
        fam = infer_family([s for _, s in run])
        entries = [[i, s] for i, (_, s) in enumerate(run)]
        enum_tables.append({
            "family": fam,
            "table_va": f"0x{run[0][0]:x}",
            "count": len(entries),
            "entries": entries,
        })
        total_enum_entries += len(entries)

    # 4. Extract BKID -> .bss global table (0x5720bc8..0x5759ba8, 32B stride)
    bkid_entries = []
    for a in range(0x5710000, 0x5760000, 8):
        rv = rel_map.get(a)
        if rv is not None and bs_lo <= rv < bs_lo + bs_sz:
            if a - 8 >= dr_lo and a + 24 <= dr_lo + dr_sz:
                flags, _, bkid_idx, pad, prop_id = struct.unpack_from("<QQQII", dr_bytes, (a - 8) - dr_lo)
                if (prop_id >> 16) == 0x02cf:
                    name = prop_by_id.get(prop_id, f"PROP_{prop_id:08x}")
                    bkid_entries.append({
                        "entry_va": f"0x{a - 8:x}",
                        "prop_id": f"0x{prop_id:08x}",
                        "name": name,
                        "bss_va": f"0x{rv:x}",
                        "bkid_index": bkid_idx,
                        "flags": f"0x{flags:x}",
                        "sub": pad,
                    })

    os.makedirs(os.path.dirname(args.out_enums), exist_ok=True)
    with open(args.out_enums, "w", encoding="utf-8") as f:
        json.dump({
            "schema": "appfw-enums-v1",
            "sha256": sha256,
            "table_count": len(enum_tables),
            "entry_count": total_enum_entries,
            "tables": enum_tables,
        }, f, separators=(",", ":"))

    with open(args.out_bkid, "w", encoding="utf-8") as f:
        json.dump({
            "schema": "appfw-bkid-globals-v1",
            "sha256": sha256,
            "count": len(bkid_entries),
            "entries": bkid_entries,
        }, f, indent=2)

    fam_summary = Counter()
    for t in enum_tables:
        fam_summary[t["family"]] += t["count"]
    print(f"Extracted {len(enum_tables)} enum tables, {total_enum_entries:,} total entries -> {args.out_enums}")
    print("Top 15 families:", fam_summary.most_common(15))
    print(f"Extracted {len(bkid_entries):,} BKID->BSS globals -> {args.out_bkid}")


if __name__ == "__main__":
    main()
