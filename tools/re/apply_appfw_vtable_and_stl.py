#!/usr/bin/env python3
"""Apply external base-class vtable override names, C++11 singleton & global
object labels, pure STL boilerplate tags, and .init_array labels to a Ghidra
appFw project via pyghidra.

Run with isolated Python (`-I`) in a pyghidra environment:
  GHIDRA_INSTALL_DIR=/path/to/ghidra JAVA_HOME=/path/to/jdk \
  python -I tools/re/apply_appfw_vtable_and_stl.py ...
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path

DEFAULT_GHIDRA_DIR = os.environ.get("GHIDRA_INSTALL_DIR", "")

STL_KIND_PRIORITY = [
    "rbtree_insert",
    "rbtree_erase",
    "vector_realloc",
    "list_op",
    "function_invoke",
    "rbtree_iter",
    "bounds_check",
    "alloc_helper",
    "string_logic",
]

AUTO_VSLOT_RE = re.compile(r"__(?:lca_)?vslot_\d+_(?:_impl_)?[0-9a-f]+$")


def sanitize(name: str, max_len: int = 96) -> str:
    s = name.replace("::", "_")
    s = re.sub(r"[^A-Za-z0-9_]", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if len(s) > max_len:
        s = s[:max_len].rstrip("_")
    return s or "cls"


def is_auto_name(name: str) -> bool:
    if name.startswith("FUN_") or name.startswith("rtti_"):
        return True
    if AUTO_VSLOT_RE.search(name):
        return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", type=Path, required=True)
    ap.add_argument("--project-name", required=True)
    ap.add_argument("--program-name", required=True)
    ap.add_argument("--cpp-index", type=Path, required=True)
    ap.add_argument("--stl-manifest", type=Path, required=True)
    ap.add_argument("--ghidra-dir", default=DEFAULT_GHIDRA_DIR)
    args = ap.parse_args()

    cpp_data = json.loads(args.cpp_index.read_text())
    stl_data = json.loads(args.stl_manifest.read_text())

    os.environ.setdefault("GHIDRA_INSTALL_DIR", args.ghidra_dir)
    import pyghidra

    t_start = time.time()
    pyghidra.start(install_dir=args.ghidra_dir)

    from ghidra.program.model.listing import CodeUnit
    from ghidra.program.model.symbol import SourceType
    from ghidra.util.task import ConsoleTaskMonitor

    lock_path = args.project_dir / ".mcp.lock"
    lock_fd = lock_path.open("a+")
    fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX)

    stats = {
        "overrides_renamed": 0,
        "overrides_commented": 0,
        "overrides_preserved_manual": 0,
        "singletons_renamed": 0,
        "singletons_commented": 0,
        "globals_labeled": 0,
        "stl_renamed": 0,
        "stl_skipped_impure": 0,
        "init_array_renamed": 0,
    }
    stl_by_kind: dict[str, int] = defaultdict(int)
    resolved_singletons: list[dict] = []
    resolved_globals: list[dict] = []
    stl_helpers_list: list[dict] = []

    try:
        with pyghidra.open_project(args.project_dir, args.project_name) as project:
            with pyghidra.program_context(project, "/" + args.program_name) as program:
                monitor = pyghidra.task_monitor()
                fm = program.getFunctionManager()
                st = program.getSymbolTable()
                listing = program.getListing()
                af = program.getAddressFactory().getDefaultAddressSpace()

                def to_addr(va: int):
                    return af.getAddress(va)

                def add_plate(addr, note: str) -> None:
                    cur = listing.getComment(CodeUnit.PLATE_COMMENT, addr)
                    if cur and note in cur:
                        return
                    listing.setComment(addr, CodeUnit.PLATE_COMMENT, f"{cur}\n{note}" if cur else note)

                with pyghidra.transaction(program, "Apply external vtable, STL, singleton & init_array enrichment"):
                    # --- Pass 1: External & libstdc++ base-class vtable overrides ---
                    for ov in cpp_data.get("external_overrides", []):
                        tva = int(ov["target"], 16)
                        addr = to_addr(tva)
                        fn = fm.getFunctionAt(addr)
                        if fn is None:
                            continue
                        mname = ov["method_name"]
                        msig = ov["method_sig"]
                        defined_in = ov["defined_in"]
                        slot = ov["slot"]
                        classes = ov["classes"]
                        cur_name = fn.getName()

                        if len(classes) == 1:
                            new_name = f"{sanitize(classes[0], 80)}__{mname}_{tva:08x}"
                        else:
                            new_name = f"{sanitize(defined_in, 48)}__shared_{mname}_{tva:08x}"

                        if is_auto_name(cur_name):
                            if cur_name != new_name:
                                fn.setName(new_name, SourceType.USER_DEFINED)
                                stats["overrides_renamed"] += 1
                        elif cur_name != new_name:
                            stats["overrides_preserved_manual"] += 1

                        cls_note = classes[0] if len(classes) == 1 else f"{len(classes)} subclasses of {defined_in}"
                        add_plate(addr, f"[External vtable override] {msig} (slot {slot} / +0x{slot*8:x}; {cls_note})")
                        stats["overrides_commented"] += 1

                    # --- Pass 2a: __cxa_guard_acquire singletons ---
                    seen_guard_funcs: set[int] = set()
                    for g in stl_data.get("guard_sites", []):
                        cva = int(g["call_va"], 16)
                        fn = fm.getFunctionContaining(to_addr(cva))
                        if fn is None:
                            continue
                        eva = fn.getEntryPoint().getOffset()
                        if eva in seen_guard_funcs:
                            continue
                        seen_guard_funcs.add(eva)
                        classes = g.get("classes", [])
                        cur_name = fn.getName()
                        if len(classes) == 1 and cur_name.startswith("FUN_"):
                            new_name = f"{sanitize(classes[0], 80)}__getInstance_{eva:08x}"
                            fn.setName(new_name, SourceType.USER_DEFINED)
                            cur_name = new_name
                            stats["singletons_renamed"] += 1
                        cls_str = ", ".join(classes) if classes else "static_object"
                        add_plate(
                            fn.getEntryPoint(),
                            f"[C++11 singleton] __cxa_guard_acquire guard={g.get('guard_va')} ({cls_str})",
                        )
                        stats["singletons_commented"] += 1
                        resolved_singletons.append({
                            "func_va": hex(eva),
                            "func_name": cur_name,
                            "guard_va": g.get("guard_va"),
                            "classes": classes,
                            "via": g.get("via"),
                        })

                    # --- Pass 2b: __cxa_atexit global C++ objects ---
                    seen_global_objs: set[int] = set()
                    for gl in stl_data.get("atexit_globals", []):
                        ova = int(gl["obj_va"], 16)
                        if ova in seen_global_objs:
                            continue
                        seen_global_objs.add(ova)
                        addr = to_addr(ova)
                        cls = gl["class"]
                        label = f"g_{sanitize(cls, 64)}_{ova:08x}"
                        primary = st.getPrimarySymbol(addr)
                        if primary is None or primary.getSource() != SourceType.USER_DEFINED:
                            st.createLabel(addr, label, SourceType.USER_DEFINED)
                            stats["globals_labeled"] += 1
                        else:
                            label = primary.getName()
                        add_plate(addr, f"[Global C++ object] {cls} (dtor={gl['dtor']}, reg={gl['call_va']})")
                        resolved_globals.append({
                            "obj_va": hex(ova),
                            "label": label,
                            "class": cls,
                            "dtor": gl["dtor"],
                        })

                    # --- Pass 3: Pure STL template boilerplate tagging ---
                    plt_start = int(stl_data["plt_range"][0], 16)
                    plt_end = int(stl_data["plt_range"][1], 16)

                    func_to_stl: dict[int, tuple[object, set[str], set[str]]] = {}
                    for cs in stl_data.get("stl_callsites", []):
                        cva = int(cs["call_va"], 16)
                        fn = fm.getFunctionContaining(to_addr(cva))
                        if fn is None:
                            continue
                        eva = fn.getEntryPoint().getOffset()
                        if eva not in func_to_stl:
                            func_to_stl[eva] = (fn, set(), set())
                        func_to_stl[eva][1].add(cs["kind"])
                        func_to_stl[eva][2].add(cs["symbol"])

                    for eva, (fn, kinds, syms) in sorted(func_to_stl.items()):
                        if not fn.getName().startswith("FUN_"):
                            continue
                        # Pick highest-priority STL kind
                        kind = next((k for k in STL_KIND_PRIORITY if k in kinds), sorted(kinds)[0])
                        body_size = fn.getBody().getNumAddresses()
                        called = list(fn.getCalledFunctions(monitor))
                        non_plt = 0
                        for callee in called:
                            if callee.equals(fn):
                                continue
                            if callee.isExternal() or callee.isThunk():
                                continue
                            c_off = callee.getEntryPoint().getOffset()
                            if plt_start <= c_off < plt_end:
                                continue
                            non_plt += 1

                        if kind in ("rbtree_insert", "rbtree_erase", "vector_realloc", "list_op"):
                            pure = body_size <= 1024 and non_plt <= 1
                        elif kind in ("function_invoke", "rbtree_iter"):
                            pure = body_size <= 256 and non_plt == 0
                        else:
                            pure = body_size <= 192 and non_plt == 0

                        if not pure:
                            stats["stl_skipped_impure"] += 1
                            continue

                        new_name = f"stl_{kind}_{eva:08x}"
                        fn.setName(new_name, SourceType.USER_DEFINED)
                        add_plate(
                            fn.getEntryPoint(),
                            f"[STL boilerplate] {kind} (size={body_size}B, calls: {', '.join(sorted(syms)[:4])})",
                        )
                        stats["stl_renamed"] += 1
                        stl_by_kind[kind] += 1
                        stl_helpers_list.append({
                            "va": hex(eva),
                            "name": new_name,
                            "kind": kind,
                            "size": int(body_size),
                        })

                    # --- Pass 4: .init_array global initializers ---
                    for ent in stl_data.get("init_array", []):
                        iva = int(ent["va"], 16)
                        idx = ent["index"]
                        fn = fm.getFunctionAt(to_addr(iva))
                        if fn is None or not fn.getName().startswith("FUN_"):
                            continue
                        new_name = f"global_init_{idx:03d}_{iva:08x}"
                        fn.setName(new_name, SourceType.USER_DEFINED)
                        add_plate(fn.getEntryPoint(), f"[.init_array[{idx}]] Static/global constructor initializer")
                        stats["init_array_renamed"] += 1

                program.save("Applied external vtable, STL, singleton, and init_array enrichment", monitor)
    finally:
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
        lock_fd.close()

    # Persist discovered singletons & globals back into appfw-cpp-index.json
    cls_singletons: dict[str, list[dict]] = defaultdict(list)
    for s in resolved_singletons:
        for cn in s["classes"]:
            cls_singletons[cn].append({"func_va": s["func_va"], "func_name": s["func_name"], "guard_va": s["guard_va"]})
    cls_globals: dict[str, list[dict]] = defaultdict(list)
    for g in resolved_globals:
        cls_globals[g["class"]].append({"obj_va": g["obj_va"], "label": g["label"]})

    for c in cpp_data["classes"]:
        cn = c["name"]
        if cn in cls_singletons:
            c["singletons"] = cls_singletons[cn]
        if cn in cls_globals:
            c["globals"] = cls_globals[cn]

    cpp_data["singletons"] = resolved_singletons
    cpp_data["globals"] = resolved_globals
    cpp_data["stl_helpers_summary"] = dict(stl_by_kind)
    args.cpp_index.write_text(json.dumps(cpp_data, indent=2) + "\n")

    print(json.dumps({
        "project": args.project_name,
        "elapsed_s": round(time.time() - t_start, 2),
        "stats": stats,
        "stl_by_kind": dict(stl_by_kind),
    }, indent=2))


if __name__ == "__main__":
    main()
