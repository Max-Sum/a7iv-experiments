#!/usr/bin/env python3
"""Apply GCC __PRETTY_FUNCTION__ exact C++ names, propagate discovered virtual
method names across RTTI inheritance subtrees, annotate __FILE__ source paths,
and run a second-pass exclusive C++ class private helper propagation.

Run with isolated Python (`-I`) in a pyghidra environment:
  GHIDRA_INSTALL_DIR=/path/to/ghidra JAVA_HOME=/path/to/jdk \
  python -I tools/re/apply_appfw_pretty_and_files.py ...
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import time
from collections import Counter, defaultdict, deque
from pathlib import Path

DEFAULT_GHIDRA_DIR = os.environ.get("GHIDRA_INSTALL_DIR", "")

AUTO_NAME_RE = re.compile(
    r"^(?:FUN_|rtti_|prop_|stl_|.+__(?:lca_)?vslot_\d+_(?:_impl_)?[0-9a-f]+$|.+__priv_[0-9a-f]+$)"
)
CLS_OWNER_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]+?)__([A-Za-z_~][A-Za-z0-9_]+?)_[0-9a-f]{7,9}$")

INLINED_UTILITY_METHODS = {
    "operator->", "operator*", "operator[]", "at", "string_copy", "c_str",
    "operator=", "operator==", "operator!=",
}


def sanitize(name: str, max_len: int = 72) -> str:
    s = name.replace("::", "_")
    s = s.replace("~", "dtor_")
    s = s.replace("operator->", "op_arrow")
    s = s.replace("operator[]", "op_index")
    s = s.replace("operator()", "op_call")
    s = s.replace("operator==", "op_eq")
    s = s.replace("operator!=", "op_ne")
    s = s.replace("operator=", "op_assign")
    s = re.sub(r"[^A-Za-z0-9_]", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if len(s) > max_len:
        s = s[:max_len].rstrip("_")
    return s or "fn"


def is_inlined_utility(cls_name: str | None, method: str, sig: str) -> bool:
    if method in INLINED_UTILITY_METHODS:
        return True
    if cls_name:
        if cls_name.startswith("lib::string") or cls_name.startswith("std::") or cls_name.endswith("::accessor"):
            return True
    if "[with " in sig and cls_name and ("lib::" in cls_name or "std::" in cls_name):
        return True
    return False


def classes_match(pf_cls: str | None, rtti_cls: str | None) -> bool:
    if not pf_cls or not rtti_cls:
        return False
    if pf_cls == rtti_cls:
        return True
    # Strip template args for loose comparison
    a = re.sub(r"<.*>", "", pf_cls).replace("(anonymous namespace)::", "")
    b = re.sub(r"<.*>", "", rtti_cls).replace("(anonymous namespace)::", "")
    return a == b or a.endswith("::" + b) or b.endswith("::" + a)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", type=Path, required=True)
    ap.add_argument("--project-name", default="Sony")
    ap.add_argument("--program-name", default="appFw.so")
    ap.add_argument("--cpp-index", type=Path, required=True)
    ap.add_argument("--pretty-manifest", type=Path, required=True)
    ap.add_argument("--source-files-out", type=Path, required=True)
    ap.add_argument("--ghidra-dir", default=DEFAULT_GHIDRA_DIR)
    args = ap.parse_args()

    cpp_data = json.loads(args.cpp_index.read_text())
    pf_data = json.loads(args.pretty_manifest.read_text())

    # Build RTTI class graph helpers
    by_name = {c["name"]: c for c in cpp_data["classes"]}
    parents_of: dict[str, list[str]] = {}
    children_of: dict[str, list[str]] = defaultdict(list)
    for c in cpp_data["classes"]:
        ps = [p["name"] if isinstance(p, dict) else p for p in c.get("parents", [])]
        parents_of[c["name"]] = ps
        for p in ps:
            children_of[p].append(c["name"])

    def ancestors(cname: str) -> set[str]:
        seen = set()
        q = deque(parents_of.get(cname, []))
        while q:
            cur = q.popleft()
            if cur in seen:
                continue
            seen.add(cur)
            for p in parents_of.get(cur, []):
                q.append(p)
        return seen

    def highest_ancestor_with_slot(cname: str, slot_idx: int) -> str:
        cur = cname
        visited = {cur}
        while True:
            ps = [p for p in parents_of.get(cur, []) if p in by_name and p not in visited]
            advanced = False
            for p in ps:
                vts = by_name[p].get("vtables", [])
                # Abstract base classes often have no emitted vtable (vts == []);
                # climb through them so sibling concrete subclasses share the same root!
                if (not vts) or len(vts[0].get("slots", [])) > slot_idx:
                    cur = p
                    visited.add(p)
                    advanced = True
                    break
            if not advanced:
                break
        return cur

    def descendants(root: str) -> list[str]:
        out = []
        seen = set()
        q = deque([root])
        while q:
            cur = q.popleft()
            if cur in seen:
                continue
            seen.add(cur)
            out.append(cur)
            for ch in children_of.get(cur, []):
                q.append(ch)
        return out

    os.environ.setdefault("GHIDRA_INSTALL_DIR", args.ghidra_dir)
    import pyghidra

    t_start = time.time()
    pyghidra.start(install_dir=args.ghidra_dir)

    from ghidra.program.model.listing import CodeUnit
    from ghidra.program.model.symbol import SourceType

    lock_path = args.project_dir / ".mcp.lock"
    lock_fd = lock_path.open("a+")
    fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX)

    stats = {
        "pretty_funcs_touched": 0,
        "pretty_renamed": 0,
        "pretty_inlined_commented": 0,
        "pretty_ambiguous_commented": 0,
        "vslot_rules_discovered": 0,
        "vslot_slots_annotated": 0,
        "vslot_funcs_propagated": 0,
        "source_funcs_annotated": 0,
        "priv2_renamed": 0,
    }
    source_files_index: dict[str, list[dict]] = defaultdict(list)

    try:
        with pyghidra.open_project(args.project_dir, args.project_name) as project:
            with pyghidra.program_context(project, "/" + args.program_name) as program:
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

                # Group pretty_refs by containing Ghidra function
                fn_pf: dict[int, tuple[object, dict[str, dict]]] = {}
                for r in pf_data.get("pretty_refs", []):
                    fva = int(r["from_va"], 16)
                    fn = fm.getFunctionContaining(to_addr(fva))
                    if fn is None or fn.isExternal():
                        continue
                    eva = fn.getEntryPoint().getOffset()
                    if eva not in fn_pf:
                        fn_pf[eva] = (fn, {})
                    fn_pf[eva][1][r["sig"]] = r
                stats["pretty_funcs_touched"] = len(fn_pf)

                # Group file_refs by containing Ghidra function
                fn_files: dict[int, tuple[object, set[str]]] = {}
                for r in pf_data.get("file_refs", []):
                    fva = int(r["from_va"], 16)
                    fn = fm.getFunctionContaining(to_addr(fva))
                    if fn is None or fn.isExternal():
                        continue
                    eva = fn.getEntryPoint().getOffset()
                    if eva not in fn_files:
                        fn_files[eva] = (fn, set())
                    fn_files[eva][1].add(r["path"])

                cpp_funcs = cpp_data.get("functions", {})
                selected_pf: dict[int, dict] = {}  # eva -> selected record

                with pyghidra.transaction(program, "Apply __PRETTY_FUNCTION__, vslot propagation, __FILE__, and priv2"):
                    # --- Pass 1: Apply verified __PRETTY_FUNCTION__ names ---
                    for eva, (fn, sig_map) in sorted(fn_pf.items()):
                        cands = list(sig_map.values())
                        rtti_meta = cpp_funcs.get(f"0x{eva:x}")
                        rtti_cls = rtti_meta.get("owner_class") if rtti_meta else None
                        cur_name = str(fn.getName())
                        body_sz = fn.getBody().getNumAddresses()

                        chosen: dict | None = None
                        if rtti_cls:
                            anc = ancestors(rtti_cls)
                            direct_matches = [
                                c for c in cands
                                if classes_match(c.get("class"), rtti_cls)
                                or any(classes_match(c.get("class"), a) for a in anc)
                            ]
                            non_util_direct = [
                                c for c in direct_matches
                                if not is_inlined_utility(c.get("class"), c["method"], c["sig"])
                            ]
                            if len(non_util_direct) == 1:
                                chosen = non_util_direct[0]
                            elif len(direct_matches) == 1 and not is_inlined_utility(
                                direct_matches[0].get("class"), direct_matches[0]["method"], direct_matches[0]["sig"]
                            ):
                                chosen = direct_matches[0]
                            else:
                                # Only inlined helpers or multiple methods -> comment only
                                for c in cands[:4]:
                                    add_plate(fn.getEntryPoint(), f"[Inlined/ref sig] {c['sig']}")
                                stats["pretty_inlined_commented"] += 1
                                continue
                        else:
                            non_util = [
                                c for c in cands
                                if not is_inlined_utility(c.get("class"), c["method"], c["sig"])
                            ]
                            if len(non_util) == 1:
                                chosen = non_util[0]
                            elif len(non_util) == 0 and len(cands) == 1 and body_sz <= 256:
                                chosen = cands[0]
                            else:
                                for c in (non_util or cands)[:4]:
                                    add_plate(fn.getEntryPoint(), f"[Pretty ref] {c['sig']}")
                                stats["pretty_ambiguous_commented"] += 1
                                continue

                        selected_pf[eva] = chosen
                        cls_n = chosen.get("class")
                        meth_n = chosen["method"]
                        if cls_n:
                            new_name = f"{sanitize(cls_n, 64)}__{sanitize(meth_n, 48)}_{eva:08x}"
                        else:
                            new_name = f"{sanitize(meth_n, 80)}_{eva:08x}"

                        if AUTO_NAME_RE.match(cur_name):
                            if cur_name != new_name:
                                fn.setName(new_name, SourceType.USER_DEFINED)
                                stats["pretty_renamed"] += 1
                        add_plate(fn.getEntryPoint(), f"[__PRETTY_FUNCTION__] {chosen['sig']}")

                    # --- Pass 2: Vtable slot real-name discovery & subtree propagation ---
                    slot_votes: dict[tuple[str, int], Counter] = defaultdict(Counter)
                    slot_sig_example: dict[tuple[str, int, str], str] = {}
                    for eva, chosen in selected_pf.items():
                        rtti_meta = cpp_funcs.get(f"0x{eva:x}")
                        if not rtti_meta:
                            continue
                        rtti_cls = rtti_meta.get("owner_class")
                        slot_idx = rtti_meta.get("owner_slot")
                        if not rtti_cls or slot_idx is None or slot_idx < 2:
                            continue
                        if not classes_match(chosen.get("class"), rtti_cls) and not any(
                            classes_match(chosen.get("class"), a) for a in ancestors(rtti_cls)
                        ):
                            continue
                        meth = chosen["method"]
                        if meth.startswith("~"):
                            continue
                        root_base = highest_ancestor_with_slot(rtti_cls, slot_idx)
                        slot_votes[(root_base, slot_idx)][meth] += 1
                        slot_sig_example.setdefault((root_base, slot_idx, meth), chosen["sig"])

                    # Accept unanimous or >=80% majority slot rules
                    accepted_rules: list[tuple[str, int, str, str]] = []
                    for (root_base, slot_idx), counts in sorted(slot_votes.items()):
                        top_meth, top_cnt = counts.most_common(1)[0]
                        tot = sum(counts.values())
                        if len(counts) == 1 or (top_cnt >= 2 and top_cnt / tot >= 0.8):
                            accepted_rules.append((root_base, slot_idx, top_meth, slot_sig_example[(root_base, slot_idx, top_meth)]))
                    stats["vslot_rules_discovered"] = len(accepted_rules)

                    # Propagate accepted rules to appfw-cpp-index.json and Ghidra functions
                    propagated_targets: set[int] = set()
                    for root_base, slot_idx, meth_name, sample_sig in accepted_rules:
                        for cname in descendants(root_base):
                            cinfo = by_name.get(cname)
                            if not cinfo or not cinfo.get("vtables"):
                                continue
                            slots = cinfo["vtables"][0].get("slots", [])
                            if slot_idx >= len(slots):
                                continue
                            s = slots[slot_idx]
                            if not s.get("method_name"):
                                s["method_name"] = meth_name
                                s["method_sig"] = f"{root_base}::{meth_name} (from __PRETTY_FUNCTION__)"
                                s["defined_in"] = root_base
                                stats["vslot_slots_annotated"] += 1
                            tgt = s.get("target")
                            if not tgt:
                                continue
                            tva = int(tgt, 16)
                            if tva in selected_pf or tva in propagated_targets:
                                continue
                            fn = fm.getFunctionAt(to_addr(tva))
                            if fn is None:
                                continue
                            cur_name = str(fn.getName())
                            if not (cur_name.startswith("rtti_shared_") or "__vslot_" in cur_name):
                                continue
                            rmeta = cpp_funcs.get(tgt)
                            owner = (rmeta.get("owner_class") if rmeta else None) or cname
                            if cur_name.startswith("rtti_shared_"):
                                new_name = f"{sanitize(root_base, 48)}__shared_{sanitize(meth_name, 48)}_{tva:08x}"
                            else:
                                new_name = f"{sanitize(owner, 64)}__{sanitize(meth_name, 48)}_{tva:08x}"
                            if cur_name != new_name:
                                fn.setName(new_name, SourceType.USER_DEFINED)
                                stats["vslot_funcs_propagated"] += 1
                                propagated_targets.add(tva)
                            add_plate(
                                fn.getEntryPoint(),
                                f"[Vtable slot propagated] {root_base}::{meth_name} (slot {slot_idx} / +0x{slot_idx*8:x}; e.g. {sample_sig})",
                            )

                    # --- Pass 3: __FILE__ source annotations & reverse index ---
                    for eva, (fn, paths) in sorted(fn_files.items()):
                        # Put .cpp/.cc/.c before .h/.hpp
                        ordered = sorted(paths, key=lambda p: (0 if p.endswith((".cpp", ".cc", ".cxx", ".c")) else 1, p))
                        add_plate(fn.getEntryPoint(), f"[Source] {', '.join(ordered[:3])}")
                        stats["source_funcs_annotated"] += 1
                        fname = str(fn.getName())
                        for sp in ordered:
                            source_files_index[sp].append({"va": f"0x{eva:x}", "name": fname})

                    # --- Pass 4: Second-pass exclusive C++ class owner propagation ---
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
                        elif not name.startswith(("stl_", "prop_", "rtti_", "global_init_", "_INIT_")):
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
                        add_plate(fn.getEntryPoint(), f"[C++ private helper] Exclusively called by {ow} (pass2 hop {hop})")
                        stats["priv2_renamed"] += 1

                program.save("Applied __PRETTY_FUNCTION__, vslot propagation, __FILE__, and priv2", monitor)
    finally:
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
        lock_fd.close()

    # Save updated appfw-cpp-index.json & source-files reverse index
    cpp_data["propagated_vslot_rules"] = [
        {"base": b, "slot": s, "method": m, "example_sig": sig}
        for b, s, m, sig in accepted_rules
    ]
    args.cpp_index.write_text(json.dumps(cpp_data, indent=2) + "\n")

    args.source_files_out.write_text(
        json.dumps(
            {
                "schema": "appfw-source-files-v1",
                "unique_files": len(source_files_index),
                "files": dict(sorted(source_files_index.items())),
            },
            indent=2,
        )
        + "\n"
    )

    print(json.dumps({
        "project": str(args.project_dir.name),
        "elapsed_s": round(time.time() - t_start, 2),
        "stats": stats,
        "sample_vslot_rules": [
            f"{b}[slot {s}] -> {m}" for b, s, m, _ in accepted_rules[:15]
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
