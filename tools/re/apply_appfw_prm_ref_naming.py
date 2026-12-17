#!/usr/bin/env python3
"""Auto-name unnamed FUN_* in appFw.so (#4 menu_get table, #5a prm_cb table, and general
single-PRM / single-BKID functions) by tracing unique references to already-named
ap_prm_*, prm_*__get_ptr_*, uibind_*, g_prm_*, and g_bkid_* symbols.

Run with isolated Python (`-I`) using mcp-env:
  GHIDRA_INSTALL_DIR=... JAVA_HOME=... \
  .../mcp-env/bin/python -I tools/apply_appfw_prm_ref_naming.py
"""

from __future__ import annotations

import argparse
import fcntl
import os
import re
import time
import pyghidra

DEFAULT_GHIDRA_DIR = os.environ.get("GHIDRA_INSTALL_DIR", "")

# Table ranges in .data.rel.ro
MENU_GET_TABLE_LO = 0x510D408
MENU_GET_TABLE_HI = 0x5115EA0
PRM_CB_TABLE_LO = 0x58866B8
PRM_CB_TABLE_HI = 0x58C7648


def sanitize(name: str, max_len: int = 58) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_")
    return s[:max_len].rstrip("_") if len(s) > max_len else s


def is_default_fn(name: str) -> bool:
    return name.startswith("FUN_") or name.startswith("thunk_FUN_")


def extract_prm_or_bkid(sym_name: str) -> tuple[str, str] | None:
    """Return ('prm', canonical_name) or ('bkid', canonical_name) if sym_name is a PRM/BKID symbol."""
    if sym_name.startswith("prm_") and "__get_ptr_" in sym_name:
        return ("prm", sym_name[4 : sym_name.index("__get_ptr_")])
    if sym_name.startswith("uibind_") and "__" in sym_name:
        if sym_name.startswith("uibind_size_"):
            return None
        return ("prm", sym_name[7 : sym_name.index("__")])
    if sym_name.startswith("ap_prm_"):
        s = sym_name[7:]
        # Strip known dispatch/role prefixes or suffixes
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
                s = s[: -len(suf)]
                break
        if s:
            return ("prm", s)
    if sym_name.startswith("g_prm_"):
        # g_prm_<name>_<8hex>
        m = re.match(r"^g_prm_(.+)_[0-9a-f]{8}$", sym_name)
        if m:
            return ("prm", m.group(1))
    if sym_name.startswith("g_bkid_"):
        m = re.match(r"^g_bkid_(.+)_[0-9a-f]{8}$", sym_name)
        if m:
            return ("bkid", m.group(1))
    return None


def collect_table_targets(program, lo: int, hi: int, stride: int, ptr_offset: int) -> set[int]:
    mem = program.getMemory()
    addr_space = program.getAddressFactory().getDefaultAddressSpace()
    tx_block = mem.getBlock(".text")
    if tx_block is None:
        return set()
    tx_lo = int(tx_block.getStart().getOffset())
    tx_hi = int(tx_block.getEnd().getOffset())

    targets: set[int] = set()
    a = lo
    while a + ptr_offset + 8 <= hi:
        try:
            val = mem.getLong(addr_space.getAddress(a + ptr_offset)) & 0xFFFFFFFFFFFFFFFF
            if tx_lo <= val <= tx_hi:
                targets.add(val)
        except Exception:
            pass
        a += stride
    return targets


def append_plate(listing, addr, line: str, CodeUnit) -> None:
    cur = listing.getComment(CodeUnit.PLATE_COMMENT, addr)
    if cur and line in cur:
        return
    new = f"{cur}\n{line}" if cur else line
    listing.setComment(addr, CodeUnit.PLATE_COMMENT, new)


