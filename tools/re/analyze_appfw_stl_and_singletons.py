#!/usr/bin/env python3
"""Offline ELF analysis for appFw.so:
  1. PLT call-sites for STL boilerplate helpers (RB-tree, vector, list, std::function, throw)
  2. __cxa_guard_acquire C++11 singleton sites (with ctor / inline vtable matching)
  3. __cxa_atexit global C++ object registrations (with dtor -> class matching)
  4. .init_array static constructor initializer entries

Outputs a JSON manifest consumed by apply_appfw_vtable_and_stl.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path
from elftools.elf.elffile import ELFFile


STL_PLT_PATTERNS: dict[str, str] = {
    "_ZSt29_Rb_tree_insert_and_rebalancebPSt18_Rb_tree_node_baseS0_RS_": "rbtree_insert",
    "_ZSt28_Rb_tree_rebalance_for_erasePSt18_Rb_tree_node_baseRS_": "rbtree_erase",
    "_ZSt18_Rb_tree_incrementPSt18_Rb_tree_node_base": "rbtree_iter",
    "_ZSt18_Rb_tree_incrementPKSt18_Rb_tree_node_base": "rbtree_iter",
    "_ZSt18_Rb_tree_decrementPSt18_Rb_tree_node_base": "rbtree_iter",
    "_ZSt18_Rb_tree_decrementPKSt18_Rb_tree_node_base": "rbtree_iter",
    "_ZSt20__throw_length_errorPKc": "vector_realloc",
    "_ZNSt8__detail15_List_node_base7_M_hookEPS0_": "list_op",
    "_ZNSt8__detail15_List_node_base9_M_unhookEv": "list_op",
    "_ZNSt8__detail15_List_node_base11_M_transferEPS0_S1_": "list_op",
    "_ZSt25__throw_bad_function_callv": "function_invoke",
    "_ZSt20__throw_out_of_rangePKc": "bounds_check",
    "_ZSt24__throw_out_of_range_fmtPKcz": "bounds_check",
    "_ZSt17__throw_bad_allocv": "alloc_helper",
    "_ZSt19__throw_logic_errorPKc": "string_logic",
}

EXTERNAL_DTOR_CLASSES: dict[str, str] = {
    "_ZNSt8ios_base4InitD1Ev": "std::ios_base::Init",
    "_ZNSt18condition_variableD1Ev": "std::condition_variable",
    "_ZNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEED1Ev": "std::string",
}


def decode_adrp_window(
    tb: bytes,
    text_va: int,
    start_off: int,
    end_off: int,
    got_rel: dict[int, int],
    got_sym: dict[int, str],
) -> dict[int, tuple[str, int | str]]:
    """Decode ADRP + ADD/LDR/MOV values into registers x0..x30 in [start_off, end_off)."""
    adrp: dict[int, int] = {}
    vals: dict[int, tuple[str, int | str]] = {}
    for off in range(start_off, end_off, 4):
        insn = struct.unpack_from("<I", tb, off)[0]
        pc = text_va + off
        if (insn & 0x9F000000) == 0x90000000:  # ADRP
            rd = insn & 0x1F
            immlo = (insn >> 29) & 0x3
            immhi = (insn >> 5) & 0x7FFFF
            imm = (immhi << 2) | immlo
            if imm & 0x100000:
                imm -= 0x200000
            adrp[rd] = (pc & ~0xFFF) + (imm << 12)
            vals.pop(rd, None)
        elif (insn & 0xFFC00000) == 0x91000000:  # ADD Xd, Xn, #imm12
            rd = insn & 0x1F
            rn = (insn >> 5) & 0x1F
            imm12 = (insn >> 10) & 0xFFF
            if rn in adrp:
                vals[rd] = ("va", adrp[rn] + imm12)
        elif (insn & 0xFFC00000) == 0xF9400000:  # LDR Xt, [Xn, #imm12*8]
            rt = insn & 0x1F
            rn = (insn >> 5) & 0x1F
            imm12 = ((insn >> 10) & 0xFFF) * 8
            if rn in adrp:
                gva = adrp[rn] + imm12
                if gva in got_sym:
                    vals[rt] = ("sym", got_sym[gva])
                elif gva in got_rel:
                    vals[rt] = ("va", got_rel[gva])
        elif (insn & 0xFFE0FFE0) == 0xAA0003E0:  # MOV Xd, Xm
            rd = insn & 0x1F
            rm = (insn >> 16) & 0x1F
            if rm in vals:
                vals[rd] = vals[rm]
    return vals


def analyze(binary_path: Path, cpp_index_path: Path, out_path: Path) -> dict:
    idx = json.loads(cpp_index_path.read_text())

    # Build lookup tables from appfw-cpp-index.json
    dtor_to_cls: dict[int, list[str]] = {}
    ctor_to_cls: dict[int, list[str]] = {}
    vtable_to_cls: dict[int, str] = {}
    for c in idx["classes"]:
        cn = c["name"]
        for cv in c.get("ctors", []):
            ctor_to_cls.setdefault(int(cv, 16), []).append(cn)
        for vt in c.get("vtables", []):
            vt_va = int(vt["vtable_va"], 16)
            vtable_to_cls[vt_va] = cn
            vtable_to_cls[vt_va - 0x10] = cn
            for s in vt.get("slots", []):
                if s["index"] in (0, 1) and s.get("target"):
                    dtor_to_cls.setdefault(int(s["target"], 16), []).append(cn)

    raw_bytes = binary_path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    with binary_path.open("rb") as f:
        elf = ELFFile(f)
        plt = elf.get_section_by_name(".plt")
        rela_plt = elf.get_section_by_name(".rela.plt")
        dynsym = elf.get_section_by_name(".dynsym")
        plt_start = plt["sh_addr"]
        plt_end = plt_start + plt["sh_size"]

        plt_map: dict[str, int] = {}
        plt_va_to_sym: dict[int, str] = {}
        for i, r in enumerate(rela_plt.iter_relocations()):
            sym = dynsym.get_symbol(r["r_info_sym"]).name
            va = plt_start + 32 + i * 16
            plt_map[sym] = va
            plt_va_to_sym[va] = sym

        got_rel: dict[int, int] = {}
        got_sym: dict[int, str] = {}
        rela_dyn = elf.get_section_by_name(".rela.dyn")
        ia = elf.get_section_by_name(".init_array")
        ia_start = ia["sh_addr"] if ia else 0
        ia_end = ia_start + ia["sh_size"] if ia else 0
        init_array_entries: list[tuple[int, int]] = []

        for r in rela_dyn.iter_relocations():
            rt = r["r_info_type"]
            off = r["r_offset"]
            if rt == 1027:  # R_AARCH64_RELATIVE
                got_rel[off] = r["r_addend"]
                if ia_start <= off < ia_end:
                    init_array_entries.append(((off - ia_start) // 8, r["r_addend"]))
            elif rt in (257, 1025):  # ABS64 / GLOB_DAT
                got_sym[off] = dynsym.get_symbol(r["r_info_sym"]).name
        init_array_entries.sort()

        # Data/BSS address ranges for validating global object addresses
        data_ranges = []
        for sname in (".data", ".bss", ".data.rel.ro"):
            sec = elf.get_section_by_name(sname)
            if sec:
                data_ranges.append((sec["sh_addr"], sec["sh_addr"] + sec["sh_size"]))

        def in_data_or_bss(va: int) -> bool:
            return any(a <= va < b for a, b in data_ranges)

        text = elf.get_section_by_name(".text")
        text_va = text["sh_addr"]
        tb = text.data()

        stl_target_vas = {
            plt_map[sym]: (sym, kind)
            for sym, kind in STL_PLT_PATTERNS.items()
            if sym in plt_map
        }
        guard_va = plt_map.get("__cxa_guard_acquire")
        atexit_va = plt_map.get("__cxa_atexit")

        stl_callsites: list[dict] = []
        guard_sites: list[dict] = []
        atexit_globals: list[dict] = []

        for off in range(0, len(tb), 4):
            insn = struct.unpack_from("<I", tb, off)[0]
            op = insn & 0xFC000000
            if op not in (0x94000000, 0x14000000):  # BL or B
                continue
            imm26 = insn & 0x03FFFFFF
            if imm26 & 0x02000000:
                imm26 -= 0x04000000
            target = text_va + off + (imm26 << 2)
            call_va = text_va + off

            if target in stl_target_vas:
                sym, kind = stl_target_vas[target]
                stl_callsites.append({
                    "call_va": hex(call_va),
                    "plt_va": hex(target),
                    "symbol": sym,
                    "kind": kind,
                })
            elif guard_va and target == guard_va:
                vals = decode_adrp_window(tb, text_va, max(0, off - 36), off, got_rel, got_sym)
                guard_obj = vals.get(0)
                guard_addr = hex(guard_obj[1]) if (guard_obj and guard_obj[0] == "va") else None

                # Scan forward up to 300 bytes for ctor calls or inline vtable loads
                matched_classes: list[str] = []
                matched_via: str | None = None
                adrp_f: dict[int, int] = {}
                for fwd in range(off + 4, min(len(tb), off + 300), 4):
                    fi = struct.unpack_from("<I", tb, fwd)[0]
                    fpc = text_va + fwd
                    if (fi & 0xFC000000) == 0x94000000:
                        fimm = fi & 0x03FFFFFF
                        if fimm & 0x02000000:
                            fimm -= 0x04000000
                        ft = fpc + (fimm << 2)
                        if ft in ctor_to_cls:
                            for cn in ctor_to_cls[ft]:
                                if cn not in matched_classes:
                                    matched_classes.append(cn)
                            matched_via = matched_via or "ctor_call"
                    elif (fi & 0x9F000000) == 0x90000000:
                        rd = fi & 0x1F
                        immlo = (fi >> 29) & 0x3
                        immhi = (fi >> 5) & 0x7FFFF
                        imm = (immhi << 2) | immlo
                        if imm & 0x100000:
                            imm -= 0x200000
                        adrp_f[rd] = (fpc & ~0xFFF) + (imm << 12)
                    elif (fi & 0xFFC00000) == 0xF9400000:
                        rn = (fi >> 5) & 0x1F
                        imm12 = ((fi >> 10) & 0xFFF) * 8
                        if rn in adrp_f:
                            t = got_rel.get(adrp_f[rn] + imm12)
                            if t in vtable_to_cls:
                                cn = vtable_to_cls[t]
                                if cn not in matched_classes:
                                    matched_classes.append(cn)
                                matched_via = matched_via or "inline_vtable"
                    elif (fi & 0xFFC00000) == 0x91000000:
                        rn = (fi >> 5) & 0x1F
                        imm12 = (fi >> 10) & 0xFFF
                        if rn in adrp_f:
                            t = adrp_f[rn] + imm12
                            if t in vtable_to_cls:
                                cn = vtable_to_cls[t]
                                if cn not in matched_classes:
                                    matched_classes.append(cn)
                                matched_via = matched_via or "inline_vtable"

                guard_sites.append({
                    "call_va": hex(call_va),
                    "guard_va": guard_addr,
                    "classes": matched_classes,
                    "via": matched_via,
                })
            elif atexit_va and target == atexit_va:
                vals = decode_adrp_window(tb, text_va, max(0, off - 64), off, got_rel, got_sym)
                x0 = vals.get(0)
                x1 = vals.get(1)
                if not x0 or not x1 or x1[0] != "va":
                    continue
                obj_va = int(x1[1])
                if not in_data_or_bss(obj_va):
                    continue
                cls_name: str | None = None
                dtor_desc: str = ""
                if x0[0] == "va":
                    dva = int(x0[1])
                    dtor_desc = hex(dva)
                    cands = dtor_to_cls.get(dva, [])
                    if len(set(cands)) == 1:
                        cls_name = cands[0]
                elif x0[0] == "sym":
                    dtor_desc = str(x0[1])
                    cls_name = EXTERNAL_DTOR_CLASSES.get(dtor_desc)
                if cls_name:
                    atexit_globals.append({
                        "call_va": hex(call_va),
                        "obj_va": hex(obj_va),
                        "class": cls_name,
                        "dtor": dtor_desc,
                    })

    result = {
        "schema": "appfw-stl-singletons-v1",
        "sha256": sha256,
        "plt_range": [hex(plt_start), hex(plt_end)],
        "counts": {
            "stl_callsites": len(stl_callsites),
            "guard_sites": len(guard_sites),
            "guard_sites_matched_class": sum(1 for g in guard_sites if g["classes"]),
            "atexit_globals": len(atexit_globals),
            "init_array_entries": len(init_array_entries),
        },
        "stl_callsites": stl_callsites,
        "guard_sites": guard_sites,
        "atexit_globals": atexit_globals,
        "init_array": [{"index": i, "va": hex(va)} for i, va in init_array_entries],
    }
    out_path.write_text(json.dumps(result, indent=2) + "\n")
    return result["counts"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--cpp-index", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    counts = analyze(args.binary, args.cpp_index, args.out)
    print(json.dumps({"binary": str(args.binary), "out": str(args.out), "counts": counts}, indent=2))


if __name__ == "__main__":
    main()
