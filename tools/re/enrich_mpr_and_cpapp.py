#!/usr/bin/env python3
"""Enrich Sony A7 IV libmpr.so (mpr / cfw015_mpr) and CPAPP-B.BIN (cpapp / cfw015_cpapp)
Ghidra projects using offline xrefs, GCC __PRETTY_FUNCTION__ signatures, __FILE__
source paths, and multi-hop exclusive caller propagation.

Run with isolated Python (`-I`) in a pyghidra environment:
  GHIDRA_INSTALL_DIR=/path/to/ghidra JAVA_HOME=/path/to/jdk \
  python -I tools/re/enrich_mpr_and_cpapp.py ...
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

DEFAULT_GHIDRA_DIR = os.environ.get("GHIDRA_INSTALL_DIR", "")
CPAPP_BASE = 0x108000

PF_RE = re.compile(
    r"^(?:virtual\s+|static\s+|const\s+)?[A-Za-z_][\w:<>,\s\*&]+\s+"
    r"[A-Za-z_~][\w:<>~=\-\+\*/\[\]\(\)&,\s]*\([^%]*\)(?:\s*const)?(?:\s*\[with .+\])?$"
)
FILE_RE = re.compile(r"^(?:/|\.\.?/|[A-Za-z0-9_\-\./]+)\.(?:cpp|cc|cxx|c|h|hpp)$")
CLS_OWNER_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]+?)__([A-Za-z_~][A-Za-z0-9_]+?)_[0-9a-f]{6,9}$")


def sanitize(name: str, max_len: int = 72) -> str:
    s = name.replace("::", "_").replace("~", "dtor_")
    s = re.sub(r"[^A-Za-z0-9_]", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if len(s) > max_len:
        s = s[:max_len].rstrip("_")
    return s or "fn"


def parse_pretty_function(sig: str) -> tuple[str | None, str | None]:
    core = re.sub(r"\s*\[with .+\]$", "", sig).strip()
    core_nc = re.sub(r"\s+const$", "", core).strip()
    if not core_nc.endswith(")"):
        return None, None
    depth = 0
    param_open = -1
    for i in range(len(core_nc) - 1, -1, -1):
        ch = core_nc[i]
        if ch == ")":
            depth += 1
        elif ch == "(":
            depth -= 1
            if depth == 0:
                param_open = i
                break
    if param_open <= 0:
        return None, None
    head = core_nc[:param_open].strip()
    d = 0
    start = len(head)
    for i in range(len(head) - 1, -1, -1):
        c = head[i]
        if c == ">":
            d += 1
        elif c == "<":
            d -= 1
        elif c in " *&" and d == 0:
            start = i + 1
            break
    else:
        start = 0
    qual = head[start:].strip()
    if not qual:
        return None, None
    d = 0
    last_sep = -1
    i = len(qual) - 1
    while i >= 1:
        c = qual[i]
        if c == ">":
            d += 1
        elif c == "<":
            d -= 1
        elif d == 0 and qual[i - 1:i + 1] == "::":
            last_sep = i - 1
            break
        i -= 1
    if last_sep != -1:
        return qual[:last_sep].strip() or None, qual[last_sep + 2:].strip() or None
    return None, qual


def shorten_path(s: str) -> str:
    for marker in ("/BuildWorkSpace/", "/userspace/", "/rtos/"):
        idx = s.find(marker)
        if idx != -1:
            return s[idx + 1:]
    return s


def extract_cpapp_refs(binary_path: Path, xref_db_path: Path) -> tuple[list[dict], list[dict]]:
    raw = binary_path.read_bytes()
    con = sqlite3.connect(f"file:{xref_db_path}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT DISTINCT target, from_va FROM xrefs").fetchall()
    finally:
        con.close()

    pf_refs: list[dict] = []
    file_refs: list[dict] = []
    cache: dict[int, tuple[str, dict] | None] = {}
    for tgt, src in rows:
        if tgt not in cache:
            off = tgt - CPAPP_BASE
            if off < 0 or off >= len(raw) - 4 or (off > 0 and raw[off - 1] != 0):
                cache[tgt] = None
            else:
                end = raw.find(b"\x00", off, min(len(raw), off + 240))
                if end - off < 5:
                    cache[tgt] = None
                else:
                    bs = raw[off:end]
                    if not all(32 <= b < 127 for b in bs):
                        cache[tgt] = None
                    else:
                        s = bs.decode("ascii").strip()
                        if "%" not in s and "::" in s and "(" in s and ")" in s and PF_RE.match(s):
                            cls_n, meth_n = parse_pretty_function(s)
                            if meth_n and not meth_n.startswith("operator"):
                                cache[tgt] = ("pf", {"sig": s, "class": cls_n, "method": meth_n})
                            else:
                                cache[tgt] = None
                        elif FILE_RE.match(s):
                            cache[tgt] = ("file", {"path": shorten_path(s)})
                        else:
                            cache[tgt] = None
        c = cache[tgt]
        if c is None:
            continue
        if c[0] == "pf":
            pf_refs.append({"from_va": hex(src), **c[1]})
        else:
            file_refs.append({"from_va": hex(src), **c[1]})
    return pf_refs, file_refs


def enrich_project(
    project_dir: Path,
    project_name: str,
    program_name: str,
    pf_refs: list[dict],
    file_refs: list[dict],
    source_files_out: Path,
    ghidra_dir: str,
) -> dict:
    os.environ.setdefault("GHIDRA_INSTALL_DIR", ghidra_dir)
    import pyghidra

    t0 = time.time()
    if not pyghidra.started():
        pyghidra.start(install_dir=ghidra_dir)

    from ghidra.program.model.listing import CodeUnit
    from ghidra.program.model.symbol import SourceType

    lock_path = project_dir / ".mcp.lock"
    lock_fd = lock_path.open("a+")
    fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX)

    stats = {
        "pretty_funcs_touched": 0,
        "pretty_renamed": 0,
        "pretty_commented": 0,
        "source_funcs_annotated": 0,
        "priv_renamed": 0,
    }
    source_files_index: dict[str, list[dict]] = defaultdict(list)

    try:
        with pyghidra.open_project(project_dir, project_name) as project:
            with pyghidra.program_context(project, "/" + program_name) as program:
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

                fn_pf: dict[int, tuple[object, dict[str, dict]]] = {}
                for r in pf_refs:
                    fn = fm.getFunctionContaining(to_addr(int(r["from_va"], 16)))
                    if fn is None or fn.isExternal():
                        continue
                    eva = fn.getEntryPoint().getOffset()
                    if eva not in fn_pf:
                        fn_pf[eva] = (fn, {})
                    fn_pf[eva][1][r["sig"]] = r
                stats["pretty_funcs_touched"] = len(fn_pf)

                fn_files: dict[int, tuple[object, set[str]]] = {}
                for r in file_refs:
                    fn = fm.getFunctionContaining(to_addr(int(r["from_va"], 16)))
                    if fn is None or fn.isExternal():
                        continue
                    eva = fn.getEntryPoint().getOffset()
                    if eva not in fn_files:
                        fn_files[eva] = (fn, set())
                    fn_files[eva][1].add(r["path"])

                with pyghidra.transaction(program, f"Enrich {program_name} with __PRETTY_FUNCTION__, __FILE__, and priv"):
                    # 1. __PRETTY_FUNCTION__
                    for eva, (fn, sig_map) in sorted(fn_pf.items()):
                        cands = list(sig_map.values())
                        cur_name = str(fn.getName())
                        if len(cands) == 1:
                            ch = cands[0]
                            cls_n = ch.get("class")
                            meth_n = ch["method"]
                            if cur_name.startswith("FUN_"):
                                new_name = (
                                    f"{sanitize(cls_n, 64)}__{sanitize(meth_n, 48)}_{eva:08x}"
                                    if cls_n
                                    else f"{sanitize(meth_n, 80)}_{eva:08x}"
                                )
                                fn.setName(new_name, SourceType.USER_DEFINED)
                                stats["pretty_renamed"] += 1
                            add_plate(fn.getEntryPoint(), f"[__PRETTY_FUNCTION__] {ch['sig']}")
                            stats["pretty_commented"] += 1
                        else:
                            for ch in cands[:4]:
                                add_plate(fn.getEntryPoint(), f"[Pretty ref] {ch['sig']}")
                            stats["pretty_commented"] += 1

                    # 2. __FILE__
                    for eva, (fn, paths) in sorted(fn_files.items()):
                        ordered = sorted(paths, key=lambda p: (0 if p.endswith((".cpp", ".cc", ".cxx", ".c")) else 1, p))
                        add_plate(fn.getEntryPoint(), f"[Source] {', '.join(ordered[:3])}")
                        stats["source_funcs_annotated"] += 1
                        fname = str(fn.getName())
                        for sp in ordered:
                            source_files_index[sp].append({"va": f"0x{eva:x}", "name": fname})

                    # 3. Exclusive caller propagation from C++ class methods (both demangled namespace & Class__method_addr)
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
                            ns = fn.getParentNamespace()
                            if ns is not None and not ns.isGlobal():
                                ns_name = str(ns.getName(True))
                                if ns_name and not ns_name.startswith(("std", "__")):
                                    fn_owner[off] = sanitize(ns_name, 64)
                                    continue
                            m = CLS_OWNER_RE.match(name)
                            if m:
                                fn_owner[off] = m.group(1)

                    callers_of: dict[int, list[int]] = {}
                    for off in unnamed_offs:
                        fn = fn_by_off[off]
                        c_offs = []
                        for r in rm.getReferencesTo(fn.getEntryPoint()):
                            if r.getReferenceType().isCall():
                                cf = fm.getFunctionContaining(r.getFromAddress())
                                if cf is not None and not cf.isExternal():
                                    coff = cf.getEntryPoint().getOffset()
                                    if coff != off:
                                        c_offs.append(coff)
                        if c_offs:
                            callers_of[off] = c_offs

                    promoted: dict[int, tuple[str, int]] = {}
                    remaining = set(callers_of.keys())
                    for hop in range(1, 7):
                        newly: dict[int, str] = {}
                        for off in list(remaining):
                            owners = set()
                            ok = True
                            for coff in callers_of[off]:
                                ow = fn_owner.get(coff)
                                if ow is None:
                                    ok = False
                                    break
                                owners.add(ow)
                                if len(owners) > 1:
                                    break
                            if ok and len(owners) == 1:
                                newly[off] = next(iter(owners))
                        if not newly:
                            break
                        for off, ow in newly.items():
                            fn_owner[off] = ow
                            promoted[off] = (ow, hop)
                            remaining.discard(off)

                    for off, (ow, hop) in sorted(promoted.items()):
                        fn = fn_by_off[off]
                        if not str(fn.getName()).startswith("FUN_"):
                            continue
                        new_name = f"{sanitize(ow, 80)}__priv_{off:08x}"
                        fn.setName(new_name, SourceType.USER_DEFINED)
                        add_plate(fn.getEntryPoint(), f"[C++ private helper] Exclusively called by {ow} (hop {hop})")
                        stats["priv_renamed"] += 1

                program.save(f"Enriched {program_name} with __PRETTY_FUNCTION__, __FILE__, and priv", monitor)
    finally:
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
        lock_fd.close()

    source_files_out.parent.mkdir(parents=True, exist_ok=True)
    source_files_out.write_text(
        json.dumps(
            {
                "schema": "source-files-v1",
                "program": program_name,
                "unique_files": len(source_files_index),
                "files": dict(sorted(source_files_index.items())),
            },
            indent=2,
        )
        + "\n"
    )
    return {"project": project_dir.name, "elapsed_s": round(time.time() - t0, 2), "stats": stats}


def main() -> None:
    repo = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
    ap = argparse.ArgumentParser()
    ap.add_argument("--ghidra-dir", default=DEFAULT_GHIDRA_DIR)
    ap.add_argument("--projects-root", type=Path, required=True, help="Directory holding mpr/ and cpapp/ Ghidra project folders")
    ap.add_argument("--analysis-dir", type=Path, default=repo / "analysis")
    ap.add_argument("--firmware-dir", type=Path, default=repo / "firmware")
    args = ap.parse_args()

    results = []

    mpr_manifest = args.analysis_dir / "mpr/mpr-pretty-and-files.json"
    if mpr_manifest.is_file() and (args.projects_root / "mpr").is_dir():
        data = json.loads(mpr_manifest.read_text())
        results.append(
            enrich_project(
                args.projects_root / "mpr",
                "Sony",
                "libmpr.so",
                data["pretty_refs"],
                data["file_refs"],
                args.analysis_dir / "mpr/mpr-source-files.json",
                args.ghidra_dir,
            )
        )

    cpapp_bin = args.firmware_dir / "CPAPP-B.BIN"
    cpapp_db = args.analysis_dir / "offline-xrefs/cpapp-xrefs.sqlite"
    if cpapp_bin.is_file() and cpapp_db.is_file() and (args.projects_root / "cpapp").is_dir():
        pf_refs, file_refs = extract_cpapp_refs(cpapp_bin, cpapp_db)
        results.append(
            enrich_project(
                args.projects_root / "cpapp",
                "SonyCP",
                "CPAPP-B.BIN",
                pf_refs,
                file_refs,
                args.analysis_dir / "cpapp/cpapp-source-files.json",
                args.ghidra_dir,
            )
        )

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
