"""Offline ILCE-7M4 6.02 XAVC S reader probe. No camera I/O.
Tests the local 30p design based on Arcane Lantern (https://github.com/ArcaneLantern).
Only exercises format classification, not decoder or display hardware.
"""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_LR, UC_ARM64_REG_PC

ROOT = REPO / "experiments/og-30p"
DESIGN = "ogfile57r300m1_30_v1"


def classify(image, width, height, rate):
    elf = ELFFile(BytesIO(image))
    symbol, = (s for s in elf.get_section_by_name(".dynsym").iter_symbols()
               if "ConvertLibSizeAndFrameRateToMprStreamProperty" in s.name)
    entry, size = symbol["st_value"], symbol["st_size"]
    offset = next(elf.address_offsets(entry))
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    base = entry & ~4095
    stop = (entry + size + 4095) & ~4095
    cpu.mem_map(base, stop - base)
    cpu.mem_write(entry, bytes(image[offset:offset + size]))
    for i, arg in enumerate((0, width, height, rate, 0)):
        cpu.reg_write(UC_ARM64_REG_X0 + i, arg)
    cpu.reg_write(UC_ARM64_REG_LR, stop)
    cpu.emu_start(entry, stop, count=256)
    assert cpu.reg_read(UC_ARM64_REG_PC) == stop
    return cpu.reg_read(UC_ARM64_REG_X0)


if __name__ == "__main__":
    design = json.loads((ROOT / "designs" / (DESIGN + ".json")).read_text())
    stock = (ROOT.parent / f"{REPO}/firmware/libmpr.so").read_bytes()
    assert sha256(stock).hexdigest() == design["artifact_sha256"]["libmpr.so"]
    patched = bytearray(stock)
    changes = [p for p in design["patches"] if p["binary"] == "libmpr.so"]
    assert len(changes) == 14
    for patch in changes:
        start = int(patch["file_off"], 16)
        old, new = (bytes.fromhex(patch[k]) for k in ("old", "new"))
        assert len(old) == len(new) and patched[start:start + len(old)] == old
        patched[start:start + len(old)] = new
    for width, height in [(3840, 2160), (3840, 2560), (3840, 3840), (4096, 2160),
                          (4992, 3328), (5760, 2160), (5760, 3840), (7680, 4320)]:
        for label, rate in [("29.97", 0x1df853), ("25", 25 << 16)]:
            a, b = (classify(img, width, height, rate) for img in (stock, patched))
            print(f"{width}x{height} {label}p stock={a:#04x} OG={b:#04x}")
            assert a == b and bool(b) == (width not in (4992, 5760))