def process_project(proj_dir: str, proj_name: str, prog_name: str) -> None:
    lock_path = os.path.join(proj_dir, ".mcp.lock")
    t0 = time.time()
    with open(lock_path, "w") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        from ghidra.program.model.symbol import SourceType
        from ghidra.program.model.listing import CodeUnit
        from ghidra.util.task import ConsoleTaskMonitor

        monitor = ConsoleTaskMonitor()
        with pyghidra.open_project(proj_dir, proj_name, create=False) as project:
            with pyghidra.program_context(project, f"/{prog_name}") as program:
                fm = program.getFunctionManager()
                rm = program.getReferenceManager()
                st = program.getSymbolTable()
                listing = program.getListing()

                menu_targets = collect_table_targets(program, MENU_GET_TABLE_LO, MENU_GET_TABLE_HI, 8, 0)
                cb_targets = collect_table_targets(program, PRM_CB_TABLE_LO, PRM_CB_TABLE_HI, 16, 8)

                # Pre-cache symbol names by address offset for fast lookup
                addr_to_param: dict[int, tuple[str, str]] = {}
                sit = st.getAllSymbols(True)
                while sit.hasNext():
                    sym = sit.next()
                    res = extract_prm_or_bkid(sym.getName())
                    if res is not None:
                        addr_to_param[int(sym.getAddress().getOffset())] = res

                # Scan all unnamed FUN_* functions
                to_rename: list[tuple[object, str, str, str]] = []
                counts = {"menu_get": 0, "prm_cb": 0, "prm_op": 0, "bkid_op": 0, "multi_skipped": 0}

                fit = fm.getFunctions(True)
                while fit.hasNext():
                    fn = fit.next()
                    if fn.isExternal():
                        continue
                    fname = fn.getName()
                    if not is_default_fn(fname):
                        continue

                    entry = fn.getEntryPoint()
                    entry_va = int(entry.getOffset())
                    body = fn.getBody()

                    # Collect unique (kind, param) referenced by this function
                    found: set[tuple[str, str]] = set()
                    ref_it = rm.getReferenceSourceIterator(body, True)
                    while ref_it.hasNext():
                        src_addr = ref_it.next()
                        for ref in rm.getReferencesFrom(src_addr):
                            to_va = int(ref.getToAddress().getOffset())
                            hit = addr_to_param.get(to_va)
                            if hit is not None:
                                found.add(hit)
                                if len(found) > 1:
                                    break
                        if len(found) > 1:
                            break

                    if len(found) == 0:
                        continue
                    if len(found) > 1:
                        counts["multi_skipped"] += 1
                        continue

                    kind, param = next(iter(found))
                    clean_param = sanitize(param, 56)
                    if not clean_param:
                        continue

                    if entry_va in menu_targets:
                        new_name = f"menu_get_{clean_param}_{entry_va:08x}"
                        note = f"[MenuGetter] table=0x510d408 {kind}={param}"
                        cat = "menu_get"
                    elif entry_va in cb_targets:
                        new_name = f"prm_cb_{clean_param}_{entry_va:08x}"
                        note = f"[PrmCallback] table=0x58866b8 {kind}={param}"
                        cat = "prm_cb"
                    elif kind == "prm":
                        new_name = f"prm_op_{clean_param}_{entry_va:08x}"
                        note = f"[SinglePrmRef] prm={param}"
                        cat = "prm_op"
                    else:
                        new_name = f"bkid_op_{clean_param}_{entry_va:08x}"
                        note = f"[SingleBkidRef] bkid={param}"
                        cat = "bkid_op"

                    to_rename.append((fn, new_name, note, cat))

                # Apply in one transaction
                applied = 0
                with pyghidra.transaction(program, "Apply single-PRM/BKID reverse naming"):
                    for fn, new_name, note, cat in to_rename:
                        try:
                            fn.setName(new_name, SourceType.USER_DEFINED)
                            append_plate(listing, fn.getEntryPoint(), note, CodeUnit)
                            counts[cat] += 1
                            applied += 1
                        except Exception:
                            pass
                program.save("Apply single-PRM/BKID reverse naming", monitor)

    dt = time.time() - t0
    print(
        f"[{proj_dir}] applied={applied:,} "
        f"(menu_get={counts['menu_get']:,}, prm_cb={counts['prm_cb']:,}, "
        f"prm_op={counts['prm_op']:,}, bkid_op={counts['bkid_op']:,}; "
        f"multi_skipped={counts['multi_skipped']:,}) in {dt:.1f}s"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock-dir", required=True, help="Path to stock appFw Ghidra project directory")
    ap.add_argument("--cfw-dir", default=None, help="Optional path to CFW appFw Ghidra project directory")
    ap.add_argument("--ghidra-dir", default=DEFAULT_GHIDRA_DIR)
    args = ap.parse_args()

    if args.ghidra_dir:
        os.environ["GHIDRA_INSTALL_DIR"] = args.ghidra_dir
    pyghidra.start()
    process_project(args.stock_dir, "Sony", "appFw.so")
    if args.cfw_dir and os.path.isdir(args.cfw_dir):
        process_project(args.cfw_dir, "Sony", "appFw.so")


if __name__ == "__main__":
    main()
