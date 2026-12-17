#!/usr/bin/env python3
"""Build a C++ inheritance, vtable, and method index from Sony A7 IV appFw.so.

Outputs ``appfw-cpp-index.json`` alongside ``appfw-rtti.json`` so both Ghidra
batch labeling and the Ghidra MCP server can resolve C++ class hierarchies,
base-class virtual methods, and indirect vcalls.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import subprocess
from collections import defaultdict
from pathlib import Path


def demangle_batch(names: list[str]) -> dict[str, str]:
    """Demangle Sony's stripped Itanium RTTI names in one c++filt invocation."""
    unique = sorted(set(names))
    if not unique:
        return {}
    candidates = [n if n.startswith("_Z") else "_Z" + n.lstrip("*") for n in unique]
    try:
        proc = subprocess.run(
            ["c++filt", "-n"],
            input="\n".join(candidates) + "\n",
            check=True,
            capture_output=True,
            text=True,
        )
        out_lines = proc.stdout.splitlines()
        if len(out_lines) == len(unique):
            return {raw: (dem.strip() or raw) for raw, dem in zip(unique, out_lines)}
    except (OSError, subprocess.CalledProcessError):
        pass
    return {n: n for n in unique}


def demangle_ti_sym(sym: str) -> str:
    """Demangle an external _ZTI... symbol to its class name."""
    try:
        proc = subprocess.run(
            ["c++filt", "-n", sym], check=True, capture_output=True, text=True
        )
        out = proc.stdout.strip()
        if out.startswith("typeinfo for "):
            return out[len("typeinfo for "):]
        return out or sym
    except (OSError, subprocess.CalledProcessError):
        return sym


def safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    value = value or "anonymous"
    if len(value) > 72:
        value = value[:56].rstrip("_") + "_" + hashlib.sha1(value.encode()).hexdigest()[:10]
    return value


