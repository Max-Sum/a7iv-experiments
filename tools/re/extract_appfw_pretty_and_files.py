#!/usr/bin/env python3
"""Extract GCC __PRETTY_FUNCTION__ C++ signatures and __FILE__ source paths
referenced via ADRP+ADD into .rodata from appFw.so + offline xref SQLite DB.

Produces a JSON manifest consumed by apply_appfw_pretty_and_files.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from elftools.elf.elffile import ELFFile

PF_RE = re.compile(
    r"^(?:virtual\s+|static\s+|const\s+)?[A-Za-z_][\w:<>,\s\*&]+\s+"
    r"[A-Za-z_~][\w:<>~=\-\+\*/\[\]\(\)&,\s]*\([^%]*\)(?:\s*const)?(?:\s*\[with .+\])?$"
)
FILE_RE = re.compile(r"^(?:/|[A-Za-z0-9_\-\./]+)\.(?:cpp|cc|cxx|c|h|hpp)$")


def parse_pretty_function(sig: str) -> tuple[str | None, str | None, bool]:
    """Parse a GCC __PRETTY_FUNCTION__ string into (class_name, method_name, is_virtual).

    Examples:
      'virtual void model::sequence_flicker_scan::run()'
        -> ('model::sequence_flicker_scan', 'run', True)
      'bool scr0132_0008_controller::process_EVENT_INPUT_TACT_ENTER_ON(const ds_event&)'
        -> ('scr0132_0008_controller', 'process_EVENT_INPUT_TACT_ENTER_ON', False)
      'void menu::menu_item_id_always_connected_wrapper(model::value_id_t)'
        -> ('menu', 'menu_item_id_always_connected_wrapper', False)
      'view_battery::param_t* view_battery::accessor::operator->()'
        -> ('view_battery::accessor', 'operator->', False)
    """
    is_virt = sig.startswith("virtual ")
    # Strip trailing [with ...]
    core = re.sub(r"\s*\[with .+\]$", "", sig).strip()
    # Find the parameter list '(' matching the final ')' (excluding 'operator()')
    # Strip trailing 'const'
    core_nc = re.sub(r"\s+const$", "", core).strip()
    if not core_nc.endswith(")"):
        return None, None, is_virt

    # Walk backwards to find matching '(' of the parameter list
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
        return None, None, is_virt

    head = core_nc[:param_open].strip()
    # Extract qualified function name from end of head (handles template return types with spaces)
    # Walk backwards from end of head, respecting <...> nesting, stopping at space outside <...>
    # Special case: 'operator...' may contain spaces like 'operator new' or 'operator bool'
    op_idx = head.rfind("operator")
    if op_idx != -1 and (op_idx == 0 or head[op_idx - 1] in ": "):
        # Check if '::operator'
        qual_end = op_idx
        if qual_end >= 2 and head[qual_end - 2:qual_end] == "::":
            method_name = head[op_idx:].strip()
            prefix = head[:qual_end - 2].strip()
            # Walk back over qualified class name
            d = 0
            start = len(prefix)
            for i in range(len(prefix) - 1, -1, -1):
                c = prefix[i]
                if c == ">":
                    d += 1
                elif c == "<":
                    d -= 1
                elif c in " *&" and d == 0:
                    start = i + 1
                    break
            else:
                start = 0
            cls_name = prefix[start:].strip() or None
            return cls_name, method_name, is_virt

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

    qual_name = head[start:].strip()
    if not qual_name:
        return None, None, is_virt

    # Split qual_name on last '::' outside <...>
    d = 0
    last_sep = -1
    i = len(qual_name) - 1
    while i >= 1:
        c = qual_name[i]
        if c == ">":
            d += 1
        elif c == "<":
            d -= 1
        elif d == 0 and qual_name[i - 1:i + 1] == "::":
            last_sep = i - 1
            break
        i -= 1

    if last_sep != -1:
        cls_name = qual_name[:last_sep].strip()
        method_name = qual_name[last_sep + 2:].strip()
        return cls_name or None, method_name or None, is_virt
    return None, qual_name, is_virt


def extract(binary_path: Path, xref_db_path: Path, out_path: Path) -> dict:
    raw_bytes = binary_path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    with binary_path.open("rb") as f:
        elf = ELFFile(f)
        ro = elf.get_section_by_name(".rodata")
        r0, r1 = ro["sh_addr"], ro["sh_addr"] + ro["sh_size"]
        rb = ro.data()

    con = sqlite3.connect(f"file:{xref_db_path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT DISTINCT target, from_va FROM xrefs WHERE kind = 'adrp_add' AND target BETWEEN ? AND ?",
            (r0, r1),
        ).fetchall()
    finally:
        con.close()

    pf_refs: list[dict] = []
    file_refs: list[dict] = []
    str_cache: dict[int, tuple[str, dict] | None] = {}

    for tgt, src in rows:
        if tgt not in str_cache:
            off = tgt - r0
            end = rb.find(b"\x00", off, min(len(rb), off + 320))
            if end - off < 5:
                str_cache[tgt] = None
            else:
                raw = rb[off:end]
                if not all(32 <= b < 127 for b in raw):
                    str_cache[tgt] = None
                else:
                    s = raw.decode("ascii")
                    if "%" not in s and PF_RE.match(s):
                        cls_name, method_name, is_virt = parse_pretty_function(s)
                        if method_name:
                            str_cache[tgt] = ("pf", {
                                "sig": s,
                                "class": cls_name,
                                "method": method_name,
                                "is_virtual": is_virt,
                                "str_va": hex(tgt),
                            })
                        else:
                            str_cache[tgt] = None
                    elif FILE_RE.match(s):
                        # Shorten Sony build-machine prefix if present
                        short = s
                        for marker in ("/BuildWorkSpace/", "/userspace/", "/appFw/"):
                            idx = short.find(marker)
                            if idx != -1:
                                short = short[idx + 1:]
                                break
                        str_cache[tgt] = ("file", {"path": short, "raw_path": s, "str_va": hex(tgt)})
                    else:
                        str_cache[tgt] = None

        cached = str_cache[tgt]
        if cached is None:
            continue
        kind, meta = cached
        if kind == "pf":
            pf_refs.append({"from_va": hex(src), **meta})
        else:
            file_refs.append({"from_va": hex(src), **meta})

    result = {
        "schema": "appfw-pretty-and-files-v1",
        "sha256": sha256,
        "counts": {
            "pretty_refs": len(pf_refs),
            "unique_pretty_sigs": len({r["sig"] for r in pf_refs}),
            "file_refs": len(file_refs),
            "unique_files": len({r["path"] for r in file_refs}),
        },
        "pretty_refs": pf_refs,
        "file_refs": file_refs,
    }
    out_path.write_text(json.dumps(result, indent=2) + "\n")
    return result["counts"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--xref-db", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    counts = extract(args.binary, args.xref_db, args.out)
    print(json.dumps({"binary": str(args.binary), "counts": counts}, indent=2))


if __name__ == "__main__":
    main()
