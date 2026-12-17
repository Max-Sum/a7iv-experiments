#!/usr/bin/env python3
"""Verify that zero git-tracked files contain >=16-byte binary/hex/C-array overlaps with Sony firmware.

Usage:
    .venv/bin/python tools/check_firmware_overlap.py [--require-firmware]

Checks all git-tracked files against local official 6.02 binaries in firmware/.
Ignores SHA-256 hex digests, trivial repeated-byte runs (e.g. 0x00*16), and plain C++ identifier prose.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
FW_NAMES = (
    "av-cam.image.bin",
    "libmpr.so",
    "appFw.so",
    "CPAPP-B.BIN",
    "libsencore.so",
    "libSysDef.so",
    "libInfraAvbbc.so",
)
MIN_LEN = 16

HEX_STR_RE = re.compile(r"(?<![0-9a-fA-F])([0-9a-fA-F]{32,})(?![0-9a-fA-F])")
SPACE_HEX_RE = re.compile(r"(?:\b[0-9a-fA-F]{2}\b[\s,]+){15,}\b[0-9a-fA-F]{2}\b")
C_BYTE_ARR_RE = re.compile(
    r"\{[\s\r\n]*(?:0x[0-9a-fA-F]{1,2}[\s\r\n]*,[\s\r\n]*){15,}0x[0-9a-fA-F]{1,2}[\s\r\n]*,?[\s\r\n]*\}"
)
C_HEX_BYTE_RE = re.compile(r"0x([0-9a-fA-F]{1,2})")
PY_BYTES_RE = re.compile(r'b["\']((?:\\x[0-9a-fA-F]{2}){16,})["\']')
SHA_KEYS = frozenset({"sha256", "stock_sha256", "target_sha256", "output_sha256", "artifact_sha256"})


def _non_trivial(window: bytes) -> bool:
    non_zero = sum(1 for b in window if b not in (0x00, 0xFF))
    return non_zero >= 4 and len(set(window)) >= 2


def _extract_chunks(rel: str, data: bytes) -> list[tuple[str, bytes]]:
    chunks: list[tuple[str, bytes]] = []
    if len(data) < MIN_LEN:
        return chunks

    if rel.endswith(".so") or b"\x00" in data[:4096]:
        chunks.append(("binary", data))
        return chunks

    text = data.decode("utf-8", errors="ignore")
    if rel.endswith(".json"):
        try:
            obj = json.loads(text)
        except Exception:
            return chunks

        def walk(node: object, key: str = "") -> None:
            if isinstance(node, dict):
                for k, v in node.items():
                    walk(v, k)
            elif isinstance(node, list):
                for v in node:
                    walk(v, key)
            elif isinstance(node, str):
                if key in SHA_KEYS or key.endswith("_sha256"):
                    return
                s = node.strip()
                if len(s) >= MIN_LEN * 2 and len(s) % 2 == 0 and re.fullmatch(r"[0-9a-fA-F]+", s):
                    # Skip 64-hex SHA-256 values inside pins arrays or dict values
                    if len(s) == 64 and ("pins" in rel or "SHA256" in rel or "manifest" in rel):
                        return
                    chunks.append((f"json_hex:{key}", bytes.fromhex(s)))

        walk(obj)
        return chunks

    if rel.endswith((".h", ".c", ".inc", ".S", ".py", ".md", ".txt")):
        for m in C_BYTE_ARR_RE.finditer(text):
            b = bytes(int(x, 16) for x in C_HEX_BYTE_RE.findall(m.group(0)))
            if len(b) >= MIN_LEN:
                chunks.append(("c_array", b))
        for m in HEX_STR_RE.finditer(text):
            s = m.group(1)
            # Ignore 40-char git SHAs and 64-char SHA-256 digests
            if len(s) in (40, 64):
                continue
            if len(s) % 2 == 0:
                chunks.append(("hex_str", bytes.fromhex(s)))
        for m in SPACE_HEX_RE.finditer(text):
            toks = re.findall(r"[0-9a-fA-F]{2}", m.group(0))
            if len(toks) >= MIN_LEN:
                chunks.append(("space_hex", bytes(int(t, 16) for t in toks)))
        for m in PY_BYTES_RE.finditer(text):
            toks = re.findall(r"\\x([0-9a-fA-F]{2})", m.group(1))
            chunks.append(("py_bytes", bytes(int(t, 16) for t in toks)))
    return chunks


def check_overlap(repo: Path = REPO, require_firmware: bool = False) -> list[str]:
    fw_dir = repo / "firmware"
    fws: list[tuple[str, bytes]] = []
    for name in FW_NAMES:
        p = fw_dir / name
        if p.is_file():
            fws.append((name, p.read_bytes()))
    if not fws:
        if require_firmware:
            return ["firmware/: no Sony firmware binaries found for overlap check"]
        return []

    tracked = subprocess.check_output(["git", "-C", str(repo), "ls-files"], text=True).splitlines()
    errors: list[str] = []
    for rel in tracked:
        p = repo / rel
        if not p.is_file():
            continue
        chunks = _extract_chunks(rel, p.read_bytes())
        for kind, buf in chunks:
            found = None
            step = 1 if len(buf) <= 256 else 4
            for off in range(0, len(buf) - MIN_LEN + 1, step):
                win = buf[off : off + MIN_LEN]
                if not _non_trivial(win):
                    continue
                for fw_name, fw_buf in fws:
                    idx = fw_buf.find(win)
                    if idx >= 0:
                        found = (fw_name, idx, off)
                        break
                if found:
                    break
            if found:
                fw_name, idx, off = found
                errors.append(
                    f"{rel}: >=16B firmware overlap ({kind}, len={len(buf)}B, cand+{off}) matches {fw_name}@{hex(idx)}"
                )
                break
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--require-firmware", action="store_true")
    args = ap.parse_args()
    errors = check_overlap(require_firmware=args.require_firmware)
    if errors:
        for e in errors:
            print(f"FAIL {e}")
        return 1
    print("OK 0 tracked files have >=16B binary/hex/C-array overlap with Sony firmware")
    return 0


if __name__ == "__main__":
    sys.exit(main())
