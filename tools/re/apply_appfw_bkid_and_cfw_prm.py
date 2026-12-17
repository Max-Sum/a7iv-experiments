#!/usr/bin/env python3
"""Apply 7,295 g_bkid_* .bss labels to appfw & cfw015_appfw, and port 76,295 ap_prm_* names to cfw015_appfw."""

import argparse
import fcntl
import json
import os
import re
import time
import pyghidra


def sanitize(name: str, max_len: int = 80) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_")
    return s[:max_len] if len(s) > max_len else s


def is_default_name(name: str) -> bool:
    return (
        name.startswith("FUN_")
        or name.startswith("thunk_FUN_")
        or name.startswith("DAT_")
        or name.startswith("LAB_")
        or name.startswith("UNK_")
    )


def append_plate(listing, addr, line: str, CodeUnit) -> None:
    cur = listing.getComment(CodeUnit.PLATE_COMMENT, addr)
    if cur and line in cur:
        return
    new = f"{cur}\n{line}" if cur else line
    listing.setComment(addr, CodeUnit.PLATE_COMMENT, new)


def apply_bkid_labels(program, entries: list[dict], SourceType, CodeUnit) -> tuple[int, int]:
    symtab = program.getSymbolTable()
    listing = program.getListing()
    addr_space = program.getAddressFactory().getDefaultAddressSpace()

    labeled = 0
    commented = 0
    for e in entries:
        bss_va = int(e["bss_va"], 16)
        addr = addr_space.getAddress(bss_va)
        short = e["name"]
        if short.startswith("BKID_APP_"):
            short = short[len("BKID_APP_"):]
        sym_name = f"g_bkid_{sanitize(short, 64)}_{bss_va:08x}"
        plate = f"[BKID] {e['name']} | Prop {e['prop_id']} | bkid_index={e['bkid_index']} | flags={e['flags']}"

        primary = symtab.getPrimarySymbol(addr)
        if primary is None or is_default_name(primary.getName()):
            try:
                symtab.createLabel(addr, sym_name, SourceType.USER_DEFINED)
                labeled += 1
            except Exception:
                pass
        append_plate(listing, addr, plate, CodeUnit)
        commented += 1
    return labeled, commented


def collect_ap_prm_names(program) -> dict[int, str]:
    fm = program.getFunctionManager()
    out: dict[int, str] = {}
    it = fm.getFunctions(True)
    while it.hasNext():
        fn = it.next()
        name = fn.getName()
        if name.startswith("ap_prm_"):
            out[int(fn.getEntryPoint().getOffset())] = name
    return out


def port_ap_prm_names(program, prm_map: dict[int, str], SourceType) -> int:
    fm = program.getFunctionManager()
    addr_space = program.getAddressFactory().getDefaultAddressSpace()
    renamed = 0
    for va, name in prm_map.items():
        addr = addr_space.getAddress(va)
        fn = fm.getFunctionAt(addr)
        if fn is None:
            continue
        if is_default_name(fn.getName()):
            try:
                fn.setName(name, SourceType.USER_DEFINED)
                renamed += 1
            except Exception:
                pass
    return renamed


def run_on_project(proj_dir: str, proj_name: str, prog_name: str, bkid_entries: list[dict],
                   collect_prm: bool = False, port_prm: dict[int, str] | None = None):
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
                prm_map = collect_ap_prm_names(program) if collect_prm else {}
                with pyghidra.transaction(program, "Apply BKID globals and PRM names"):
                    labeled, commented = apply_bkid_labels(program, bkid_entries, SourceType, CodeUnit)
                    ported = port_ap_prm_names(program, port_prm, SourceType) if port_prm else 0
                program.save("Apply BKID globals and PRM names", monitor)
    dt = time.time() - t0
    print(f"[{proj_dir}] labeled_bkid={labeled:,} commented={commented:,} ported_ap_prm={ported:,} ({dt:.1f}s)")
    return prm_map


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bkid", required=True, help="Path to appfw-bkid-globals.json")
    ap.add_argument("--stock-dir", required=True, help="Path to stock appFw Ghidra project directory")
    ap.add_argument("--cfw-dir", default=None, help="Optional path to CFW appFw Ghidra project directory")
    ap.add_argument("--ghidra-dir", default=os.environ.get("GHIDRA_INSTALL_DIR", ""))
    args = ap.parse_args()

    if args.ghidra_dir:
        os.environ["GHIDRA_INSTALL_DIR"] = args.ghidra_dir

    with open(args.bkid, "r", encoding="utf-8") as f:
        bkid_entries = json.load(f)["entries"]

    pyghidra.start()
    prm_map = run_on_project(args.stock_dir, "Sony", "appFw.so", bkid_entries, collect_prm=True)
    print(f"Collected {len(prm_map):,} ap_prm_* names from stock appfw")
    if args.cfw_dir and os.path.isdir(args.cfw_dir):
        run_on_project(args.cfw_dir, "Sony", "appFw.so", bkid_entries, collect_prm=False, port_prm=prm_map)


if __name__ == "__main__":
    main()
