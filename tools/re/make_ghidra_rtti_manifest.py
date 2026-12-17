#!/usr/bin/env python3
"""Create a Ghidra batch-label manifest from the recovered appFw RTTI JSON."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path


def safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    value = value or "anonymous"
    if len(value) > 72:
        value = value[:56].rstrip("_") + "_" + hashlib.sha1(value.encode()).hexdigest()[:10]
    return value


def build(source: Path, destination: Path, image_base: int = 0x100000) -> dict[str, int]:
    data = json.loads(source.read_text(encoding="utf-8"))
    relations: dict[int, list[tuple[str, int]]] = {}
    functions: dict[int, tuple[str, str]] = {}
    tables: dict[int, tuple[str, str]] = {}
    slots: dict[int, tuple[str, str]] = {}
    for table in data["vtables"]:
        class_name = table["class_demangled"]
        class_token = safe_name(class_name)
        table_address = table["address_point"] - image_base
        tables[table_address] = (
            f"vtable_{class_token}_{table_address:08x}",
            f"RTTI vtable {class_name}, typeinfo 0x{table['typeinfo_va'] - image_base:x}",
        )
        for entry in table["entries"]:
            index = entry["index"]
            slot_address = table_address + index * 8
            target = entry.get("target_va")
            if target is None:
                slots[slot_address] = (
                    f"vtable_{class_token}__slot_{index:02d}",
                    f"RTTI {class_name} slot {index}, unresolved import",
                )
                continue
            target -= image_base
            if target < 0:
                continue
            relations.setdefault(target, []).append((class_name, index))
            slots[slot_address] = (
                f"vtable_{class_token}__slot_{index:02d}",
                f"RTTI {class_name} slot {index} -> function 0x{target:x}",
            )

    for target, target_relations in relations.items():
        unique_relations = sorted(set(target_relations))
        if len(unique_relations) == 1:
            class_name, index = unique_relations[0]
            name = f"{safe_name(class_name)}__vslot_{index:02d}__impl_{target:08x}"
        else:
            name = f"rtti_shared_{target:08x}"
        relation_text = "; ".join(
            f"{class_name}[slot {index}]" for class_name, index in unique_relations
        )
        functions[target] = (
            name,
            f"RTTI implementation target 0x{target:x}; used by {relation_text}",
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["kind", "address", "name", "comment"])
        for address, (name, comment) in sorted(functions.items()):
            writer.writerow(["FUNCTION", f"0x{address:x}", name, comment])
        for address, (name, comment) in sorted(tables.items()):
            writer.writerow(["VTABLE", f"0x{address:x}", name, comment])
        for address, (name, comment) in sorted(slots.items()):
            writer.writerow(["SLOT", f"0x{address:x}", name, comment])
    return {"functions": len(functions), "vtables": len(tables), "slots": len(slots)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--image-base", type=lambda value: int(value, 0), default=0x100000)
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.destination, args.image_base), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
