#!/usr/bin/env python3
"""Apply C++ inheritance-aware naming (LCA base methods, dtors, ctors) to local appfw Ghidra DB.

Reads ``appfw-cpp-index.json``, enriches the Ghidra ``appfw`` project in one
transaction via pyghidra (respecting ``.mcp.lock``), and writes discovered
constructors and destructor flags back into ``appfw-cpp-index.json`` for MCP.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import re
import struct
import time
from collections import defaultdict
from pathlib import Path

import pyghidra

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
DEFAULT_BINARY = REPO / "firmware/appFw.so"
DEFAULT_INDEX = REPO / "analysis/appfw-rtti-full/appfw-cpp-index.json"

MANAGED_RE = re.compile(
    r"^(?:FUN_[0-9a-fA-F]+|rtti_fn_[0-9a-fA-F]+|rtti_shared_[0-9a-fA-F]+|"
    r".+__vslot_(?:\d+|multi)__impl_[0-9a-fA-F]+|"
    r".+__(?:dtor|deleting_dtor|ctor)_[0-9a-fA-F]+)$"
)
DELETE_SYMS = ("_ZdlPv", "_ZdlPvm", "_ZdaPv", "free")


def safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    value = value or "anonymous"
    if len(value) > 72:
        value = value[:56].rstrip("_") + "_" + hashlib.sha1(value.encode()).hexdigest()[:10]
    return value


def scan_got_vtable_loads(binary: Path, vtable_to_class: dict[int, str]) -> list[tuple[int, str]]:
    """Scan AArch64 ADRP+LDR instructions in .text loading GOT slots pointing to vtables."""
    vt_start_to_class: dict[int, str] = {}
    for vt_va, cname in vtable_to_class.items():
        vt_start_to_class[vt_va - 0x10] = cname
        vt_start_to_class[vt_va] = cname

    data = binary.read_bytes()
    e_shoff = struct.unpack_from("<Q", data, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    shstr_off = struct.unpack_from("<Q", data, e_shoff + e_shstrndx * e_shentsize + 24)[0]
    sections = {}
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, _t, _f, sh_addr, sh_offset, sh_size, _l, _in, _al, sh_entsize = struct.unpack_from(
            "<IIQQQQIIQQ", data, off
        )
        name = data[shstr_off + sh_name:data.find(b"\x00", shstr_off + sh_name)].decode("utf-8", "replace")
        sections[name] = (sh_addr, sh_offset, sh_size, sh_entsize)

    _, rela_off, rela_sz, rela_es = sections[".rela.dyn"]
    got_to_class: dict[int, str] = {}
    for off in range(rela_off, rela_off + rela_sz, rela_es):
        r_offset, r_info, r_addend = struct.unpack_from("<QQq", data, off)
        if (r_info & 0xFFFFFFFF) == 1027 and r_addend in vt_start_to_class:
            got_to_class[r_offset] = vt_start_to_class[r_addend]

    got_pages = {va & ~0xFFF for va in got_to_class}
    text_va, text_off, text_sz, _ = sections[".text"]
    insns = struct.unpack_from(f"<{text_sz // 4}I", data, text_off)
    reg_page: list[int | None] = [None] * 32
    reg_pos = [0] * 32
    sites: list[tuple[int, str]] = []
    for i, w in enumerate(insns):
        if (w & 0x9F000000) == 0x90000000:  # ADRP
            rd = w & 31
            imm = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3)
            if imm & (1 << 20):
                imm -= (1 << 21)
            page = ((text_va + i * 4) & ~0xFFF) + (imm << 12)
            if page in got_pages:
                reg_page[rd] = page
                reg_pos[rd] = i
            else:
                reg_page[rd] = None
        elif (w & 0xFFC00000) == 0xF9400000:  # LDR Xt, [Xn, #pimm]
            rn = (w >> 5) & 31
            pg = reg_page[rn]
            if pg is not None and i - reg_pos[rn] <= 8:
                target = pg + (((w >> 10) & 0xFFF) * 8)
                cname = got_to_class.get(target)
                if cname is not None:
                    sites.append((text_va + i * 4, cname))
    return sites


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cfw-root", type=Path, required=True, help="Path to sony-a7m4-custom-firmware checkout containing tools/ghidra-mcp/images.json")
    p.add_argument("--binary", type=Path, default=DEFAULT_BINARY)
    p.add_argument("--image", default="appfw")
    p.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    return p.parse_args()


def main():
    args = parse_args()
    images = json.loads((args.cfw_root / "tools/ghidra-mcp/images.json").read_text(encoding="utf-8"))
    spec = images[args.image]
    install_dir = args.cfw_root / "local/ghidra/ghidra_12.2_PUBLIC"
    project_dir = args.cfw_root / "local" / args.image

    t_start = time.time()
    idx = json.loads(args.index.read_text(encoding="utf-8"))
    classes = idx["classes"]
    functions_meta = idx["functions"]

    # Build ancestor sets by class name for leaf-class ctor detection
    parents_by_name: dict[str, list[str]] = {}
    vtable_to_class: dict[int, str] = {}
    for c in classes:
        cname = c["name"]
        parents_by_name[cname] = [p["name"] for p in c["parents"] if not p.get("external")]
        for vt in c["vtables"]:
            vtable_to_class[int(vt["vtable_va"], 16)] = cname

    vtable_load_sites = scan_got_vtable_loads(args.binary, vtable_to_class)

    anc_cache: dict[str, set[str]] = {}

    def ancestors(cname: str) -> set[str]:
        if cname in anc_cache:
            return anc_cache[cname]
        seen = {cname}
        stack = [cname]
        while stack:
            cur = stack.pop()
            for par in parents_by_name.get(cur, ()):
                if par not in seen:
                    seen.add(par)
                    stack.append(par)
        anc_cache[cname] = seen
        return seen

    for c in classes:
        ancestors(c["name"])

    vslot_fn_addrs = {int(k, 16) for k in functions_meta}

    lock_path = project_dir / ".mcp.lock"
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not pyghidra.started():
            pyghidra.start(install_dir=install_dir)

        from ghidra.program.model.symbol import SourceType

        with pyghidra.open_project(project_dir, spec["project"]) as project:
            with pyghidra.program_context(project, "/" + spec["file"]) as p:
                if str(p.getExecutableSHA256()).lower() != spec["sha256"]:
                    raise RuntimeError("SHA256 mismatch")

                space = p.getAddressFactory().getDefaultAddressSpace()
                fm = p.getFunctionManager()
                rm = p.getReferenceManager()
                listing = p.getListing()
                st = p.getSymbolTable()
                monitor = pyghidra.task_monitor()

                stats = {
                    "lca_renamed": 0,
                    "dtor_renamed": 0,
                    "deleting_dtor_renamed": 0,
                    "ctor_found": 0,
                    "ctor_renamed": 0,
                    "kept_manual": 0,
                }

                def can_rename(fn) -> bool:
                    cur = str(fn.getName())
                    return fn.getSymbol().getSource() == SourceType.DEFAULT or bool(MANAGED_RE.match(cur))

                def fn_calls_delete_or_target(fn, target_off: int) -> bool:
                    if fn.getBody().getNumAddresses() > 0x90:
                        return False
                    for ins in listing.getInstructions(fn.getBody(), True):
                        if ins.getFlowType().isCall() or ins.getFlowType().isJump():
                            for dest in ins.getFlows():
                                if dest.getOffset() == target_off:
                                    return True
                                sym = st.getPrimarySymbol(dest)
                                if sym:
                                    sname = str(sym.getName())
                                    if any(d in sname for d in DELETE_SYMS):
                                        return True
                    return False

                # 1. Map GOT-indirect vtable load sites in .text to containing functions -> constructors
                fn_vtables: dict[int, set[str]] = defaultdict(set)
                for site_va, cname in vtable_load_sites:
                    saddr = space.getAddress(f"{site_va:x}")
                    if saddr is None:
                        continue
                    caller = fm.getFunctionContaining(saddr)
                    if caller is None:
                        continue
                    c_off = caller.getEntryPoint().getOffset()
                    if c_off in vslot_fn_addrs:
                        continue
                    fn_vtables[c_off].add(cname)

                ctors_by_class: dict[str, list[str]] = defaultdict(list)
                ctor_owner: dict[int, tuple[str, list[str]]] = {}
                for fn_off, cset in fn_vtables.items():
                    # A constructor writes base vtables and finally the leaf class vtable:
                    # find unique leaf class whose ancestors cover all classes in cset.
                    leaves = [c for c in cset if cset.issubset(ancestors(c))]
                    if len(leaves) == 1:
                        leaf = leaves[0]
                        ctor_owner[fn_off] = (leaf, sorted(cset))
                        ctors_by_class[leaf].append(f"0x{fn_off:x}")

                stats["ctor_found"] = len(ctor_owner)

                # 2. Identify confirmed Itanium dtor / deleting_dtor pairs on vslot 0 / 1
                dtor_targets: dict[int, tuple[str, str]] = {}  # fn_off -> (owner_class, "dtor"|"deleting_dtor")
                for c in classes:
                    cname = c["name"]
                    for vt in c["vtables"]:
                        slots = vt["slots"]
                        if len(slots) < 2:
                            continue
                        s0, s1 = slots[0], slots[1]
                        if s0["index"] != 0 or s1["index"] != 1:
                            continue
                        if not s0["target"] or not s1["target"]:
                            continue
                        t0 = int(s0["target"], 16)
                        t1 = int(s1["target"], 16)
                        if t0 == t1:
                            continue
                        m0 = functions_meta.get(f"0x{t0:x}")
                        m1 = functions_meta.get(f"0x{t1:x}")
                        if not m0 or not m1:
                            continue
                        if m0.get("owner_class") != cname or m1.get("owner_class") != cname:
                            continue
                        fn1 = fm.getFunctionAt(space.getAddress(f"{t1:x}"))
                        if fn1 is not None and fn_calls_delete_or_target(fn1, t0):
                            dtor_targets[t0] = (cname, "dtor")
                            dtor_targets[t1] = (cname, "deleting_dtor")

                # 3. Apply all renames & comments in a single transaction
                with pyghidra.transaction(p, "C++ inheritance LCA, dtor, and ctor enrichment"):
                    # 3a. Upgrade LCA shared functions -> BaseClass__vslot_N__impl_<addr>
                    for addr_hex, meta in functions_meta.items():
                        kind = meta["owner_kind"]
                        if kind not in ("base_lca", "base_lca_multi_slot"):
                            continue
                        addr_int = int(addr_hex, 16)
                        if addr_int in dtor_targets:
                            continue
                        fn = fm.getFunctionAt(space.getAddress(f"{addr_int:x}"))
                        if fn is None:
                            continue
                        if not can_rename(fn):
                            stats["kept_manual"] += 1
                            continue
                        owner = meta["owner_class"]
                        slot = meta["owner_slot"]
                        if kind == "base_lca":
                            new_name = f"{safe_name(owner)}__vslot_{slot:02d}__impl_{addr_int:08x}"
                        else:
                            new_name = f"{safe_name(owner)}__vslot_multi__impl_{addr_int:08x}"
                        if str(fn.getName()) != new_name:
                            fn.setName(new_name, SourceType.USER_DEFINED)
                            stats["lca_renamed"] += 1
                        derived_n = len(meta["vslots"]) - 1
                        rel_preview = "; ".join(f"{v['class']}[slot {v['slot']}]" for v in meta["vslots"][:12])
                        if len(meta["vslots"]) > 12:
                            rel_preview += f"; ... (+{len(meta['vslots']) - 12} more)"
                        fn.setComment(
                            f"RTTI base method {owner}::vslot_{slot:02d} (0x{addr_int:x}); "
                            f"inherited by {derived_n} derived slot(s): {rel_preview}"
                        )

                    # 3b. Rename confirmed dtors / deleting dtors
                    for addr_int, (cname, dkind) in dtor_targets.items():
                        fn = fm.getFunctionAt(space.getAddress(f"{addr_int:x}"))
                        if fn is None:
                            continue
                        if not can_rename(fn):
                            stats["kept_manual"] += 1
                            continue
                        new_name = f"{safe_name(cname)}__{dkind}_{addr_int:08x}"
                        if str(fn.getName()) != new_name:
                            fn.setName(new_name, SourceType.USER_DEFINED)
                            stats[f"{dkind}_renamed"] += 1
                        meta = functions_meta.get(f"0x{addr_int:x}")
                        if meta:
                            meta["role"] = dkind

                    # 3c. Rename discovered constructors (only default FUN_* or previously managed ctor names)
                    for fn_off, (leaf, written_classes) in sorted(ctor_owner.items()):
                        fn = fm.getFunctionAt(space.getAddress(f"{fn_off:x}"))
                        if fn is None:
                            continue
                        cur = str(fn.getName())
                        if fn.getSymbol().getSource() == SourceType.DEFAULT or cur.startswith("FUN_") or "__ctor_" in cur:
                            new_name = f"{safe_name(leaf)}__ctor_{fn_off:08x}"
                            if cur != new_name:
                                fn.setName(new_name, SourceType.USER_DEFINED)
                                stats["ctor_renamed"] += 1
                        else:
                            stats["kept_manual"] += 1
                        old_c = str(fn.getComment()).strip() if fn.getComment() else ""
                        ctor_note = f"C++ ctor candidate for {leaf} (installs vtables: {', '.join(written_classes)})"
                        if ctor_note not in old_c:
                            fn.setComment(f"{old_c}\n{ctor_note}" if old_c else ctor_note)

                p.save("C++ inheritance LCA, dtor, and ctor enrichment", monitor)

    # Persist discovered ctors & roles back into appfw-cpp-index.json
    for c in classes:
        c["ctors"] = sorted(ctors_by_class.get(c["name"], []))
    idx["counts"]["dtors_confirmed"] = sum(1 for _, k in dtor_targets.values() if k == "dtor")
    idx["counts"]["deleting_dtors_confirmed"] = sum(1 for _, k in dtor_targets.values() if k == "deleting_dtor")
    idx["counts"]["ctors_discovered"] = len(ctor_owner)
    args.index.write_text(json.dumps(idx, separators=(",", ":")), encoding="utf-8")

    print(f"Done in {time.time() - t_start:.1f}s: {json.dumps(stats)}")


if __name__ == "__main__":
    main()