def parse_elf_rtti(binary: Path) -> tuple[dict[int, dict], dict[int, int], dict[int, tuple[str, int]]]:
    data = binary.read_bytes()
    e_phoff = struct.unpack_from("<Q", data, 32)[0]
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 54)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shstr_off = struct.unpack_from("<Q", data, e_shoff + e_shstrndx * e_shentsize + 24)[0]

    loads = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type, _flags, p_offset, p_vaddr, _paddr, p_filesz, _memsz, _align = struct.unpack_from(
            "<IIQQQQQQ", data, off
        )
        if p_type == 1:
            loads.append((p_vaddr, p_vaddr + p_filesz, p_offset))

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
        if end < 0 or end - foff > 4096:
            return None
        return data[foff:end].decode("utf-8", "replace")

    sections = {}
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, sh_type, _flags, sh_addr, sh_offset, sh_size, sh_link, _info, _align, sh_entsize = (
            struct.unpack_from("<IIQQQQIIQQ", data, off)
        )
        end = data.find(b"\x00", shstr_off + sh_name)
        name = data[shstr_off + sh_name:end].decode("utf-8", "replace")
        sections[name] = (sh_type, sh_addr, sh_offset, sh_size, sh_link, sh_entsize)

    _, _, dynsym_off, dynsym_sz, _, dynsym_es = sections[".dynsym"]
    _, _, dynstr_off, _, _, _ = sections[".dynstr"]
    dynsym_names = []
    for i in range(dynsym_sz // dynsym_es):
        st_name = struct.unpack_from("<I", data, dynsym_off + i * dynsym_es)[0]
        end = data.find(b"\x00", dynstr_off + st_name)
        dynsym_names.append(data[dynstr_off + st_name:end].decode("utf-8", "replace"))

    _, _, rela_off, rela_sz, _, rela_es = sections[".rela.dyn"]
    rel_rel: dict[int, int] = {}
    rel_abs: dict[int, tuple[str, int]] = {}
    for off in range(rela_off, rela_off + rela_sz, rela_es):
        r_offset, r_info, r_addend = struct.unpack_from("<QQq", data, off)
        rtype = r_info & 0xFFFFFFFF
        rsym = r_info >> 32
        if rtype == 1027:  # R_AARCH64_RELATIVE
            rel_rel[r_offset] = r_addend
        elif rtype == 257:  # R_AARCH64_ABS64
            rel_abs[r_offset] = (dynsym_names[rsym] if rsym < len(dynsym_names) else "", r_addend)

    typeinfos: dict[int, dict] = {}
    for slot_va, (sym, _addend) in rel_abs.items():
        if not sym.startswith("_ZTVN10__cxxabiv1"):
            continue
        name_va = rel_rel.get(slot_va + 8)
        if name_va is None:
            continue
        raw_name = read_cstr(name_va)
        if not raw_name:
            continue
        bases = []
        if "20__si_class_type_info" in sym:
            b_va = rel_rel.get(slot_va + 16)
            if b_va is not None:
                bases.append({"kind": "internal", "base_ti_va": b_va, "offset": 0, "virtual": False})
            elif (slot_va + 16) in rel_abs:
                bases.append({"kind": "external", "base_sym": rel_abs[slot_va + 16][0], "offset": 0, "virtual": False})
        elif "21__vmi_class_type_info" in sym:
            foff = va_to_off(slot_va + 16)
            if foff is not None:
                _vmi_flags, base_count = struct.unpack_from("<II", data, foff)
                for bi in range(min(base_count, 32)):
                    entry_va = slot_va + 24 + bi * 16
                    e_foff = va_to_off(entry_va + 8)
                    off_flags = struct.unpack_from("<q", data, e_foff)[0] if e_foff is not None else 0
                    b_off = off_flags >> 8
                    is_virt = bool(off_flags & 1)
                    if entry_va in rel_rel:
                        bases.append({"kind": "internal", "base_ti_va": rel_rel[entry_va], "offset": b_off, "virtual": is_virt})
                    elif entry_va in rel_abs:
                        bases.append({"kind": "external", "base_sym": rel_abs[entry_va][0], "offset": b_off, "virtual": is_virt})
        typeinfos[slot_va] = {"kind": sym, "raw_name": raw_name, "bases": bases}

    return typeinfos, rel_rel, rel_abs


def build_index(binary: Path, rtti_json: Path, out_json: Path) -> dict:
    rtti = json.loads(rtti_json.read_text(encoding="utf-8"))
    base = int(rtti["image_base"])
    typeinfos, _rel_rel, _rel_abs = parse_elf_rtti(binary)

    dem_map = demangle_batch([t["raw_name"] for t in typeinfos.values()])
    ext_syms = sorted({
        b["base_sym"] for t in typeinfos.values() for b in t["bases"] if b["kind"] == "external"
    })
    ext_dem = {s: demangle_ti_sym(s) for s in ext_syms}

    # Build classes dict keyed by demangled name (or ti_va hex for disambiguation)
    ti_to_name: dict[int, str] = {ti_va: dem_map[t["raw_name"]] for ti_va, t in typeinfos.items()}

    # Map typeinfo_va -> vtables (0-based ELF VA matching Ghidra base=0)
    ti_to_vtables: dict[int, list[dict]] = defaultdict(list)
    fn_to_vslots: dict[int, list[dict]] = defaultdict(list)

    for tbl in rtti["vtables"]:
        ti_va = tbl["typeinfo_va"] - base
        vt_va = tbl["address_point"] - base
        cname = ti_to_name.get(ti_va, tbl["class_demangled"])
        slots = []
        for e in tbl["entries"]:
            idx = e["index"]
            target = e.get("target_va")
            target_va = (target - base) if (target is not None and target >= base) else None
            slots.append({
                "index": idx,
                "offset": idx * 8,
                "slot_va": vt_va + idx * 8,
                "target_va": target_va,
                "symbol": e.get("symbol"),
            })
            if target_va is not None:
                fn_to_vslots[target_va].append({
                    "class": cname,
                    "ti_va": ti_va,
                    "vtable_va": vt_va,
                    "slot": idx,
                    "offset": idx * 8,
                })
        ti_to_vtables[ti_va].append({"vtable_va": vt_va, "slots": slots})

    # Build parent / child maps (by typeinfo_va)
    parents_by_ti: dict[int, list[dict]] = {}
    children_by_ti: dict[int, list[int]] = defaultdict(list)
    for ti_va, info in typeinfos.items():
        plist = []
        for b in info["bases"]:
            if b["kind"] == "internal":
                bti = b["base_ti_va"]
                plist.append({
                    "name": ti_to_name.get(bti, f"ti_0x{bti:x}"),
                    "ti_va": bti,
                    "offset": b["offset"],
                    "virtual": b["virtual"],
                    "external": False,
                })
                children_by_ti[bti].append(ti_va)
            else:
                plist.append({
                    "name": ext_dem.get(b["base_sym"], b["base_sym"]),
                    "symbol": b["base_sym"],
                    "offset": b["offset"],
                    "virtual": b["virtual"],
                    "external": True,
                })
        parents_by_ti[ti_va] = plist

    # Compute ancestor sets for LCA resolution
    anc_cache: dict[int, set[int]] = {}

    def get_ancestors(ti_va: int) -> set[int]:
        if ti_va in anc_cache:
            return anc_cache[ti_va]
        seen = {ti_va}
        stack = [ti_va]
        while stack:
            cur = stack.pop()
            for p in parents_by_ti.get(cur, ()):
                if not p["external"] and p["ti_va"] not in seen:
                    seen.add(p["ti_va"])
                    stack.append(p["ti_va"])
        anc_cache[ti_va] = seen
        return seen

    for ti_va in typeinfos:
        get_ancestors(ti_va)

    # Resolve canonical base-class owner for every vtable function target
    fn_owners: dict[str, dict] = {}
    lca_resolved = 0
    lca_multi_slot = 0
    truly_shared = 0
    unique_count = 0

    for fn_va, entries in sorted(fn_to_vslots.items()):
        uniq_pairs = sorted({(e["ti_va"], e["class"], e["slot"]) for e in entries})
        tis = {ti for ti, _, _ in uniq_pairs}
        owner_kind = "shared"
        owner_class = None
        owner_slot = None

        if len(uniq_pairs) == 1:
            unique_count += 1
            owner_kind = "unique"
            _, owner_class, owner_slot = uniq_pairs[0]
        else:
            roots = [ti for ti in tis if all(ti in anc_cache.get(other, set()) for other in tis)]
            if len(roots) == 1:
                root_ti = roots[0]
                root_slots = sorted({sl for ti, _, sl in uniq_pairs if ti == root_ti})
                owner_class = ti_to_name.get(root_ti) or next(cn for ti, cn, _ in uniq_pairs if ti == root_ti)
                owner_slot = root_slots[0]
                if len(root_slots) == 1:
                    owner_kind = "base_lca"
                    lca_resolved += 1
                else:
                    owner_kind = "base_lca_multi_slot"
                    lca_multi_slot += 1
            else:
                truly_shared += 1

        fn_owners[f"0x{fn_va:x}"] = {
            "owner_kind": owner_kind,
            "owner_class": owner_class,
            "owner_slot": owner_slot,
            "vslots": [
                {"class": c, "slot": sl, "offset": sl * 8}
                for _, c, sl in uniq_pairs
            ],
        }

    # Serialize classes compactly
    classes_out = []
    for ti_va in sorted(typeinfos):
        cname = ti_to_name[ti_va]
        vts = ti_to_vtables.get(ti_va, [])
        classes_out.append({
            "name": cname,
            "ti_va": f"0x{ti_va:x}",
            "kind": typeinfos[ti_va]["kind"].split("cxxabiv1")[-1],
            "parents": [
                {k: (f"0x{v:x}" if k == "ti_va" else v) for k, v in p.items()}
                for p in parents_by_ti.get(ti_va, [])
            ],
            "children": sorted(ti_to_name[c] for c in children_by_ti.get(ti_va, []) if c in ti_to_name),
            "vtables": [
                {
                    "vtable_va": f"0x{vt['vtable_va']:x}",
                    "slots": [
                        {
                            "index": s["index"],
                            "offset": s["offset"],
                            "target": f"0x{s['target_va']:x}" if s["target_va"] is not None else None,
                            "symbol": s["symbol"],
                        }
                        for s in vt["slots"]
                    ],
                }
                for vt in vts
            ],
        })

    result = {
        "schema": "appfw-cpp-index-v1",
        "sha256": rtti["sha256"],
        "counts": {
            "typeinfos": len(typeinfos),
            "classes_with_bases": sum(1 for p in parents_by_ti.values() if p),
            "vtables": len(rtti["vtables"]),
            "vtable_functions": len(fn_owners),
            "unique_owner": unique_count,
            "base_lca_resolved": lca_resolved,
            "base_lca_multi_slot": lca_multi_slot,
            "truly_shared": truly_shared,
        },
        "classes": classes_out,
        "functions": fn_owners,
    }
    out_json.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    return result["counts"]


def main() -> int:
    repo = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--binary",
        type=Path,
        default=repo / "firmware/appFw.so",
    )
    parser.add_argument(
        "--rtti",
        type=Path,
        default=repo / "analysis/appfw-rtti-full/appfw-rtti.json",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=repo / "analysis/appfw-rtti-full/appfw-cpp-index.json",
    )
    args = parser.parse_args()
    counts = build_index(args.binary, args.rtti, args.out)
    print(json.dumps(counts, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
