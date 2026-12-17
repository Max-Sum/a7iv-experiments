#!/usr/bin/env python3
"""Extract Sony 0x02cfXXXX Service Property / Event / BKID_APP_* table from appFw.so."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path


def extract_properties(binary: Path) -> dict:
    data = binary.read_bytes()
    sha = hashlib.sha256(data).hexdigest()

    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 54)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shstr_off = struct.unpack_from("<Q", data, e_shoff + e_shstrndx * e_shentsize + 24)[0]

    loads = []
    for i in range(e_phnum):
        p_type, _, p_off, p_va, _, p_fsz, _, _ = struct.unpack_from("<IIQQQQQQ", data, e_phoff + i * e_phentsize)
        if p_type == 1:
            loads.append((p_va, p_va + p_fsz, p_off))

    def va_to_off(va: int) -> int | None:
        for lo, hi, foff in loads:
            if lo <= va < hi:
                return foff + (va - lo)
        return None

    def read_cstr(va: int) -> str | None:
        foff = va_to_off(va)
        if foff is None:
            return None
        end = data.find(b"\x00", foff)
        if end < 0 or end - foff > 256:
            return None
        raw = data[foff:end]
        if not raw or not all(32 <= b < 127 for b in raw):
            return None
        return raw.decode("ascii")

    sections = {}
    for i in range(e_shnum):
        sh_name, _, _, sh_addr, sh_off, sh_sz, _, _, _, sh_es = struct.unpack_from(
            "<IIQQQQIIQQ", data, e_shoff + i * e_shentsize
        )
        name = data[shstr_off + sh_name:data.find(b"\x00", shstr_off + sh_name)].decode("utf-8", "replace")
        sections[name] = (sh_addr, sh_off, sh_sz, sh_es)

    _, rela_off, rela_sz, rela_es = sections[".rela.dyn"]
    rel_rel = {}
    for off in range(rela_off, rela_off + rela_sz, rela_es):
        r_offset, r_info, r_addend = struct.unpack_from("<QQq", data, off)
        if (r_info & 0xFFFFFFFF) == 1027 and r_addend > 0:
            rel_rel[r_offset] = r_addend

    props: dict[str, dict] = {}
    for slot_va, target_va in rel_rel.items():
        if slot_va < 8:
            continue
        foff = va_to_off(slot_va - 8)
        if foff is None:
            continue
        pid, plen = struct.unpack_from("<II", data, foff)
        if 0 < pid < 0x10000 and 4 <= plen <= 160:
            s = read_cstr(target_va)
            if s and len(s) + 1 == plen and ("_" in s or s.isupper() or s.startswith(("BKID", "PRM", "PROP", "APP", "EVENT"))):
                full_id = 0x02CF0000 | pid
                props[f"0x{full_id:08x}"] = {
                    "name": s,
                    "record_va": f"0x{slot_va - 8:x}",
                    "string_va": f"0x{target_va:x}",
                }

    return {
        "schema": "appfw-properties-v1",
        "sha256": sha,
        "count": len(props),
        "properties": dict(sorted(props.items())),
    }


def main() -> int:
    repo = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, default=repo / "firmware/appFw.so")
    p.add_argument("--out", type=Path, default=repo / "analysis/appfw-rtti-full/appfw-properties.json")
    args = p.parse_args()
    res = extract_properties(args.binary)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"out": str(args.out), "count": res["count"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
