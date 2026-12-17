#!/usr/bin/env python3
"""Scan an AArch64 appFw.so binary for MOVZ+MOVK instructions constructing
known Sony 0x02cfXXXX property / sequence / BKID_APP_* IDs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path
from elftools.elf.elffile import ELFFile


def scan(binary_path: Path, props_path: Path, out_path: Path) -> dict:
    raw_props = json.loads(props_path.read_text())
    props = raw_props.get("properties", raw_props)
    prop_ints = {int(k, 16): v["name"] for k, v in props.items() if k.startswith("0x")}

    raw_bytes = binary_path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    sites: list[dict] = []
    with binary_path.open("rb") as f:
        elf = ELFFile(f)
        text = elf.get_section_by_name(".text")
        t0 = text["sh_addr"]
        tb = text.data()

        # Track both MOVZ Wd, #imm16 (low first) and MOVZ Wd, #0x02cf, LSL #16 (high first)
        movz_low: dict[int, tuple[int, int]] = {}
        movz_high: dict[int, int] = {}

        for off in range(0, len(tb), 4):
            insn = struct.unpack_from("<I", tb, off)[0]
            top = insn & 0xFFE00000
            if top == 0x52800000:  # MOVZ Wd, #imm16
                rd = insn & 0x1F
                movz_low[rd] = (off, (insn >> 5) & 0xFFFF)
                movz_high.pop(rd, None)
            elif top == 0x52A00000:  # MOVZ Wd, #imm16, LSL #16
                rd = insn & 0x1F
                if ((insn >> 5) & 0xFFFF) == 0x02CF:
                    movz_high[rd] = off
                else:
                    movz_high.pop(rd, None)
                movz_low.pop(rd, None)
            elif top == 0x72A00000:  # MOVK Wd, #imm16, LSL #16
                rd = insn & 0x1F
                if ((insn >> 5) & 0xFFFF) == 0x02CF and rd in movz_low:
                    moff, low = movz_low[rd]
                    if off - moff <= 48:
                        pid = 0x02CF0000 | low
                        if pid in prop_ints:
                            sites.append({
                                "site_va": hex(t0 + off),
                                "prop_id": f"0x{pid:08x}",
                                "name": prop_ints[pid],
                            })
                    movz_low.pop(rd, None)
            elif top == 0x72800000:  # MOVK Wd, #imm16 (low)
                rd = insn & 0x1F
                if rd in movz_high and off - movz_high[rd] <= 48:
                    low = (insn >> 5) & 0xFFFF
                    pid = 0x02CF0000 | low
                    if pid in prop_ints:
                        sites.append({
                            "site_va": hex(t0 + off),
                            "prop_id": f"0x{pid:08x}",
                            "name": prop_ints[pid],
                        })
                    movz_high.pop(rd, None)

    out = {
        "schema": "appfw-prop-sites-v1",
        "sha256": sha256,
        "count": len(sites),
        "unique_props": len({s["prop_id"] for s in sites}),
        "sites": sites,
    }
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    return {"binary": str(binary_path), "count": out["count"], "unique_props": out["unique_props"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--props", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    print(json.dumps(scan(args.binary, args.props, args.out), indent=2))


if __name__ == "__main__":
    main()
