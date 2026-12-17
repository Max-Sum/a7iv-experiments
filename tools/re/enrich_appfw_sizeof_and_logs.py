#!/usr/bin/env python3
"""Recover sizeof(Class) from operator new + ctor patterns and annotate FUN_* from unique log strings.

Updates ``appfw-cpp-index.json`` with ``sizeof`` and applies Plate comments +
minimal C++ class structs (``/CPP/<Class>``) in the local Ghidra project.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import re
import sqlite3
import struct
import time
from collections import Counter, defaultdict
from pathlib import Path

import pyghidra

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
DEFAULT_BINARY = REPO / "firmware/appFw.so"
DEFAULT_INDEX = REPO / "analysis/appfw-rtti-full/appfw-cpp-index.json"
DEFAULT_XREFS = REPO / "analysis/offline-xrefs/appfw-xrefs.sqlite"

# High-signal C++ method / assert / log string pattern
LOG_FUNC_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_~][A-Za-z0-9_]*)+$")


def safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    value = value or "anonymous"
    if len(value) > 72:
        value = value[:56].rstrip("_") + "_" + hashlib.sha1(value.encode()).hexdigest()[:10]
    return value


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cfw-root", type=Path, required=True, help="Path to sony-a7m4-custom-firmware checkout containing tools/ghidra-mcp/images.json")
    p.add_argument("--image", default="appfw")
    p.add_argument("--binary", type=Path, default=DEFAULT_BINARY)
    p.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    p.add_argument("--xrefs", type=Path, default=DEFAULT_XREFS)
    return p.parse_args()


def decode_mov_imm_x0(insns, idx: int) -> int | None:
    """Look back up to 6 instructions for MOVZ/MOVN/ORR(imm) setting x0/w0 to an immediate size."""
    val = None
    for j in range(max(0, idx - 6), idx):
        w = insns[j]
        # MOVZ W0/X0, #imm16, LSL #hw*16: (w & 0x7F80001F) == 0x52800000
        if (w & 0x7F80001F) == 0x52800000:
            hw = (w >> 21) & 3
            imm16 = (w >> 5) & 0xFFFF
            val = imm16 << (hw * 16)
        # MOVK W0/X0, #imm16, LSL #hw*16: (w & 0x7F80001F) == 0x72800000
        elif (w & 0x7F80001F) == 0x72800000 and val is not None:
            hw = (w >> 21) & 3
            imm16 = (w >> 5) & 0xFFFF
            val = (val & ~(0xFFFF << (hw * 16))) | (imm16 << (hw * 16))
        # BL clobbers x0
        elif (w & 0xFC000000) == 0x94000000:
            val = None
    if val is not None and 8 <= val <= 0x100000 and (val % 8 == 0 or val < 32):
        return val
    return None


def find_alloc_plt_addrs(binary: Path) -> set[int]:
    """Resolve _Znwm / malloc PLT stub VAs directly from .plt + .rela.plt."""
    data = binary.read_bytes()
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shstr_off = struct.unpack_from("<Q", data, e_shoff + e_shstrndx * e_shentsize + 24)[0]
    secs = {}
    for i in range(e_shnum):
        sh_name, _t, _f, sh_addr, sh_off, sh_sz, _l, _in, _al, sh_es = struct.unpack_from(
            "<IIQQQQIIQQ", data, e_shoff + i * e_shentsize
        )
        name = data[shstr_off + sh_name:data.find(b"\x00", shstr_off + sh_name)].decode("utf-8", "replace")
        secs[name] = (sh_addr, sh_off, sh_sz, sh_es)
    if ".plt" not in secs or ".rela.plt" not in secs:
        return set()
    _, ds_off, ds_sz, ds_es = secs[".dynsym"]
    _, str_off, _, _ = secs[".dynstr"]
    dynsym = []
    for i in range(ds_sz // ds_es):
        st_name = struct.unpack_from("<I", data, ds_off + i * ds_es)[0]
        dynsym.append(data[str_off + st_name:data.find(b"\x00", str_off + st_name)].decode("utf-8", "replace"))
    plt_va = secs[".plt"][0]
    _, rp_off, rp_sz, rp_es = secs[".rela.plt"]
    addrs = set()
    for idx in range(rp_sz // rp_es):
        _r_off, r_info, _ = struct.unpack_from("<QQq", data, rp_off + idx * rp_es)
        sym = dynsym[r_info >> 32]
        if sym in ("_Znwm", "malloc"):
            addrs.add(plt_va + 32 + idx * 16)
    return addrs


def scan_sizeof_from_new_ctor(binary: Path, ctor_to_class: dict[int, str], new_plt_addrs: set[int]) -> dict[str, int]:
    """Scan .text for `mov x0, #N; bl _Znwm; ...; bl Class__ctor` to infer sizeof(Class)."""
    if not new_plt_addrs or not ctor_to_class:
        return {}
    data = binary.read_bytes()
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shstr_off = struct.unpack_from("<Q", data, e_shoff + e_shstrndx * e_shentsize + 24)[0]
    text_va = text_off = text_sz = 0
    for i in range(e_shnum):
        sh_name, _t, _f, sh_addr, sh_offset, sh_size, *_ = struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize)
        name = data[shstr_off + sh_name:data.find(b"\x00", shstr_off + sh_name)].decode("utf-8", "replace")
        if name == ".text":
            text_va, text_off, text_sz = sh_addr, sh_offset, sh_size
            break

    insns = struct.unpack_from(f"<{text_sz // 4}I", data, text_off)
    votes: dict[str, Counter] = defaultdict(Counter)
    n = len(insns)
    for i, w in enumerate(insns):
        # BL imm26: (w & 0xFC000000) == 0x94000000
        if (w & 0xFC000000) != 0x94000000:
            continue
        imm26 = w & 0x03FFFFFF
        if imm26 & (1 << 25):
            imm26 -= (1 << 26)
        target = text_va + i * 4 + (imm26 << 2)
        if target not in new_plt_addrs:
            continue
        sz = decode_mov_imm_x0(insns, i)
        if sz is None:
            continue
        # Look ahead up to 10 instructions for BL to a known ctor
        for k in range(i + 1, min(n, i + 11)):
            w2 = insns[k]
            if (w2 & 0xFC000000) == 0x94000000:
                imm2 = w2 & 0x03FFFFFF
                if imm2 & (1 << 25):
                    imm2 -= (1 << 26)
                t2 = text_va + k * 4 + (imm2 << 2)
                cname = ctor_to_class.get(t2)
                if cname is not None:
                    votes[cname][sz] += 1
                break
    return {cname: cnt.most_common(1)[0][0] for cname, cnt in votes.items()}


def scan_unique_log_strings(binary: Path, xrefs_db: Path) -> dict[int, str]:
    """Find C++ `Class::method` strings in .rodata that have a single adrp_add site."""
    if not xrefs_db.is_file():
        return {}
    data = binary.read_bytes()
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shstr_off = struct.unpack_from("<Q", data, e_shoff + e_shstrndx * e_shentsize + 24)[0]
    ro_va = ro_off = ro_sz = 0
    for i in range(e_shnum):
        sh_name, _t, _f, sh_addr, sh_offset, sh_size, *_ = struct.unpack_from("<IIQQQQIIQQ", data, e_shoff + i * e_shentsize)
        name = data[shstr_off + sh_name:data.find(b"\x00", shstr_off + sh_name)].decode("utf-8", "replace")
        if name == ".rodata":
            ro_va, ro_off, ro_sz = sh_addr, sh_offset, sh_size
            break
    if not ro_sz:
        return {}

    ro = data[ro_off:ro_off + ro_sz]
    # Find candidate `Class::method` null-terminated strings
    cand_vas: dict[int, str] = {}
    pos = 0
    while pos < len(ro):
        end = ro.find(b"\x00", pos)
        if end < 0:
            break
        if 6 <= end - pos <= 96:
            seg = ro[pos:end]
            if b"::" in seg and all(32 <= b < 127 for b in seg):
                s = seg.decode("ascii")
                if LOG_FUNC_RE.match(s) and not s.startswith(("std::", "__")):
                    cand_vas[ro_va + pos] = s
        pos = end + 1

    if not cand_vas:
        return {}

    conn = sqlite3.connect(str(xrefs_db))
    site_to_label: dict[int, str] = {}
    for sva, label in cand_vas.items():
        rows = conn.execute("SELECT from_va FROM xrefs WHERE target = ? AND kind = 'adrp_add' LIMIT 3", (sva,)).fetchall()
        if len(rows) == 1:
            site_to_label[rows[0][0]] = label
    conn.close()
    return site_to_label


def main():
    args = parse_args()
    t0 = time.time()
    images = json.loads((args.cfw_root / "tools/ghidra-mcp/images.json").read_text(encoding="utf-8"))
    spec = images[args.image]
    install_dir = args.cfw_root / "local/ghidra/ghidra_12.2_PUBLIC"
    project_dir = args.cfw_root / "local" / args.image

    idx = json.loads(args.index.read_text(encoding="utf-8"))
    ctor_to_class: dict[int, str] = {}
    for c in idx["classes"]:
        for ca in c.get("ctors", ()):
            ctor_to_class[int(ca, 16)] = c["name"]

    log_sites = scan_unique_log_strings(args.binary, args.xrefs)

    lock_path = project_dir / ".mcp.lock"
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not pyghidra.started():
            pyghidra.start(install_dir=install_dir)

        from ghidra.program.model.data import CategoryPath, PointerDataType, StructureDataType
        from ghidra.program.model.symbol import SourceType

        with pyghidra.open_project(project_dir, spec["project"]) as project:
            with pyghidra.program_context(project, "/" + spec["file"]) as p:
                if str(p.getExecutableSHA256()).lower() != spec["sha256"]:
                    raise RuntimeError("SHA256 mismatch")

                space = p.getAddressFactory().getDefaultAddressSpace()
                fm = p.getFunctionManager()
                st = p.getSymbolTable()
                dtm = p.getDataTypeManager()
                monitor = pyghidra.task_monitor()

                # Locate _Znwm / malloc PLT stub addresses from ELF .rela.plt
                new_plt_addrs = find_alloc_plt_addrs(args.binary)

                sizeof_map = scan_sizeof_from_new_ctor(args.binary, ctor_to_class, new_plt_addrs)

                stats = {
                    "new_plt_addrs": len(new_plt_addrs),
                    "sizeof_recovered": len(sizeof_map),
                    "structs_created": 0,
                    "log_sites_found": len(log_sites),
                    "log_fn_renamed": 0,
                    "log_fn_commented": 0,
                }

                with pyghidra.transaction(p, "Add C++ sizeof structs and unique log method names"):
                    # 1. Create /CPP/<Class> structs for classes with known sizeof
                    cat = CategoryPath("/CPP")
                    vptr_type = PointerDataType(dtm)
                    for cname, sz in sorted(sizeof_map.items()):
                        sname = safe_name(cname)
                        if dtm.getDataType(cat, sname) is not None:
                            continue
                        sdt = StructureDataType(cat, sname, sz)
                        sdt.replaceAtOffset(0, vptr_type, 8, "vptr", f"vtable pointer for {cname}")
                        dtm.addDataType(sdt, None)
                        stats["structs_created"] += 1

                    # 2. Annotate/name FUN_* functions referencing unique Class::method log strings
                    fn_logs: dict[int, set[str]] = defaultdict(set)
                    for site_va, label in log_sites.items():
                        saddr = space.getAddress(f"{site_va:x}")
                        if saddr is None:
                            continue
                        fn = fm.getFunctionContaining(saddr)
                        if fn is not None:
                            fn_logs[fn.getEntryPoint().getOffset()].add(label)

                    for fn_off, labels in sorted(fn_logs.items()):
                        if len(labels) != 1:
                            continue
                        label_str = next(iter(labels))
                        fn = fm.getFunctionAt(space.getAddress(f"{fn_off:x}"))
                        if fn is None:
                            continue
                        cur = str(fn.getName())
                        if fn.getSymbol().getSource() == SourceType.DEFAULT or cur.startswith("FUN_"):
                            new_name = f"log_{safe_name(label_str)}_{fn_off:08x}"
                            fn.setName(new_name, SourceType.USER_DEFINED)
                            stats["log_fn_renamed"] += 1
                        old_c = str(fn.getComment()).strip() if fn.getComment() else ""
                        note = f"Log/assert string hint: {label_str}"
                        if note not in old_c:
                            fn.setComment(f"{old_c}\n{note}" if old_c else note)
                            stats["log_fn_commented"] += 1

                p.save("Add C++ sizeof structs and unique log method names", monitor)

    # Persist sizeof into appfw-cpp-index.json
    for c in idx["classes"]:
        sz = sizeof_map.get(c["name"])
        if sz is not None:
            c["sizeof"] = sz
    idx["counts"]["sizeof_recovered"] = len(sizeof_map)
    args.index.write_text(json.dumps(idx, separators=(",", ":")), encoding="utf-8")

    print(f"Done in {time.time() - t0:.1f}s: {json.dumps(stats)}")


if __name__ == "__main__":
    main()
