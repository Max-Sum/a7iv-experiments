#!/usr/bin/env python3
"""Auto-name Sony appFw.so UI/Model binding table functions (15,255 entries x 6 slots)
and backing PRM global variables / get_ptr functions by linking .data.rel.ro's
largest 6-slot binding table to Ghidra's existing ap_prm_* parameter functions.

Run with isolated Python (`-I`) in a pyghidra environment:
  GHIDRA_INSTALL_DIR=/path/to/ghidra JAVA_HOME=/path/to/jdk \
  python -I tools/re/apply_appfw_uibind_and_prm.py ...
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import struct
import time
from collections import defaultdict
from pathlib import Path

DEFAULT_GHIDRA_DIR = os.environ.get("GHIDRA_INSTALL_DIR", "")

SLOT_ROLES = {
    0: "snapshot",
    1: "restore",
    2: "get_ptr_thunk",
    3: "sizeof",
    4: "set_and_notify",
    5: "link",
}


def sanitize(name: str, max_len: int = 68) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", name)
    s = re.sub(r"_+", "_", s).strip("_")
    if len(s) > max_len:
        s = s[:max_len].rstrip("_")
    return s or "prm"


def extract_param_name(fn_name: str) -> str:
    s = fn_name.removeprefix("ap_prm_")
    for pref in ("write_", "read_", "get_", "set_", "init_", "reset_", "notify_", "check_", "update_"):
        if s.startswith(pref):
            s = s[len(pref):]
            break
    for suf in (
        "_restore_value", "_set_value", "_get_value", "_value",
        "_current", "_default", "_valid", "_enable", "_status",
    ):
        if s.endswith(suf):
            s = s[:-len(suf)]
            break
    return sanitize(s, 64)


def parse_elf_sections(data: bytes) -> dict[str, tuple[int, int, int, int]]:
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shstr_off = struct.unpack_from("<Q", data, e_shoff + e_shstrndx * e_shentsize + 24)[0]
    secs = {}
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, _, _, sh_addr, sh_offset, sh_size, _, _, _, sh_entsize = struct.unpack_from("<IIQQQQIIQQ", data, off)
        name = data[shstr_off + sh_name:data.find(b"\x00", shstr_off + sh_name)].decode("utf-8", "replace")
        secs[name] = (sh_addr, sh_offset, sh_size, sh_entsize)
    return secs


def eval_get_ptr(tb: bytes, t0: int, va: int) -> int | None:
    """Evaluate a simple AArch64 `return &global;` function (ADRP + ADD (+ ADD) + RET)."""
    off = va - t0
    if off < 0 or off + 24 > len(tb):
        return None
    x0: int | None = None
    for k in range(6):
        w = struct.unpack_from("<I", tb, off + k * 4)[0]
        pc = va + k * 4
        if w == 0xD65F03C0:  # RET
            return x0
        elif (w & 0x9F00001F) == 0x90000000:  # ADRP X0
            imm = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3)
            if imm & 0x100000:
                imm -= 0x200000
            x0 = (pc & ~0xFFF) + (imm << 12)
        elif (w & 0xFFC003FF) == 0x91000000 and x0 is not None:  # ADD X0, X0, #imm12
            x0 += (w >> 10) & 0xFFF
        elif (w & 0xFFC003FF) == 0x91400000 and x0 is not None:  # ADD X0, X0, #imm12, LSL #12
            x0 += ((w >> 10) & 0xFFF) << 12
        else:
            return None
    return None


def eval_const_ret(tb: bytes, t0: int, va: int) -> int | None:
    """Evaluate `MOV W0/X0, #imm16; RET` -> imm16."""
    off = va - t0
    if off < 0 or off + 8 > len(tb):
        return None
    w0, w1 = struct.unpack_from("<2I", tb, off)
    if w1 != 0xD65F03C0:
        return None
    if (w0 & 0xFFE0001F) in (0x52800000, 0xD2800000):  # MOVZ W0/X0, #imm16
        return (w0 >> 5) & 0xFFFF
    return None


def find_largest_uibind_table(drr_rel: dict[int, int], t0: int, t1: int) -> tuple[int, int]:
    fn_offs = sorted(off for off, tgt in drr_rel.items() if t0 <= tgt < t1)
    best_start, best_len = 0, 0
    cur_start = prev = fn_offs[0]
    cur_len = 1
    for o in fn_offs[1:]:
        if o == prev + 8:
            cur_len += 1
        else:
            if cur_len > best_len:
                best_start, best_len = cur_start, cur_len
            cur_start = o
            cur_len = 1
        prev = o
    if cur_len > best_len:
        best_start, best_len = cur_start, cur_len
    return best_start, best_len


def process_project(
    binary_path: Path,
    project_dir: Path,
    project_name: str,
    program_name: str,
    ghidra_dir: str,
    fallback_global_to_prm: dict[int, str] | None = None,
) -> tuple[dict, dict[int, str]]:
    t_start = time.time()
    data = binary_path.read_bytes()
    secs = parse_elf_sections(data)
    t0, toff, tsz, _ = secs[".text"]
    t1 = t0 + tsz
    tb = data[toff:toff + tsz]
    d0, _, dsz, _ = secs[".data.rel.ro"]
    _, roff, rsz, res = secs[".rela.dyn"]

    drr_rel: dict[int, int] = {}
    for o in range(roff, roff + rsz, res):
        r_offset, r_info, r_addend = struct.unpack_from("<QQq", data, o)
        if (r_info & 0xFFFFFFFF) == 1027 and d0 <= r_offset < d0 + dsz:
            drr_rel[r_offset] = r_addend

    tbl_base, tbl_slots = find_largest_uibind_table(drr_rel, t0, t1)
    n_entries = tbl_slots // 6

    os.environ.setdefault("GHIDRA_INSTALL_DIR", ghidra_dir)
    import pyghidra

    if not pyghidra.started():
        pyghidra.start(install_dir=ghidra_dir)

    from ghidra.program.model.symbol import SourceType

    lock_path = project_dir / ".mcp.lock"
    lock_fd = lock_path.open("a+")
    fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX)

    stats = {
        "table_va": hex(tbl_base),
        "table_entries": n_entries,
        "ap_prm_funcs": 0,
        "global_prm_mapped": 0,
        "entries_matched": 0,
        "get_ptr_renamed": 0,
        "slot_funcs_renamed": 0,
        "slot_size_renamed": 0,
        "globals_labeled": 0,
    }

    try:
        with pyghidra.open_project(project_dir, project_name) as project:
            with pyghidra.program_context(project, "/" + program_name) as program:
                monitor = pyghidra.task_monitor()
                fm = program.getFunctionManager()
                st = program.getSymbolTable()
                af = program.getAddressFactory().getDefaultAddressSpace()

                def to_addr(va: int):
                    return af.getAddress(va)

                # 1. Collect all ap_prm_* functions from Ghidra
                prm_funcs: list[tuple[int, str]] = []
                for fn in fm.getFunctions(True):
                    if fn.isExternal():
                        continue
                    name = str(fn.getName())
                    if name.startswith("ap_prm_"):
                        prm_funcs.append((fn.getEntryPoint().getOffset(), name))
                stats["ap_prm_funcs"] = len(prm_funcs)

                # 2. Decode global VAs accessed by ap_prm_* functions
                global_to_prm: dict[int, str] = {}
                for va, fname in prm_funcs:
                    off = va - t0
                    if off < 0 or off + 32 > len(tb):
                        continue
                    pname = extract_param_name(fname)
                    adrp: dict[int, int] = {}
                    for k in range(10):
                        w = struct.unpack_from("<I", tb, off + k * 4)[0]
                        pc = va + k * 4
                        if w == 0xD65F03C0:
                            break
                        if (w & 0x9F000000) == 0x90000000:
                            rd = w & 31
                            imm = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3)
                            if imm & 0x100000:
                                imm -= 0x200000
                            adrp[rd] = (pc & ~0xFFF) + (imm << 12)
                        elif (w & 0xFFC00000) == 0x91000000:
                            rd = w & 31
                            rn = (w >> 5) & 31
                            if rn in adrp:
                                g = adrp[rn] + ((w >> 10) & 0xFFF)
                                global_to_prm.setdefault(g, pname)
                                adrp[rd] = g
                        elif (w & 0x3B000000) == 0x39000000:
                            rn = (w >> 5) & 31
                            if rn in adrp:
                                size = (w >> 30) & 3
                                g = adrp[rn] + (((w >> 10) & 0xFFF) << size)
                                global_to_prm.setdefault(g, pname)
                if not global_to_prm and fallback_global_to_prm:
                    global_to_prm = dict(fallback_global_to_prm)
                stats["global_prm_mapped"] = len(global_to_prm)

                # 3. Link UI-binding table entries -> param name -> collect votes per function VA
                fn_votes: dict[int, list[tuple[str, int]]] = defaultdict(list)  # fn_va -> [(pname, slot)]
                getptr_votes: dict[int, set[str]] = defaultdict(set)  # callee_va -> {pname}

                for i in range(n_entries):
                    s0 = drr_rel.get(tbl_base + i * 0x30)
                    if not s0:
                        continue
                    off = s0 - t0
                    if off < 0 or off + 16 > len(tb):
                        continue
                    w2 = struct.unpack_from("<I", tb, off + 8)[0]
                    if (w2 & 0xFC000000) != 0x94000000:
                        continue
                    imm = w2 & 0x03FFFFFF
                    if imm & 0x02000000:
                        imm -= 0x04000000
                    callee = s0 + 8 + (imm << 2)
                    gva = eval_get_ptr(tb, t0, callee)
                    if gva is None:
                        continue
                    pname = global_to_prm.get(gva)
                    if not pname:
                        for delta in (-8, 8, -16, 16, -4, 4, -24, 24):
                            if (gva + delta) in global_to_prm:
                                pname = global_to_prm[gva + delta]
                                break
                    if not pname:
                        continue
                    stats["entries_matched"] += 1
                    getptr_votes[callee].add(pname)
                    for s in range(6):
                        fv = drr_rel.get(tbl_base + i * 0x30 + s * 8)
                        if fv:
                            fn_votes[fv].append((pname, s))

                # 4. Apply renames & global labels in one transaction
                with pyghidra.transaction(program, "Auto-name UI-binding table functions and PRM globals"):
                    # 4a. Label the table itself
                    taddr = to_addr(tbl_base)
                    prim = st.getPrimarySymbol(taddr)
                    if prim is None or prim.getSource() != SourceType.USER_DEFINED:
                        st.createLabel(taddr, f"g_uibind_table_{tbl_base:08x}", SourceType.USER_DEFINED)

                    # 4b. Rename get_ptr functions
                    for cva, pnames in sorted(getptr_votes.items()):
                        if len(pnames) != 1:
                            continue
                        fn = fm.getFunctionAt(to_addr(cva))
                        if fn is None or not str(fn.getName()).startswith("FUN_"):
                            continue
                        pname = next(iter(pnames))
                        fn.setName(f"prm_{pname}__get_ptr_{cva:08x}", SourceType.USER_DEFINED)
                        stats["get_ptr_renamed"] += 1

                    # 4c. Rename UI-binding table slot functions
                    for fva, votes in sorted(fn_votes.items()):
                        fn = fm.getFunctionAt(to_addr(fva))
                        if fn is None or not str(fn.getName()).startswith("FUN_"):
                            continue
                        pnames = {p for p, _ in votes}
                        slots = {s for _, s in votes}
                        if slots == {3}:
                            sz = eval_const_ret(tb, t0, fva)
                            if sz is not None:
                                fn.setName(f"uibind_size_{sz}_{fva:08x}", SourceType.USER_DEFINED)
                                stats["slot_size_renamed"] += 1
                                continue
                        if len(pnames) == 1:
                            pname = next(iter(pnames))
                            role = SLOT_ROLES[next(iter(slots))] if len(slots) == 1 else "slot"
                            fn.setName(f"uibind_{pname}__{role}_{fva:08x}", SourceType.USER_DEFINED)
                            stats["slot_funcs_renamed"] += 1
                        elif len(slots) == 1:
                            role = SLOT_ROLES[next(iter(slots))]
                            fn.setName(f"uibind_shared_{role}_{fva:08x}", SourceType.USER_DEFINED)
                            stats["slot_funcs_renamed"] += 1

                    # 4d. Label global PRM addresses in .bss/.data (only if no USER_DEFINED symbol exists)
                    for gva, pname in sorted(global_to_prm.items()):
                        addr = to_addr(gva)
                        prim = st.getPrimarySymbol(addr)
                        if prim is None or prim.getSource() != SourceType.USER_DEFINED:
                            st.createLabel(addr, f"g_prm_{pname}_{gva:08x}", SourceType.USER_DEFINED)
                            stats["globals_labeled"] += 1

                program.save("Auto-named UI-binding table functions and PRM globals", monitor)
    finally:
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
        lock_fd.close()

    return {"project": project_dir.name, "elapsed_s": round(time.time() - t_start, 2), "stats": stats}, global_to_prm


def main() -> None:
    repo = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
    ap = argparse.ArgumentParser()
    ap.add_argument("--ghidra-dir", default=DEFAULT_GHIDRA_DIR)
    ap.add_argument("--binary", type=Path, default=repo / "firmware/appFw.so")
    ap.add_argument("--stock-dir", type=Path, required=True, help="Path to stock appFw Ghidra project directory")
    ap.add_argument("--cfw-binary", type=Path, default=None, help="Optional CFW appFw.so binary")
    ap.add_argument("--cfw-dir", type=Path, default=None, help="Optional CFW appFw Ghidra project directory")
    args = ap.parse_args()

    results = []
    stock_res, stock_g2p = process_project(
        args.binary, args.stock_dir, "Sony", "appFw.so", args.ghidra_dir
    )
    results.append(stock_res)
    if args.cfw_binary and args.cfw_dir and args.cfw_dir.is_dir():
        cfw_res, _ = process_project(
            args.cfw_binary,
            args.cfw_dir,
            "Sony",
            "appFw.so",
            args.ghidra_dir,
            fallback_global_to_prm=stock_g2p,
        )
        results.append(cfw_res)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
