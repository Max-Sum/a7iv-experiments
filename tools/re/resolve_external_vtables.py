#!/usr/bin/env python3
"""Resolve external shared-library and libstdc++ base-class vtable slot names
and propagate them onto derived classes in appfw-cpp-index.json.

Sources:
  1. libObj.so from extracted A7 IV rootfs -> ux::wgtsys::Widget (40 virtual slots)
  2. Standard libstdc++ ABI vtable layouts -> std::_Sp_counted_base (slots 0..4),
     std::__future_base::_Result_base (slots 0..2)
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
from collections import deque
from pathlib import Path
from elftools.elf.elffile import ELFFile


LIBSTDCXX_KNOWN_VTABLES: dict[str, dict[int, tuple[str, str]]] = {
    "std::_Sp_counted_base": {
        0: ("dtor", "std::_Sp_counted_base::~_Sp_counted_base()"),
        1: ("deleting_dtor", "std::_Sp_counted_base::~_Sp_counted_base() [deleting]"),
        2: ("_M_dispose", "std::_Sp_counted_base::_M_dispose()"),
        3: ("_M_destroy", "std::_Sp_counted_base::_M_destroy()"),
        4: ("_M_get_deleter", "std::_Sp_counted_base::_M_get_deleter(std::type_info const&)"),
    },
    "std::__future_base::_Result_base": {
        0: ("dtor", "std::__future_base::_Result_base::~_Result_base()"),
        1: ("deleting_dtor", "std::__future_base::_Result_base::~_Result_base() [deleting]"),
        2: ("_M_destroy", "std::__future_base::_Result_base::_M_destroy()"),
    },
}


def demangle_batch(names: list[str]) -> dict[str, str]:
    if not names:
        return {}
    uniq = sorted(set(names))
    proc = subprocess.run(
        ["c++filt", "--no-strip-underscore"],
        input="\n".join(uniq) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    out = proc.stdout.splitlines()
    return dict(zip(uniq, out))


def short_method_name(demangled: str) -> str:
    # Strip trailing const / qualifiers and parameter list
    head = demangled.split("(", 1)[0].strip()
    # Last component after '::'
    parts = head.split("::")
    name = parts[-1].strip() if parts else head
    if name.startswith("~"):
        return "dtor"
    # Sanitize for identifier use
    name = re.sub(r"[^A-Za-z0-9_]", "_", name)
    name = re.sub(r"_+", "_", name).strip("_")
    return name or "vmethod"


def extract_vtable_from_so(so_path: Path, ti_symbol: str) -> dict[int, tuple[str, str]]:
    """Parse an AArch64 ELF shared library and extract slot_index -> (short_name, demangled_sig)
    for the primary vtable referencing ti_symbol."""
    with so_path.open("rb") as f:
        elf = ELFFile(f)
        ds = elf.get_section_by_name(".dynsym")
        if not ds:
            raise RuntimeError(f"No .dynsym in {so_path}")

        sym_by_va: dict[int, list[str]] = {}
        ti_va: int | None = None
        for s in ds.iter_symbols():
            if s["st_shndx"] == "SHN_UNDEF":
                continue
            if s.name == ti_symbol:
                ti_va = s["st_value"]
            if s["st_value"]:
                sym_by_va.setdefault(s["st_value"], []).append(s.name)
        if ti_va is None:
            raise RuntimeError(f"Symbol {ti_symbol} not found in {so_path}")

        segs = [
            (s["p_vaddr"], s["p_vaddr"] + s["p_filesz"], s["p_offset"])
            for s in elf.iter_segments()
            if s["p_type"] == "PT_LOAD"
        ]

        def va_to_off(va: int) -> int | None:
            for a, b, off in segs:
                if a <= va < b:
                    return off + (va - a)
            return None

        relas: dict[int, tuple] = {}
        rela_sec = elf.get_section_by_name(".rela.dyn")
        for r in rela_sec.iter_relocations():
            rt = r["r_info_type"]
            if rt == 1027:  # R_AARCH64_RELATIVE
                relas[r["r_offset"]] = ("REL", r["r_addend"])
            elif rt == 257:  # R_AARCH64_ABS64
                sym = ds.get_symbol(r["r_info_sym"])
                relas[r["r_offset"]] = ("ABS64", sym.name, sym["st_value"] + r["r_addend"])

        raw_slots: dict[int, str] = {}
        for off, info in sorted(relas.items()):
            matches_ti = (info[0] == "REL" and info[1] == ti_va) or (
                info[0] == "ABS64" and info[2] == ti_va
            )
            if not matches_ti:
                continue
            fo = va_to_off(off - 8)
            if fo is None:
                continue
            f.seek(fo)
            ott = struct.unpack("<q", f.read(8))[0]
            if ott != 0:
                continue
            vt_va = off + 8
            for slot in range(128):
                sva = vt_va + slot * 8
                sinfo = relas.get(sva)
                if not sinfo:
                    break
                if sinfo[0] == "ABS64":
                    raw_slots[slot] = sinfo[1]
                else:
                    names = sym_by_va.get(sinfo[1], [])
                    if names:
                        raw_slots[slot] = names[0]
                    elif slot == 0:
                        raw_slots[slot] = "__dtor__"
                    elif slot == 1:
                        raw_slots[slot] = "__deleting_dtor__"
            break

        mangled = [v for v in raw_slots.values() if v.startswith("_Z")]
        demangled = demangle_batch(mangled)
        out: dict[int, tuple[str, str]] = {}
        for slot, raw in sorted(raw_slots.items()):
            if raw == "__dtor__" or slot == 0:
                sig = demangled.get(raw, f"{ti_symbol}::~dtor()")
                out[slot] = ("dtor", sig)
            elif raw == "__deleting_dtor__" or slot == 1:
                sig = demangled.get(raw, f"{ti_symbol}::~deleting_dtor()")
                out[slot] = ("deleting_dtor", sig)
            else:
                sig = demangled.get(raw, raw)
                out[slot] = (short_method_name(sig), sig)
        return out


def propagate_to_index(
    index_path: Path,
    external_vtables: dict[str, dict[int, tuple[str, str]]],
) -> dict:
    data = json.loads(index_path.read_text())
    classes = data["classes"]
    by_name = {c["name"]: c for c in classes}

    # Build child graph (including external parents)
    children: dict[str, list[str]] = {}
    for c in classes:
        for p in c.get("parents", []):
            pn = p["name"] if isinstance(p, dict) else p
            children.setdefault(pn, []).append(c["name"])

    # Determine which external/standard base applies to each class
    # Map class_name -> (base_name, slot_map)
    class_base_slots: dict[str, tuple[str, dict[int, tuple[str, str]]]] = {}

    for base_name, slot_map in external_vtables.items():
        if base_name == "std::_Sp_counted_base":
            # Match all std::_Sp_counted_* classes directly
            for c in classes:
                if c["name"].startswith("std::_Sp_counted_"):
                    class_base_slots[c["name"]] = (base_name, slot_map)
            continue
        q = deque(children.get(base_name, []))
        seen = set()
        while q:
            cur = q.popleft()
            if cur in seen:
                continue
            seen.add(cur)
            class_base_slots[cur] = (base_name, slot_map)
            for ch in children.get(cur, []):
                q.append(ch)

    annotated_classes = 0
    annotated_slots = 0
    override_funcs: dict[str, dict] = {}

    for c in classes:
        cname = c["name"]
        entry = class_base_slots.get(cname)
        if not entry:
            continue
        base_name, slot_map = entry
        c["external_base"] = base_name
        annotated_classes += 1
        for vt in c.get("vtables", []):
            # Primary vtable only (offset_to_top == 0, first vtable)
            for s in vt.get("slots", []):
                idx = s["index"]
                if idx in slot_map:
                    mname, msig = slot_map[idx]
                    s["method_name"] = mname
                    s["method_sig"] = msig
                    s["defined_in"] = base_name
                    annotated_slots += 1
                    # Track overridden local implementations (non-dtor, non-external symbol)
                    if idx >= 2 and not s.get("symbol") and s.get("target"):
                        tva = s["target"]
                        rec = override_funcs.setdefault(
                            tva,
                            {
                                "target": tva,
                                "method_name": mname,
                                "method_sig": msig,
                                "defined_in": base_name,
                                "slot": idx,
                                "classes": [],
                            },
                        )
                        if cname not in rec["classes"]:
                            rec["classes"].append(cname)
            break  # Only primary vtable matches primary base slots

    # Store external_vtables summary in index
    data["external_vtables"] = {
        b: {str(k): {"method_name": v[0], "method_sig": v[1]} for k, v in sm.items()}
        for b, sm in external_vtables.items()
    }
    data["external_overrides"] = sorted(override_funcs.values(), key=lambda x: int(x["target"], 16))
    index_path.write_text(json.dumps(data, indent=2) + "\n")

    return {
        "index": str(index_path),
        "annotated_classes": annotated_classes,
        "annotated_slots": annotated_slots,
        "unique_override_targets": len(override_funcs),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    repo = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
    ap.add_argument(
        "--libobj",
        type=Path,
        required=True,
        help="Path to extracted libObj.so from rootfs",
    )
    ap.add_argument(
        "--indices",
        type=Path,
        nargs="+",
        default=[repo / "analysis/appfw-rtti-full/appfw-cpp-index.json"],
    )
    args = ap.parse_args()

    external_vtables: dict[str, dict[int, tuple[str, str]]] = {}
    if args.libobj.exists():
        external_vtables["ux::wgtsys::Widget"] = extract_vtable_from_so(
            args.libobj, "_ZTIN2ux6wgtsys6WidgetE"
        )
    external_vtables.update(LIBSTDCXX_KNOWN_VTABLES)

    print(f"Loaded external base vtables:")
    for b, sm in external_vtables.items():
        print(f"  {b}: {len(sm)} slots")

    for idx_path in args.indices:
        if not idx_path.exists():
            print(f"SKIP missing {idx_path}")
            continue
        res = propagate_to_index(idx_path, external_vtables)
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
