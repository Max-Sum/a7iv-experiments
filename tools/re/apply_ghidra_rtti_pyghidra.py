#!/usr/bin/env python3
"""Batch-apply appFw RTTI labels/comments directly into the local Ghidra project via pyghidra.

Uses the same project path, Ghidra installation, and .mcp.lock as
sony-a7m4-custom-firmware/tools/ghidra-mcp/server.py so it is safe alongside MCP.
"""
import argparse
import csv
import fcntl
import json
import re
import sys
import time
from pathlib import Path

import pyghidra

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
DEFAULT_MANIFEST = REPO / "analysis/appfw-rtti-full/ghidra-rtti.tsv"

RTTI_MANAGED_RE = re.compile(r"^(?:FUN_[0-9a-fA-F]+|rtti_fn_[0-9a-fA-F]+|rtti_shared_[0-9a-fA-F]+|.+__vslot_\d+__impl_[0-9a-fA-F]+)$")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cfw-root", type=Path, required=True, help="Path to sony-a7m4-custom-firmware checkout containing tools/ghidra-mcp/images.json")
    parser.add_argument("--image", default="appfw")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--overwrite-manual", action="store_true", help="Also overwrite non-default manually named functions")
    return parser.parse_args()


def load_manifest(path: Path):
    rows = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            rows.append((row["kind"], int(row["address"], 16), row["name"], row["comment"]))
    return rows


def main():
    args = parse_args()
    images = json.loads((args.cfw_root / "tools/ghidra-mcp/images.json").read_text(encoding="utf-8"))
    if args.image not in images:
        raise SystemExit(f"Unknown image selector: {args.image}")
    spec = images[args.image]
    install_dir = args.cfw_root / "local/ghidra/ghidra_12.2_PUBLIC"
    project_dir = args.cfw_root / "local" / args.image

    t0 = time.time()
    rows = load_manifest(args.manifest)
    print(f"Loaded {len(rows)} manifest rows from {args.manifest} in {time.time() - t0:.2f}s", flush=True)

    lock_path = project_dir / ".mcp.lock"
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not pyghidra.started():
            print(f"Starting pyghidra from {install_dir} ...", flush=True)
            pyghidra.start(install_dir=install_dir)

        from ghidra.app.cmd.function import CreateFunctionCmd
        from ghidra.program.model.listing import CommentType
        from ghidra.program.model.symbol import SourceType

        with pyghidra.open_project(project_dir, spec["project"]) as project:
            with pyghidra.program_context(project, "/" + spec["file"]) as p:
                actual_sha = str(p.getExecutableSHA256()).lower()
                if actual_sha != spec["sha256"]:
                    raise RuntimeError(f"SHA256 mismatch: {actual_sha} != {spec['sha256']}")

                addr_space = p.getAddressFactory().getDefaultAddressSpace()
                mem = p.getMemory()
                fm = p.getFunctionManager()
                st = p.getSymbolTable()
                listing = p.getListing()
                monitor = pyghidra.task_monitor()

                stats = {
                    "fn_renamed": 0,
                    "fn_created": 0,
                    "fn_kept_manual": 0,
                    "fn_already": 0,
                    "fn_missing": 0,
                    "vtable_labeled": 0,
                    "slot_labeled": 0,
                    "unmapped": 0,
                    "errors": 0,
                }

                t1 = time.time()
                with pyghidra.transaction(p, "Batch apply appFw RTTI labels"):
                    for idx, (kind, addr_int, name, comment) in enumerate(rows, 1):
                        addr = addr_space.getAddress(f"{addr_int:x}")
                        if addr is None or not mem.contains(addr):
                            stats["unmapped"] += 1
                            continue
                        try:
                            if kind == "FUNCTION":
                                fn = fm.getFunctionAt(addr)
                                if fn is None:
                                    cmd = CreateFunctionCmd(addr)
                                    if cmd.applyTo(p, monitor):
                                        fn = fm.getFunctionAt(addr)
                                        if fn is not None:
                                            stats["fn_created"] += 1
                                if fn is None:
                                    stats["fn_missing"] += 1
                                    continue

                                cur_name = str(fn.getName())
                                is_default = fn.getSymbol().getSource() == SourceType.DEFAULT
                                if cur_name == name:
                                    stats["fn_already"] += 1
                                elif args.overwrite_manual or is_default or RTTI_MANAGED_RE.match(cur_name):
                                    fn.setName(name, SourceType.USER_DEFINED)
                                    stats["fn_renamed"] += 1
                                else:
                                    stats["fn_kept_manual"] += 1

                                if comment:
                                    fn.setComment(comment)
                            elif kind == "VTABLE":
                                existing = st.getSymbols(addr)
                                if not any(str(s.getName()) == name for s in existing):
                                    st.createLabel(addr, name, SourceType.USER_DEFINED)
                                if comment:
                                    listing.setComment(addr, CommentType.PLATE, comment)
                                stats["vtable_labeled"] += 1
                            elif kind == "SLOT":
                                existing = st.getSymbols(addr)
                                if not any(str(s.getName()) == name for s in existing):
                                    st.createLabel(addr, name, SourceType.USER_DEFINED)
                                if comment:
                                    listing.setComment(addr, CommentType.PLATE, comment)
                                stats["slot_labeled"] += 1
                        except Exception as exc:
                            stats["errors"] += 1
                            if stats["errors"] <= 20:
                                print(f"ERROR row {idx} ({kind} 0x{addr_int:x} {name}): {exc}", file=sys.stderr, flush=True)

                        if idx % 10000 == 0:
                            print(f"Progress: {idx}/{len(rows)} ({time.time() - t1:.1f}s) {stats}", flush=True)

                print(f"Saving program ({time.time() - t1:.1f}s elapsed) ...", flush=True)
                p.save("Batch apply appFw RTTI labels", monitor)
                print(f"Done in {time.time() - t0:.1f}s: {json.dumps(stats)}", flush=True)


if __name__ == "__main__":
    main()
