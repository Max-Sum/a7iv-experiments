#!/usr/bin/env python3
"""Materialize local design JSONs, C headers, and helper .so libraries from zero-firmware specs.

Usage:
    .venv/bin/python tools/materialize.py            # materialize specs (.json and .h)
    .venv/bin/python tools/materialize.py --build    # also build all 160 local .so helper libraries
    .venv/bin/python tools/materialize.py --rebuild  # force rebuild all .so libraries and verify SHA-256

Requires Sony 6.02 binaries extracted to firmware/ via tools/firmware/extract.py.
Every stock slice is verified by SHA-256 before applying sparse edits.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
FW_DIR = REPO / "firmware"
MANIFEST_PATH = REPO / "tools/lib_manifest.json"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FirmwareCache:
    def __init__(self, fw_dir: Path = FW_DIR) -> None:
        self.fw_dir = fw_dir
        self._bufs: dict[str, bytes] = {}

    def get(self, name: str) -> bytes:
        if name not in self._bufs:
            p = self.fw_dir / name
            if not p.is_file():
                raise SystemExit(
                    f"missing {p.relative_to(REPO) if p.is_relative_to(REPO) else p}. "
                    "Extract Sony 6.02 firmware first: tools/firmware/extract.py"
                )
            self._bufs[name] = p.read_bytes()
        return self._bufs[name]

    def resolve_ref(self, ref: dict[str, Any]) -> bytes:
        """Reconstruct a byte buffer from firmware slice(s) + sparse edits with SHA-256 verification."""
        if "fw" in ref:
            fw = self.get(ref["fw"])
            off = int(ref["off"], 16) if isinstance(ref["off"], str) else int(ref["off"])
            length = int(ref["len"])
            buf = bytearray(fw[off : off + length])
            if len(buf) != length:
                raise SystemExit(f"{ref['fw']}@{hex(off)}+{length}: out of bounds")
            if "stock_sha256" in ref and _sha256(bytes(buf)) != ref["stock_sha256"]:
                raise SystemExit(f"SHA-256 mismatch on stock slice {ref['fw']}@{hex(off)}+{length}")
        else:
            buf = bytearray(int(ref["len"]))

        for ov in ref.get("overlays", ()):
            fw = self.get(ov["fw"])
            src_off = int(ov["off"], 16) if isinstance(ov["off"], str) else int(ov["off"])
            dst_off = int(ov["dst_off"], 16) if isinstance(ov["dst_off"], str) else int(ov["dst_off"])
            ov_len = int(ov["len"])
            chunk = fw[src_off : src_off + ov_len]
            if len(chunk) != ov_len:
                raise SystemExit(f"overlay {ov['fw']}@{hex(src_off)}+{ov_len}: out of bounds")
            if "stock_sha256" in ov and _sha256(chunk) != ov["stock_sha256"]:
                raise SystemExit(f"SHA-256 mismatch on overlay {ov['fw']}@{hex(src_off)}+{ov_len}")
            buf[dst_off : dst_off + ov_len] = chunk

        for off_item, hx in ref.get("edits", ()):
            eoff = int(off_item, 16) if isinstance(off_item, str) else int(off_item)
            eb = bytes.fromhex(hx)
            buf[eoff : eoff + len(eb)] = eb

        out = bytes(buf)
        if "target_sha256" in ref and _sha256(out) != ref["target_sha256"]:
            raise SystemExit("SHA-256 mismatch after applying sparse edits")
        return out


def _format_slice(data: bytes, spec: dict[str, Any]) -> str:
    fmt = spec["fmt"]
    if fmt == "c_inline":
        sep = spec.get("sep", ", ")
        prefix = spec.get("prefix", "{ ")
        suffix = spec.get("suffix", " }")
        body = sep.join(f"0x{b:02x}" for b in data)
        return f"{prefix}{body}{suffix}"
    if fmt == "c_lines":
        cols = int(spec.get("cols", 16))
        indent = spec.get("indent", "    ")
        trailing_comma = bool(spec.get("trailing_comma", False))
        lines = []
        for i in range(0, len(data), cols):
            chunk = data[i : i + cols]
            row = ", ".join(f"0x{b:02x}" for b in chunk)
            is_last = i + cols >= len(data)
            comma = "" if (is_last and not trailing_comma) else ","
            lines.append(f"{indent}{row}{comma}")
        return "{\n" + "\n".join(lines) + "\n}"
    if fmt == "hex":
        return data.hex()
    raise SystemExit(f"unknown slice format: {fmt}")


def _materialize_json_obj(obj: Any, cache: FirmwareCache) -> Any:
    if isinstance(obj, dict):
        if "$fw_ref" in obj and len(obj) == 1:
            return cache.resolve_ref(obj["$fw_ref"]).hex()
        return {k: _materialize_json_obj(v, cache) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_materialize_json_obj(v, cache) for v in obj]
    return obj


def materialize_one(spec_path: Path, cache: FirmwareCache, force: bool = False) -> tuple[Path, bool]:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    schema = spec.get("schema")
    target = spec_path.parent / spec["target"]
    expected_sha = spec.get("output_sha256")

    if not force and expected_sha and target.is_file() and _sha256(target.read_bytes()) == expected_sha:
        return target, False

    if schema == "json-fw-spec-v1":
        rebuilt_obj = _materialize_json_obj(spec["data"], cache)
        indent = spec.get("indent")
        seps = tuple(spec["separators"]) if "separators" in spec else None
        trailing_nl = spec.get("trailing_newline", "\n")
        text = json.dumps(rebuilt_obj, indent=indent, separators=seps, ensure_ascii=False) + trailing_nl
        out_bytes = text.encode("utf-8")
    elif schema == "text-fw-spec-v1":
        text = spec["template"]
        for idx, sl in enumerate(spec["slices"]):
            raw = cache.resolve_ref(sl)
            rendered = _format_slice(raw, sl)
            token = f"{{{{SLICE_{idx}}}}}"
            if token not in text:
                raise SystemExit(f"{spec_path}: missing token {token}")
            text = text.replace(token, rendered, 1)
        out_bytes = text.encode("utf-8")
    else:
        raise SystemExit(f"{spec_path}: unsupported schema {schema!r}")

    if expected_sha and _sha256(out_bytes) != expected_sha:
        raise SystemExit(
            f"{spec_path}: materialized {target.name} SHA-256 {_sha256(out_bytes)} != expected {expected_sha}"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(out_bytes)
    return target, True


def materialize_specs(repo: Path = REPO, force: bool = False) -> tuple[int, int]:
    cache = FirmwareCache(repo / "firmware")
    specs = sorted(
        p
        for p in repo.rglob("*.spec.json")
        if not any(part in {".git", ".venv", "analysis", "kit", "firmware"} for part in p.parts)
    )
    written = 0
    for sp in specs:
        _, did_write = materialize_one(sp, cache, force=force)
        if did_write:
            written += 1
    return len(specs), written


def build_libraries(repo: Path = REPO, force: bool = False) -> tuple[int, int]:
    if not MANIFEST_PATH.is_file():
        raise SystemExit(f"missing {MANIFEST_PATH}")
    entries = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["libraries"]

    # Group missing/forced libraries by (header, stub, sencore) so each header compiles once
    todo: dict[tuple[str, bool, bool], list[dict[str, Any]]] = defaultdict(list)
    total = len(entries)
    for item in entries:
        out_path = repo / item["out"]
        if not force and out_path.is_file() and _sha256(out_path.read_bytes()) == item["sha256"]:
            continue
        key = (item["header"], bool(item.get("stub", False)), bool(item.get("sencore", False)))
        todo[key].append(item)

    if not todo:
        return total, 0

    sys.path.insert(0, str(repo / "tools/helper"))
    import build as helper_build  # noqa: E402

    built_count = 0
    for (hdr_rel, stub, sencore), items in sorted(todo.items()):
        hdr = repo / hdr_rel
        levels = sorted({int(it["level"]) for it in items})
        with tempfile.TemporaryDirectory() as tmp:
            built = helper_build.build(
                hdr,
                levels=levels,
                out=Path(tmp),
                stub=stub,
                sencore=True if sencore else None,
            )
            for it in items:
                src = built[int(it["level"])]
                data = src.read_bytes()
                got = _sha256(data)
                if got != it["sha256"]:
                    raise SystemExit(
                        f"rebuilt {it['out']} SHA-256 {got} != manifest {it['sha256']} "
                        f"(header={hdr_rel}, stub={stub}, sencore={sencore})"
                    )
                dst = repo / it["out"]
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(data)
                dst.chmod(0o644)
                built_count += 1
    return total, built_count


def ensure_all(repo: Path = REPO, build_libs: bool = True, force_specs: bool = False, force_libs: bool = False) -> None:
    n_specs, n_written = materialize_specs(repo=repo, force=force_specs)
    if n_written:
        print(f"materialize: {n_written}/{n_specs} specs written")
    if build_libs:
        n_libs, n_built = build_libraries(repo=repo, force=force_libs)
        if n_built:
            print(f"materialize: {n_built}/{n_libs} helper libraries built and SHA-256 verified")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--build", action="store_true", help="also build any missing local .so helper libraries")
    p.add_argument("--rebuild", action="store_true", help="force materialize specs and rebuild all .so libraries")
    p.add_argument("--force-specs", action="store_true", help="overwrite materialized .json and .h files")
    args = p.parse_args()

    n_specs, n_written = materialize_specs(force=args.force_specs or args.rebuild)
    print(f"specs: {n_specs} verified ({n_written} written)")
    if args.build or args.rebuild:
        n_libs, n_built = build_libraries(force=args.rebuild)
        print(f"libraries: {n_libs} verified byte for byte ({n_built} built)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
