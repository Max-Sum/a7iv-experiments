#!/usr/bin/env python3
"""Apply 6.9K or native 1:1 7K Open Gate 29.97p 10-bit 4:2:2 to live A7 IV over SSH (RAM-only).

Prerequisites on camera:
  - NTSC movie mode 0x0880, CFW 0.1.5 (or equivalent SSH access) with /tmp_wbshd/{cpmem,kmem,hp.sh}
  - AVB_FULL active (e.g. Wi-Fi DFS_FACTOR_NETWORK) and pcie_i raised to Gen3 via 0x8092026F cmd 0x2C
  - Set CAM_HOST=service@<camera-ip> or pass --host
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import subprocess
import time
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
DESIGNS = REPO / "experiments/og-7k30p/designs"
OG57_DESIGN = REPO / "experiments/og-30p/designs/og57n880ntsc_v1.json"

MODES = {
    "6912_6buf": (6912, 4608, "splitee_6912x4608.json", "ogfile_6912x4608_30p.json", False),
    "7008x4640_5buf": (7008, 4640, "splitee_7008x4640_exact.json", "ogfile_7008x4640_30p.json", True),
    "7008x4672_5buf": (7008, 4672, "splitee_7008x4672_exact.json", "ogfile_7008x4672_30p.json", True),
}


def ssh_cmd(host: str, cmd: str, stdin_data: str | None = None) -> str:
    ssh = [
        "ssh",
        "-o", "ConnectTimeout=15",
        "-o", "BatchMode=yes",
        "-o", "ControlMaster=auto",
        "-o", "ControlPath=/tmp/ssh-a7iv-%r@%h:%p",
        "-o", "ControlPersist=120",
        host,
        cmd,
    ]
    r = subprocess.run(ssh, input=stdin_data, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"SSH failed ({r.returncode}): {cmd}\nSTDOUT: {r.stdout}\nSTDERR: {r.stderr}")
    return r.stdout


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=sorted(MODES), help="Target 7K open gate preset")
    ap.add_argument("--host", default=os.environ.get("CAM_HOST", "service@<camera-ip>"), help="Camera SSH host")
    args = ap.parse_args()

    W, H, splitee_name, ap_name, unequal_stripe = MODES[args.mode]
    splitee_path = DESIGNS / splitee_name
    ap_path = DESIGNS / ap_name
    host = args.host

    pid_out = ssh_cmd(host, "grep -l '/usr/lib/libmpr.so' /proc/[0-9]*/maps 2>/dev/null || true")
    pid = int(pid_out.strip().splitlines()[0].split("/")[2])
    maps_out = ssh_cmd(host, f"grep '/usr/lib/libmpr.so' /proc/{pid}/maps")
    base = None
    for line in maps_out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] == "r-xp" and parts[2] == "00000000":
            base = int(parts[0].split("-")[0], 16)
            break
    if base is None:
        raise RuntimeError(f"Could not find libmpr.so base in:\n{maps_out}")

    chk = ssh_cmd(host, f"/tmp_wbshd/kmem pr {pid} {base + 0x2D3334:#x} 4").strip()
    outsz = ssh_cmd(host, "/tmp_wbshd/cpmem rd 0x143c7bc 4").strip()
    print(f"PID={pid} BASE={base:#x} CHK={chk} OUTSZ={outsz}")
    assert chk == "000f7008", f"Not clean stock libmpr.so! CHK={chk}"
    assert outsz == "000f7008", f"Not clean stock CP OUTSZ! OUTSZ={outsz}"

    # Enter PLAYBACK mode so CP releases 0x39 and 0x712 before reparenting Layout 0x49.
    print("Entering PLAYBACK mode...")
    ssh_cmd(host, "/tmp_wbshd/hp.sh play && sleep 2.5")

    cp_cmds: list[str] = []
    og57 = json.loads(OG57_DESIGN.read_text(encoding="utf-8"))
    for s in og57["patches"]:
        if s["kind"] == "R":
            continue
        addr = int(s["addr"], 16)
        cp_cmds.append(f"/tmp_wbshd/cpmem wr {addr:#x} {s['new']}")

    # Preserve live +0x16 and +0xa5 bytes inside the stored 0x880 NTSC drive record.
    rec_new = bytearray.fromhex(og57["stored_record"]["design"])
    live_rec = bytes.fromhex(ssh_cmd(host, f"/tmp_wbshd/cpmem rd 0x1fd1e60 {len(rec_new)}").strip())
    rec_new[0x16] = live_rec[0x16]
    rec_new[0xA5] = live_rec[0xA5]
    cp_cmds.append(f"/tmp_wbshd/cpmem wr 0x1fd1e60 {rec_new.hex()}")

    sp = json.loads(splitee_path.read_text(encoding="utf-8"))
    for base_addr, key in [(0xBF5EC8, "L"), (0xBF6A80, "R")]:
        blob = bytes.fromhex(sp[key])
        assert len(blob) == 3000
        for off in range(0, 3000, 500):
            cp_cmds.append(f"/tmp_wbshd/cpmem wr {base_addr + off:#x} {blob[off:off + 500].hex()}")

    if unequal_stripe:
        cp_cmds.append("/tmp_wbshd/cpmem wr 0x44718a 04")
        cp_cmds.append("/tmp_wbshd/cpmem wr 0x4471a6 04")

    outsz_hex = struct.pack("<HH", W, H).hex()
    cp_cmds.extend([
        "/tmp_wbshd/cpmem wr 0x143c9b8 03000000",
        "/tmp_wbshd/cpmem wr 0x1faeb0c e00bfb01",
        "/tmp_wbshd/cpmem wr 0x1faeb08 3f040000",
        "/tmp_wbshd/cpmem wr 0x143c7c0 3f040000",
        f"/tmp_wbshd/cpmem wr 0x143c7bc {outsz_hex}",
    ])

    term_rec = "0000000004000000ffffffffffffffff0f010000"
    if args.mode == "6912_6buf":
        unit_rec = "0000000007000000f2050000000060020f010000"
        cp_cmds.extend([
            f"/tmp_wbshd/cpmem wr 0x1f77158 {unit_rec * 6 + term_rec}",
            "/tmp_wbshd/cpmem wr 0x1d9cc98 5871f701",
            "/tmp_wbshd/cpmem wr 0x1d9cca0 12070000",
        ])
    else:
        # 5 x 0x02740000 (41.16 MB > 7040 * 4672 * 1.25 = 41.11 MB) in 0x712 (242.22 MB)
        # plus 4-site StartVfx stride patch from 7008 to 7040 (Imola2 64-px DMA alignment).
        unit_rec = "0000000007000000f2050000000074020f010000"
        cp_cmds.extend([
            f"/tmp_wbshd/cpmem wr 0x1f77158 {unit_rec * 5 + term_rec}",
            "/tmp_wbshd/cpmem wr 0x1d9cc98 5871f701",
            "/tmp_wbshd/cpmem wr 0x1d9cca0 12070000",
            "/tmp_wbshd/cpmem wr 0x4583be 41f68035",
            "/tmp_wbshd/cpmem wr 0x45856e 41f68033",
            "/tmp_wbshd/cpmem wr 0x4586fe 41f68033",
            "/tmp_wbshd/cpmem wr 0x458896 41f68033",
        ])

    print(f"Applying {len(cp_cmds)} CP commands...")
    ssh_cmd(host, "set -e\n" + "\n".join(cp_cmds))

    ap_data = json.loads(ap_path.read_text(encoding="utf-8"))
    batch_lines: list[str] = []
    for p in ap_data["patches"]:
        tgt = p["binary"]
        off = int(p["file_off"], 16)
        hx = p["new"]
        if tgt == "av-cam.bin":
            batch_lines.append(f"w {0x401000000 + off:#x} {hx}")
        elif tgt == "libmpr.so":
            batch_lines.append(f"pw {pid} {base + off:#x} {hx}")
        else:
            raise ValueError(f"Unknown binary {tgt}")
    print(f"Applying {len(batch_lines)} AP patches via kmem batch...")
    ssh_cmd(host, "/tmp_wbshd/kmem batch", stdin_data="\n".join(batch_lines) + "\n")

    print("Exiting PLAYBACK to Live View...")
    time.sleep(0.5)
    status = ssh_cmd(
        host,
        "\n".join([
            "/tmp_wbshd/hp.sh play",
            "sleep 2.8",
            "/tmp_wbshd/hp.sh status",
            'echo "TZ_ERR:" $(/tmp_wbshd/cpmem rd 0x14512e0 4)',
            'echo "SLVSEC:" $(/tmp_wbshd/cpmem rd 0x012ba690 16)',
            'echo "OUTSZ:" $(/tmp_wbshd/cpmem rd 0x143c7bc 4)',
            'echo "STRIPES:" $(/tmp_wbshd/cpmem rd 0x1450d70 32)',
        ]),
    )
    print(status.strip())


if __name__ == "__main__":
    main()
