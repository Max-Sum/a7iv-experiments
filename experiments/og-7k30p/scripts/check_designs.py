#!/usr/bin/env python3
"""Offline integrity check for 6.5K, 6.9K, and native 7K 29.97p Open Gate design JSONs."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
DESIGNS = REPO / "experiments/og-7k30p/designs"

SPLITEE_SPECS = [
    ("splitee_6912x4608.json", 6912, 4608),
    ("splitee_7008x4640_exact.json", 7008, 4640),
    ("splitee_7008x4672_exact.json", 7008, 4672),
]

AP_SPECS = [
    "ogfile6528x4288_v1_30p.json",
    "ogfile_6912x4608_30p.json",
    "ogfile_7008x4640_30p.json",
    "ogfile_7008x4672_30p.json",
]


def main() -> int:
    for name, exp_w, exp_h in SPLITEE_SPECS:
        data = json.loads((DESIGNS / name).read_text(encoding="utf-8"))
        assert data["w"] == exp_w and data["h"] == exp_h, (name, data["w"], data["h"])
        for side in ("L", "R"):
            blob = bytes.fromhex(data[side])
            assert len(blob) == 3000, (name, side, len(blob))

    avcam = (REPO / "firmware/av-cam.image.bin").read_bytes()
    libmpr = (REPO / "firmware/libmpr.so").read_bytes()
    bins = {"av-cam.bin": avcam, "libmpr.so": libmpr}

    for name in AP_SPECS:
        data = json.loads((DESIGNS / name).read_text(encoding="utf-8"))
        patches = data["patches"]
        assert len(patches) > 0, name
        for p in patches:
            buf = bins[p["binary"]]
            off = int(p["file_off"], 16)
            new_b = bytes.fromhex(p["new"])
            assert 0 <= off and off + len(new_b) <= len(buf), (name, p["binary"], hex(off))
            if "old" in p:
                old_b = bytes.fromhex(p["old"])
                assert buf[off:off + len(old_b)] == old_b, (name, p["binary"], hex(off))

    cpapp = (REPO / "firmware/CPAPP-B.BIN").read_bytes()
    base = 0x108000
    assert cpapp[0x44718A - base] == 0x02
    assert cpapp[0x4471A6 - base] == 0x03
    for addr in (0x4583BE, 0x45856E, 0x4586FE, 0x458896):
        assert len(cpapp[addr - base:addr - base + 4]) == 4

    print("PASS og-7k30p offline design checks (3 SplitEE + 4 encoder JSONs + CP sites)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
