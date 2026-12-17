#!/usr/bin/env python3
"""Recover AArch64 Itanium RTTI and vtable labels from a stripped appFw.so.

This is an offline adapter around AlphaPrism's ``a6700_calls.scan_relocs``
implementation. It writes a JSON symbol inventory and a compact CSV that can
be imported into a reverse-engineering tool. No camera access or firmware
execution is performed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def demangle(name: str) -> str:
    """Use the platform C++ demangler when the RTTI string is Itanium-mangled."""
    # Sony's appFw build stores the Itanium payload without the usual ``_Z``
    # prefix. A few entries have a leading ``*`` marker, which is also part of
    # that stripped representation. Restore the prefix only for the demangler.
    candidate = name if name.startswith("_Z") else "_Z" + name.lstrip("*")
    if not candidate.startswith("_Z"):
        return name
    try:
        result = subprocess.run(
            ["c++filt", "-n", candidate], check=True, capture_output=True, text=True
        )
    except (OSError, subprocess.CalledProcessError):
        return name
    return result.stdout.strip() or name


def recover(binary: Path, image_base: int) -> dict:
    # Import lazily so --help works without the research dependencies installed.
    from tools.research import a6700_calls

    ranges = a6700_calls.exec_ranges(binary, {"image_base": hex(image_base)})
    relocs, _edges, vtables, counts = a6700_calls.scan_relocs(
        binary, ranges, image_base, []
    )
    by_slot = {row[0]: row for row in relocs}
    recovered = []
    for address_point, typeinfo_va, class_name, entry_count in vtables:
        entries = []
        for index in range(entry_count):
            slot = address_point + 8 * index
            row = by_slot.get(slot)
            if row is None:
                break
            _slot, reloc, symbol, addend, target, section = row
            entries.append(
                {
                    "index": index,
                    "slot_va": slot,
                    "target_va": target,
                    "symbol": symbol,
                    "reloc": reloc,
                    "addend": addend,
                    "section": section,
                    "target_kind": "function-or-code" if target is not None else "import",
                }
            )
        recovered.append(
            {
                "address_point": address_point,
                "typeinfo_va": typeinfo_va,
                "class_name": class_name,
                "class_demangled": demangle(class_name),
                "entries": entries,
            }
        )
    return {
        "schema": "appfw-rtti-v1",
        "binary": str(binary),
        "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "image_base": image_base,
        "method": "AlphaPrism a6700_calls.scan_relocs: AArch64 .rela.dyn + Itanium RTTI",
        "counts": counts,
        "exec_ranges": [
            {"file_offset": off, "address": va, "size": size, "section": section}
            for off, va, size, section in ranges
        ],
        "vtables": recovered,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("binary", type=Path)
    parser.add_argument("--image-base", type=lambda value: int(value, 0), default=0x100000)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.binary.is_file():
        parser.error(f"missing binary: {args.binary}")
    result = recover(args.binary, args.image_base)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "appfw-rtti.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    with (args.out / "appfw-vtables.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["address_point", "typeinfo_va", "class_name", "class_demangled", "slot_index", "slot_va", "target_va", "symbol"])
        for table in result["vtables"]:
            for entry in table["entries"]:
                writer.writerow([
                    f"0x{table['address_point']:x}", f"0x{table['typeinfo_va']:x}",
                    table["class_name"], table["class_demangled"], entry["index"],
                    f"0x{entry['slot_va']:x}",
                    f"0x{entry['target_va']:x}" if entry["target_va"] is not None else "",
                    entry["symbol"] or "",
                ])
    summary = result["counts"]
    (args.out / "README.md").write_text(
        "# appFw RTTI recovery\n\n"
        f"Input: `{args.binary}`\n\n"
        "Recovered offline from AArch64 dynamic relocations and Itanium RTTI.\n\n"
        f"- typeinfo objects: {summary['typeinfo']}\n"
        f"- vtables: {summary['vtables']}\n"
        f"- vtable entries: {summary['vtable_entries']}\n"
        f"- relocation entries: {summary['entries']}\n\n"
        "The JSON is the full inventory. The CSV contains one row per vtable slot.\n",
        encoding="utf-8",
    )
    print(json.dumps({"out": str(args.out), "counts": summary}, indent=2))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "prism-repos" / "prism-research"))
    raise SystemExit(main())
