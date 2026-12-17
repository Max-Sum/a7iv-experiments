#!/usr/bin/env python3
"""Boost variable naming, data typing, and C++ function signatures in appFw.so:
  1. Label ~15k+ PRM dirty/flag .bss globals from 0x55676c0 (uint8_t)
  2. Apply exact integer widths (uint8/16/32/64_t) to g_prm_* globals via uibind_size_<N>
  3. Label __cxa_guard_acquire guard variables + exclusive .bss/.data globals via offline xrefs
  4. Apply GCC __PRETTY_FUNCTION__ return/param signatures & /CPP/<Class>* `this` pointers

Run with isolated Python (`-I`) using mcp-env:
  GHIDRA_INSTALL_DIR=... JAVA_HOME=... \
  .../mcp-env/bin/python -I tools/apply_appfw_vars_and_sigs.py
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import sqlite3
import time
from collections import defaultdict
from pathlib import Path
import pyghidra

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
DEFAULT_GHIDRA_DIR = os.environ.get("GHIDRA_INSTALL_DIR", "")

PRM_DISPATCH_BASE = 0x54B43E0
PRM_DIRTY_TABLE_BASE = 0x55676C0
UIBIND_TABLE_BASE = 0x56687A8
PRM_COUNT = 15255


def sanitize(name: str, max_len: int = 56) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_")
    return s[:max_len].rstrip("_") if len(s) > max_len else s


def is_default_sym(name: str) -> bool:
    return (
        name.startswith("DAT_")
        or name.startswith("UNK_")
        or name.startswith("LAB_")
        or name.startswith("FUN_")
        or name.startswith("thunk_FUN_")
    )


def extract_prm_name_from_ap(fn_name: str) -> str | None:
    if not fn_name.startswith("ap_prm_"):
        return None
    s = fn_name[7:]
    if s.startswith("dispatch_"):
        return None
    for suf in (
        "_has_exclusion",
        "_read_restore_value",
        "_write_set_value",
        "_write_actual_value",
        "_read_set_value",
        "_read_actual_value",
    ):
        if s.endswith(suf):
            return s[: -len(suf)]
    return s or None


def split_top_level_args(arg_str: str) -> list[str]:
    arg_str = arg_str.strip()
    if not arg_str or arg_str == "void":
        return []
    parts = []
    cur = []
    depth = 0
    for ch in arg_str:
        if ch in "(<[":
            depth += 1
        elif ch in ")>]":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    if cur:
        parts.append("".join(cur).strip())
    return parts


def parse_pretty_sig(sig: str) -> tuple[bool, str, str, list[str]] | None:
    """Parse GCC __PRETTY_FUNCTION__ into (is_static, ret_type_str, class_name, param_types).
    Returns None if unparseable or template/function-pointer edge case."""
    s = sig.strip()
    if not s or "(" not in s or ")" not in s:
        return None
    # Strip trailing qualifiers (const, noexcept, override, [with ...])
    s = re.sub(r"\s*\[with .*\]$", "", s)
    s = re.sub(r"\)\s*(const|volatile|noexcept|override|final|\s)+$", ")", s)
    # Find the matching parameter list '(' for the final ')'
    if not s.endswith(")"):
        return None
    depth = 0
    open_idx = -1
    for i in range(len(s) - 1, -1, -1):
        if s[i] == ")":
            depth += 1
        elif s[i] == "(":
            depth -= 1
            if depth == 0:
                open_idx = i
                break
    if open_idx <= 0:
        return None
    head = s[:open_idx].strip()
    params_raw = s[open_idx + 1 : -1].strip()
    # Skip function-pointer parameters like void (*)(int)
    if "(*)" in params_raw or "(&)" in params_raw:
        return None

    is_static = False
    for kw in ("virtual ", "static ", "inline ", "explicit "):
        if head.startswith(kw):
            if kw == "static ":
                is_static = True
            head = head[len(kw) :].strip()

    # Split head into return type and qualified function name (rightmost space outside <>)
    depth = 0
    split_idx = -1
    for i, ch in enumerate(head):
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        elif ch == " " and depth == 0:
            split_idx = i
    if split_idx < 0:
        # Constructor or destructor (no return type)
        ret_str = "void"
        qname = head
    else:
        ret_str = head[:split_idx].strip()
        qname = head[split_idx + 1 :].strip()
        # Handle 'operator ...'
        if qname.startswith("operator"):
            return None

    cls_name = ""
    if "::" in qname:
        cls_name = qname.rsplit("::", 1)[0]
    param_types = split_top_level_args(params_raw)
    return (is_static, ret_str, cls_name, param_types)


def map_cpp_type(type_str: str, dtm, cpp_structs: dict, BuiltIn: dict):
    """Map a C++ type string to a Ghidra DataType (safe for AArch64 register/pointer ABI)."""
    t = type_str.strip()
    if not t:
        return None
    # Reference or pointer -> pointer in AArch64 ABI
    is_ptr = t.endswith("*") or t.endswith("&")
    if is_ptr:
        inner = t.rstrip("*& ").strip()
        inner = re.sub(r"\b(const|volatile|restrict)\b", "", inner).strip()
        if inner == "char":
            return BuiltIn["char_ptr"]
        if inner == "void" or not inner:
            return BuiltIn["void_ptr"]
        # Check if inner matches a known /CPP/<Class> struct
        sc = sanitize(inner, 120)
        if sc in cpp_structs:
            return cpp_structs[sc]
        if "::" in inner:
            short = sanitize(inner.rsplit("::", 1)[-1], 120)
            if short in cpp_structs:
                return cpp_structs[short]
        return BuiltIn["void_ptr"]

    base = re.sub(r"\b(const|volatile|struct|class|enum)\b", "", t).strip()
    base = re.sub(r"\s+", " ", base)
    if base == "void":
        return BuiltIn["void"]
    if base == "bool":
        return BuiltIn["bool"]
    if base in ("char", "signed char", "int8_t"):
        return BuiltIn["int8"]
    if base in ("unsigned char", "uint8_t", "u8"):
        return BuiltIn["uint8"]
    if base in ("short", "short int", "signed short", "int16_t"):
        return BuiltIn["int16"]
    if base in ("unsigned short", "unsigned short int", "uint16_t", "u16"):
        return BuiltIn["uint16"]
    if base in ("int", "signed", "signed int", "int32_t"):
        return BuiltIn["int32"]
    if base in ("unsigned", "unsigned int", "uint32_t", "u32"):
        return BuiltIn["uint32"]
    if base in ("long", "long int", "long long", "int64_t", "ssize_t", "ptrdiff_t"):
        return BuiltIn["int64"]
    if base in ("unsigned long", "unsigned long int", "unsigned long long", "uint64_t", "size_t", "u64"):
        return BuiltIn["uint64"]
    if base == "float":
        return BuiltIn["float"]
    if base == "double":
        return BuiltIn["double"]
    # Enum or small value type (unknown size) -> uint32_t only if it looks like an enum, else skip!
    # Returning None for unknown by-value structs avoids corrupting AArch64 sret/multi-reg ABI!
    return None


def safe_set_data(listing, addr, dtype) -> bool:
    try:
        cur = listing.getDataAt(addr)
        if cur is not None:
            if cur.getDataType().getName() == dtype.getName():
                return False
            if cur.isDefined():
                return False
        listing.createData(addr, dtype)
        return True
    except Exception:
        return False


def process_project(
    proj_dir: str,
    proj_name: str,
    prog_name: str,
    sqlite_path: str,
    pretty_path: str,
    stl_path: str,
) -> None:
    lock_path = os.path.join(proj_dir, ".mcp.lock")
    t0 = time.time()

    with open(pretty_path, "r", encoding="utf-8") as f:
        pretty_refs = json.load(f).get("pretty_refs", [])
    with open(stl_path, "r", encoding="utf-8") as f:
        guard_sites = json.load(f).get("guard_sites", [])

    # Load .bss / .data code xrefs from SQLite (fast!)
    bss_data_code_refs: dict[int, list[int]] = defaultdict(list)
    if os.path.isfile(sqlite_path):
        conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        for target, from_va in conn.execute(
            "SELECT target, from_va FROM xrefs WHERE target BETWEEN ? AND ? AND kind != 'rela_rel'",
            (0x5A58D30, 0x8F5FFCF),
        ):
            bss_data_code_refs[target].append(from_va)
        conn.close()

    with open(lock_path, "w") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        from ghidra.program.model.symbol import SourceType
        from ghidra.program.model.listing import CodeUnit, ParameterImpl, ReturnParameterImpl
        from ghidra.program.model.listing.Function import FunctionUpdateType
        from ghidra.program.model.data import (
            VoidDataType,
            BooleanDataType,
            SignedByteDataType,
            ByteDataType,
            ShortDataType,
            UnsignedShortDataType,
            IntegerDataType,
            UnsignedIntegerDataType,
            LongLongDataType,
            UnsignedLongLongDataType,
            FloatDataType,
            DoubleDataType,
            PointerDataType,
            CharDataType,
            CategoryPath,
        )
        from ghidra.util.task import ConsoleTaskMonitor
        from java.util import ArrayList

        monitor = ConsoleTaskMonitor()
        with pyghidra.open_project(proj_dir, proj_name, create=False) as project:
            with pyghidra.program_context(project, f"/{prog_name}") as program:
                fm = program.getFunctionManager()
                st = program.getSymbolTable()
                listing = program.getListing()
                mem = program.getMemory()
                dtm = program.getDataTypeManager()
                addr_space = program.getAddressFactory().getDefaultAddressSpace()

                BuiltIn = {
                    "void": VoidDataType.dataType,
                    "bool": BooleanDataType.dataType,
                    "int8": SignedByteDataType.dataType,
                    "uint8": ByteDataType.dataType,
                    "int16": ShortDataType.dataType,
                    "uint16": UnsignedShortDataType.dataType,
                    "int32": IntegerDataType.dataType,
                    "uint32": UnsignedIntegerDataType.dataType,
                    "int64": LongLongDataType.dataType,
                    "uint64": UnsignedLongLongDataType.dataType,
                    "float": FloatDataType.dataType,
                    "double": DoubleDataType.dataType,
                    "void_ptr": PointerDataType(VoidDataType.dataType),
                    "char_ptr": PointerDataType(CharDataType.dataType),
                }
                WIDTH_TYPES = {
                    1: BuiltIn["uint8"],
                    2: BuiltIn["uint16"],
                    4: BuiltIn["uint32"],
                    8: BuiltIn["uint64"],
                }

                # Collect /CPP/<Class> struct pointer types
                cpp_structs: dict[str, object] = {}
                cpp_cat = dtm.getCategory(CategoryPath("/CPP"))
                if cpp_cat is not None:
                    for dt in cpp_cat.getDataTypes():
                        ptr_dt = PointerDataType(dt)
                        cpp_structs[sanitize(dt.getName(), 120)] = ptr_dt
                        cpp_structs[dt.getName()] = ptr_dt

                # --- Prepare Step 1 & 2: PRM dirty flags + PRM sizes ---
                bss_blk = mem.getBlock(".bss")
                bss_lo = int(bss_blk.getStart().getOffset())
                bss_hi = int(bss_blk.getEnd().getOffset())
                dr_blk = mem.getBlock(".data.rel.ro")
                dr_lo = int(dr_blk.getStart().getOffset())
                dr_hi = int(dr_blk.getEnd().getOffset())

                dirty_labels: dict[int, tuple[str, str]] = {}  # va -> (name, plate)
                flag_labels: dict[int, tuple[str, str]] = {}
                prm_param_sizes: dict[str, int] = {}

                for prm_id in range(PRM_COUNT):
                    try:
                        fn_va = mem.getLong(addr_space.getAddress(PRM_DISPATCH_BASE + prm_id * 0x30)) & 0xFFFFFFFFFFFFFFFF
                    except Exception:
                        continue
                    fn = fm.getFunctionAt(addr_space.getAddress(fn_va))
                    if fn is None:
                        continue
                    pname = extract_prm_name_from_ap(fn.getName())
                    if not pname:
                        continue

                    # Dirty/flag descriptor
                    try:
                        desc_va = mem.getLong(addr_space.getAddress(PRM_DIRTY_TABLE_BASE + prm_id * 8)) & 0xFFFFFFFFFFFFFFFF
                        if dr_lo <= desc_va <= dr_hi - 16:
                            dirty_va = mem.getLong(addr_space.getAddress(desc_va)) & 0xFFFFFFFFFFFFFFFF
                            cnt = mem.getLong(addr_space.getAddress(desc_va + 8)) & 0xFFFFFFFFFFFFFFFF
                            if bss_lo <= dirty_va <= bss_hi and dirty_va not in dirty_labels:
                                dirty_labels[dirty_va] = (
                                    f"g_prm_dirty_{sanitize(pname, 50)}_{dirty_va:08x}",
                                    f"[PRM DirtyFlag] prm_id={prm_id} param={pname}",
                                )
                            if 0 < cnt <= 64 and desc_va + 16 + cnt * 8 <= dr_hi:
                                for k in range(cnt):
                                    fva = mem.getLong(addr_space.getAddress(desc_va + 16 + k * 8)) & 0xFFFFFFFFFFFFFFFF
                                    if bss_lo <= fva <= bss_hi and fva not in dirty_labels and fva not in flag_labels:
                                        flag_labels[fva] = (
                                            f"g_prm_flag_{sanitize(pname, 46)}_{k}_{fva:08x}",
                                            f"[PRM DepFlag] prm_id={prm_id} param={pname} idx={k}",
                                        )
                    except Exception:
                        pass

                    # UIBind slot 3 -> uibind_size_<N>_*
                    try:
                        sz_fn_va = mem.getLong(addr_space.getAddress(UIBIND_TABLE_BASE + prm_id * 0x30 + 0x18)) & 0xFFFFFFFFFFFFFFFF
                        sz_fn = fm.getFunctionAt(addr_space.getAddress(sz_fn_va))
                        if sz_fn is not None:
                            m = re.match(r"^uibind_size_(\d+)_", sz_fn.getName())
                            if m:
                                nbytes = int(m.group(1))
                                if nbytes in WIDTH_TYPES:
                                    prm_param_sizes[sanitize(pname, 68)] = nbytes
                    except Exception:
                        pass

                # --- Prepare Step 3: Exclusive .bss/.data globals ---
                excl_global_labels: dict[int, tuple[str, str]] = {}
                for target_va, from_vas in bss_data_code_refs.items():
                    if target_va in dirty_labels or target_va in flag_labels:
                        continue
                    addr = addr_space.getAddress(target_va)
                    prim = st.getPrimarySymbol(addr)
                    if prim is not None and not is_default_sym(prim.getName()):
                        continue
                    fn_names = set()
                    classes = set()
                    has_unnamed = False
                    for fva in from_vas:
                        fn = fm.getFunctionContaining(addr_space.getAddress(fva))
                        if fn is None:
                            continue
                        n = fn.getName()
                        if is_default_sym(n):
                            has_unnamed = True
                            break
                        fn_names.add(n)
                        if "__" in n and not n.startswith(("uibind_", "prm_", "ap_prm_", "menu_get_", "rtti_")):
                            classes.add(n.split("__")[0])
                    if has_unnamed or not fn_names:
                        continue
                    if len(fn_names) == 1:
                        only_fn = next(iter(fn_names))
                        short = sanitize(re.sub(r"_[0-9a-f]{8}$", "", only_fn), 50)
                        excl_global_labels[target_va] = (
                            f"g_static_{short}_{target_va:08x}",
                            f"[ExclusiveGlobal] only referenced by {only_fn}",
                        )
                    elif len(classes) == 1:
                        only_cls = next(iter(classes))
                        excl_global_labels[target_va] = (
                            f"g_{sanitize(only_cls, 52)}_{target_va:08x}",
                            f"[ClassGlobal] referenced by {len(fn_names)} methods of {only_cls}",
                        )

                # --- Prepare Step 4a: Map __PRETTY_FUNCTION__ to functions ---
                fn_pretty_sigs: dict[int, set[str]] = defaultdict(set)
                for rec in pretty_refs:
                    fva = int(rec["from_va"], 16)
                    fn = fm.getFunctionContaining(addr_space.getAddress(fva))
                    if fn is not None:
                        sig = rec.get("sig", "")
                        # Skip known inlined utilities
                        if "lib::string::" in sig or "std::" in sig:
                            continue
                        fn_pretty_sigs[int(fn.getEntryPoint().getOffset())].add(sig)

                # --- Apply everything in one transaction ---
                stats = {
                    "dirty_labeled": 0,
                    "flag_labeled": 0,
                    "prm_typed": 0,
                    "guard_labeled": 0,
                    "excl_labeled": 0,
                    "sigs_applied": 0,
                    "this_applied": 0,
                }

                with pyghidra.transaction(program, "Apply variable names, types, and C++ signatures"):
                    # 1. Dirty & dep flags
                    for va, (name, plate) in dirty_labels.items():
                        addr = addr_space.getAddress(va)
                        prim = st.getPrimarySymbol(addr)
                        if prim is None or is_default_sym(prim.getName()):
                            try:
                                st.createLabel(addr, name, SourceType.USER_DEFINED)
                                listing.setComment(addr, CodeUnit.PLATE_COMMENT, plate)
                                safe_set_data(listing, addr, BuiltIn["uint8"])
                                stats["dirty_labeled"] += 1
                            except Exception:
                                pass
                    for va, (name, plate) in flag_labels.items():
                        addr = addr_space.getAddress(va)
                        prim = st.getPrimarySymbol(addr)
                        if prim is None or is_default_sym(prim.getName()):
                            try:
                                st.createLabel(addr, name, SourceType.USER_DEFINED)
                                listing.setComment(addr, CodeUnit.PLATE_COMMENT, plate)
                                safe_set_data(listing, addr, BuiltIn["uint8"])
                                stats["flag_labeled"] += 1
                            except Exception:
                                pass

                    # 2. Apply exact widths to existing g_prm_* globals
                    sit = st.getAllSymbols(True)
                    while sit.hasNext():
                        sym = sit.next()
                        sn = sym.getName()
                        if sn.startswith("g_prm_") and not sn.startswith(("g_prm_dirty_", "g_prm_flag_")):
                            m = re.match(r"^g_prm_(.+)_[0-9a-f]{8}$", sn)
                            if m:
                                sz = prm_param_sizes.get(m.group(1))
                                if sz in WIDTH_TYPES:
                                    if safe_set_data(listing, sym.getAddress(), WIDTH_TYPES[sz]):
                                        stats["prm_typed"] += 1

                    # 3a. Guard variables
                    for gs in guard_sites:
                        if not gs.get("guard_va") or not gs.get("call_va"):
                            continue
                        gva = int(gs["guard_va"], 16)
                        cva = int(gs["call_va"], 16)
                        addr = addr_space.getAddress(gva)
                        prim = st.getPrimarySymbol(addr)
                        if prim is None or is_default_sym(prim.getName()):
                            fn = fm.getFunctionContaining(addr_space.getAddress(cva))
                            owner = gs["classes"][0] if gs.get("classes") else (fn.getName() if fn else "singleton")
                            gname = f"g_guard_{sanitize(owner, 50)}_{gva:08x}"
                            try:
                                st.createLabel(addr, gname, SourceType.USER_DEFINED)
                                listing.setComment(addr, CodeUnit.PLATE_COMMENT, f"[C++11 Guard] for {owner}")
                                safe_set_data(listing, addr, BuiltIn["uint64"])
                                stats["guard_labeled"] += 1
                            except Exception:
                                pass

                    # 3b. Exclusive .bss/.data globals
                    for va, (name, plate) in excl_global_labels.items():
                        addr = addr_space.getAddress(va)
                        prim = st.getPrimarySymbol(addr)
                        if prim is None or is_default_sym(prim.getName()):
                            try:
                                st.createLabel(addr, name, SourceType.USER_DEFINED)
                                listing.setComment(addr, CodeUnit.PLATE_COMMENT, plate)
                                stats["excl_labeled"] += 1
                            except Exception:
                                pass

                    # 4a. Apply __PRETTY_FUNCTION__ signatures
                    sig_applied_vas: set[int] = set()
                    for fn_va, sigs in fn_pretty_sigs.items():
                        if len(sigs) != 1:
                            continue
                        sig = next(iter(sigs))
                        parsed = parse_pretty_sig(sig)
                        if parsed is None:
                            continue
                        is_static, ret_str, cls_name, param_strs = parsed
                        ret_dt = map_cpp_type(ret_str, dtm, cpp_structs, BuiltIn)
                        if ret_dt is None:
                            continue  # Skip unknown by-value return types (sret risk)
                        # Map all parameters; abort if any parameter is unknown by-value struct
                        param_list = ArrayList()
                        ok = True
                        if cls_name and not is_static:
                            this_dt = cpp_structs.get(sanitize(cls_name, 120)) or BuiltIn["void_ptr"]
                            param_list.add(ParameterImpl("this", this_dt, program))
                        for idx, pstr in enumerate(param_strs, 1):
                            pdt = map_cpp_type(pstr, dtm, cpp_structs, BuiltIn)
                            if pdt is None:
                                ok = False
                                break
                            param_list.add(ParameterImpl(f"arg_{idx}", pdt, program))
                        if not ok:
                            continue
                        fn = fm.getFunctionAt(addr_space.getAddress(fn_va))
                        if fn is None or fn.isExternal():
                            continue
                        try:
                            ret_param = ReturnParameterImpl(ret_dt, program)
                            fn.updateFunction(
                                None,
                                ret_param,
                                param_list,
                                FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS,
                                True,
                                SourceType.USER_DEFINED,
                            )
                            sig_applied_vas.add(fn_va)
                            stats["sigs_applied"] += 1
                        except Exception:
                            pass

                    # 4b. Apply /CPP/<Class>* `this` pointer to remaining C++ member functions
                    fit = fm.getFunctions(True)
                    while fit.hasNext():
                        fn = fit.next()
                        if fn.isExternal():
                            continue
                        fn_va = int(fn.getEntryPoint().getOffset())
                        if fn_va in sig_applied_vas:
                            continue
                        fname = fn.getName()
                        if "__" not in fname:
                            continue
                        if fname.startswith(("uibind_", "prm_", "ap_prm_", "menu_get_", "rtti_", "stl_", "prop_")):
                            continue
                        cls_prefix = fname.split("__", 1)[0]
                        this_dt = cpp_structs.get(cls_prefix)
                        if this_dt is None:
                            continue
                        params = fn.getParameters()
                        if not params or len(params) == 0:
                            continue
                        p0 = params[0]
                        if p0.getName() == "this":
                            continue
                        try:
                            p0.setName("this", SourceType.USER_DEFINED)
                            p0.setDataType(this_dt, SourceType.USER_DEFINED)
                            stats["this_applied"] += 1
                        except Exception:
                            pass

                program.save("Apply variable names, types, and C++ signatures", monitor)

    dt = time.time() - t0
    print(f"[{proj_dir}] {stats} ({dt:.1f}s)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock-dir", required=True, help="Path to stock appFw Ghidra project directory")
    ap.add_argument("--cfw-dir", default=None, help="Optional path to CFW appFw Ghidra project directory")
    ap.add_argument("--ghidra-dir", default=DEFAULT_GHIDRA_DIR)
    ap.add_argument("--sqlite", default=str(REPO / "analysis/offline-xrefs/appfw-xrefs.sqlite"))
    ap.add_argument("--cfw-sqlite", default=None, help="Optional xrefs SQLite for --cfw-dir")
    ap.add_argument("--pretty", default=str(REPO / "analysis/appfw-rtti-full/appfw-pretty-and-files.json"))
    ap.add_argument("--stl", default=str(REPO / "analysis/appfw-rtti-full/appfw-stl-singletons.json"))
    args = ap.parse_args()

    if args.ghidra_dir:
        os.environ["GHIDRA_INSTALL_DIR"] = args.ghidra_dir
    pyghidra.start()
    process_project(args.stock_dir, "Sony", "appFw.so", args.sqlite, args.pretty, args.stl)
    if args.cfw_dir and os.path.isdir(args.cfw_dir):
        cfw_sqlite = args.cfw_sqlite if args.cfw_sqlite and os.path.isfile(args.cfw_sqlite) else args.sqlite
        process_project(args.cfw_dir, "Sony", "appFw.so", cfw_sqlite, args.pretty, args.stl)


if __name__ == "__main__":
    main()
