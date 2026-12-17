#!/usr/bin/env python3
"""Apply two high-confidence enrichments to a Ghidra appFw project:
  1. Sony 0x02cfXXXX property-ID function naming (prop_<NAME>_<addr> for
     single-property unnamed FUN_* functions) + multi-property plate comments
     + reverse index prop_id -> [referencing functions] for MCP lookup_property.
  2. Multi-hop exclusive C++ class owner call-graph propagation
     (<Class>__priv_<addr> for unnamed FUN_* functions called exclusively by
     one known C++ class, iterated to fixed point).

Run with isolated Python (`-I`) in a pyghidra environment:
  GHIDRA_INSTALL_DIR=/path/to/ghidra JAVA_HOME=/path/to/jdk \
  python -I tools/re/apply_appfw_props_and_priv.py ...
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

CLS_OWNER_RE = re.compile(
    r"^(.+?)__(?:vslot_\d+|lca_vslot_\d+|ctor|dtor|deleting_dtor|getInstance|"
    r"on[A-Z]\w+|_M_\w+|set[A-Z]\w+|get[A-Z]\w+|calc[A-Z]\w+|is[A-Z]\w+|reset|sys_\w+|priv)_"
)


def sanitize(name: str, max_len: int = 80) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", name)
    s = re.sub(r"_+", "_", s).strip("_")
    if len(s) > max_len:
        s = s[:max_len].rstrip("_")
    return s or "item"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", type=Path, required=True)
    ap.add_argument("--project-name", default="Sony")
    ap.add_argument("--program-name", default="appFw.so")
    ap.add_argument("--prop-sites", type=Path, required=True)
    ap.add_argument("--prop-refs-out", type=Path, required=True)
    ap.add_argument("--max-hops", type=int, default=6)
    ap.add_argument("--ghidra-dir", default=DEFAULT_GHIDRA_DIR)
    args = ap.parse_args()

    prop_sites_data = json.loads(args.prop_sites.read_text())

    os.environ.setdefault("GHIDRA_INSTALL_DIR", args.ghidra_dir)
    import pyghidra

    t_start = time.time()
    pyghidra.start(install_dir=args.ghidra_dir)

    from ghidra.program.model.listing import CodeUnit
    from ghidra.program.model.symbol import SourceType

    lock_path = args.project_dir / ".mcp.lock"
    lock_fd = lock_path.open("a+")
    fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX)

    stats = {
        "prop_single_renamed": 0,
        "prop_multi_commented": 0,
        "prop_total_funcs": 0,
        "priv_renamed_total": 0,
        "priv_by_hop": {},
    }
    prop_refs: dict[str, list[dict]] = defaultdict(list)

    try:
        with pyghidra.open_project(args.project_dir, args.project_name) as project:
            with pyghidra.program_context(project, "/" + args.program_name) as program:
                monitor = pyghidra.task_monitor()
                fm = program.getFunctionManager()
                rm = program.getReferenceManager()
                listing = program.getListing()
                af = program.getAddressFactory().getDefaultAddressSpace()

                def to_addr(va: int):
                    return af.getAddress(va)

                def add_plate(addr, note: str) -> None:
                    cur = listing.getComment(CodeUnit.PLATE_COMMENT, addr)
                    if cur and note in cur:
                        return
                    listing.setComment(addr, CodeUnit.PLATE_COMMENT, f"{cur}\n{note}" if cur else note)

                # --- Pass 1: Group property sites by containing Ghidra function ---
                fn_props: dict[int, tuple[object, dict[str, str]]] = {}
                for s in prop_sites_data.get("sites", []):
                    sva = int(s["site_va"], 16)
                    fn = fm.getFunctionContaining(to_addr(sva))
                    if fn is None or fn.isExternal():
                        continue
                    eva = fn.getEntryPoint().getOffset()
                    if eva not in fn_props:
                        fn_props[eva] = (fn, {})
                    fn_props[eva][1][s["prop_id"]] = s["name"]
                stats["prop_total_funcs"] = len(fn_props)

                # --- Pass 2 prep: Snapshot all non-external functions, owners, and direct callers ---
                fn_by_off: dict[int, object] = {}
                fn_owner: dict[int, str] = {}
                unnamed_offs: list[int] = []
                for fn in fm.getFunctions(True):
                    if fn.isExternal():
                        continue
                    off = fn.getEntryPoint().getOffset()
                    fn_by_off[off] = fn
                    name = str(fn.getName())
                    if name.startswith("FUN_"):
                        unnamed_offs.append(off)
                    else:
                        m = CLS_OWNER_RE.match(name)
                        if m:
                            fn_owner[off] = m.group(1)

                # Build direct caller map for unnamed functions only (fast!)
                callers_of: dict[int, list[int]] = {}
                for off in unnamed_offs:
                    fn = fn_by_off[off]
                    c_offs: list[int] = []
                    for r in rm.getReferencesTo(fn.getEntryPoint()):
                        if r.getReferenceType().isCall():
                            cf = fm.getFunctionContaining(r.getFromAddress())
                            if cf is not None and not cf.isExternal():
                                coff = cf.getEntryPoint().getOffset()
                                if coff != off:  # ignore self-recursion
                                    c_offs.append(coff)
                    if c_offs:
                        callers_of[off] = c_offs

                # Iterative exclusive-owner propagation
                promoted: dict[int, tuple[str, int]] = {}  # off -> (owner_class, hop)
                remaining = set(callers_of.keys())
                for hop in range(1, args.max_hops + 1):
                    newly: dict[int, str] = {}
                    for off in list(remaining):
                        c_offs = callers_of[off]
                        owners = set()
                        all_known = True
                        for coff in c_offs:
                            ow = fn_owner.get(coff)
                            if ow is None:
                                all_known = False
                                break
                            owners.add(ow)
                            if len(owners) > 1:
                                break
                        if all_known and len(owners) == 1:
                            newly[off] = next(iter(owners))
                    if not newly:
                        break
                    for off, ow in newly.items():
                        fn_owner[off] = ow
                        promoted[off] = (ow, hop)
                        remaining.discard(off)
                    stats["priv_by_hop"][str(hop)] = len(newly)
                stats["priv_renamed_total"] = len(promoted)

                # --- Apply both passes in one Ghidra transaction ---
                with pyghidra.transaction(program, "Apply property-ID naming & exclusive C++ private helper propagation"):
                    # 1. Property-ID naming & comments (takes priority over generic priv_ for single-prop FUN_*)
                    prop_renamed_offs: set[int] = set()
                    for eva, (fn, pmap) in sorted(fn_props.items()):
                        cur_name = str(fn.getName())
                        if len(pmap) == 1:
                            pid, pname = next(iter(pmap.items()))
                            if cur_name.startswith("FUN_"):
                                new_name = f"prop_{sanitize(pname, 72)}_{eva:08x}"
                                fn.setName(new_name, SourceType.USER_DEFINED)
                                cur_name = new_name
                                stats["prop_single_renamed"] += 1
                                prop_renamed_offs.add(eva)
                            add_plate(fn.getEntryPoint(), f"[Property] {pid} = {pname}")
                        elif 2 <= len(pmap) <= 5:
                            plist = ", ".join(f"{pid}={pn}" for pid, pn in sorted(pmap.items()))
                            add_plate(fn.getEntryPoint(), f"[Properties] {plist}")
                            stats["prop_multi_commented"] += 1
                        else:
                            sample = ", ".join(f"{pid}={pn}" for pid, pn in sorted(pmap.items())[:5])
                            add_plate(fn.getEntryPoint(), f"[Properties ({len(pmap)})] {sample}, ...")
                            stats["prop_multi_commented"] += 1

                    # 2. Exclusive C++ class private helper naming
                    actual_priv = 0
                    for off, (ow, hop) in sorted(promoted.items()):
                        if off in prop_renamed_offs:
                            # Keep property name, still note exclusive class caller in plate!
                            add_plate(fn_by_off[off].getEntryPoint(), f"[C++ private helper] Exclusively called by {ow} (hop {hop})")
                            continue
                        fn = fn_by_off[off]
                        if not str(fn.getName()).startswith("FUN_"):
                            continue
                        new_name = f"{sanitize(ow, 80)}__priv_{off:08x}"
                        fn.setName(new_name, SourceType.USER_DEFINED)
                        add_plate(fn.getEntryPoint(), f"[C++ private helper] Exclusively called by {ow} (hop {hop})")
                        actual_priv += 1
                    stats["priv_renamed_total"] = actual_priv

                    # Build final reverse prop_id -> [funcs] index with updated names
                    for eva, (fn, pmap) in sorted(fn_props.items()):
                        fname = str(fn.getName())
                        for pid in pmap:
                            prop_refs[pid].append({"va": f"0x{eva:x}", "name": fname})

                program.save("Applied property-ID naming and C++ private helper propagation", monitor)
    finally:
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
        lock_fd.close()

    args.prop_refs_out.write_text(
        json.dumps(
            {
                "schema": "appfw-prop-refs-v1",
                "unique_props": len(prop_refs),
                "refs": dict(sorted(prop_refs.items())),
            },
            indent=2,
        )
        + "\n"
    )

    print(json.dumps({
        "project": str(args.project_dir.name),
        "elapsed_s": round(time.time() - t_start, 2),
        "stats": stats,
    }, indent=2))


if __name__ == "__main__":
    main()
