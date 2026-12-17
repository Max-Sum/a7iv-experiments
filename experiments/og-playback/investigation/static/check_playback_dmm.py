"""Check candidate playback allocation records in a local 6.02 extraction.
Layout anchors from the Arcane Lantern design (https://github.com/ArcaneLantern).
This reads data only. It cannot identify which surfaces are allocated at runtime.
"""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from pathlib import Path
from struct import unpack_from

root = Path(__file__).resolve().parents[1]
with (root.parent / f'{REPO}/firmware/plain.bin').open('rb') as fw:
    fw.seek(0x2b192000)
    data = fw.read(0xb000)

for off in (0x7df8, 0x7e0c):
    assert unpack_from('<II', data, off) == (0x57f, 27864320)
assert unpack_from('<4I', data, 0xa33c) == (0x498, 0, 0x5f2, 0xffffffff)
for off in (0x5518, 0x552c, 0x5540):
    kind, key, size, flags, reserved = unpack_from('<5I', data, off)
    assert (kind, key, size, flags, reserved) == (7, 0x5f2, 30824400, 0x10f, 0)
    print(f'{off:#x} key={key:#x} size={size} bytes ({size/2**20:.3f} MiB)')
for width, height in [(5760, 3840), (7680, 4320)]:
    for fmt, bits in [('420-8', 12), ('422-10 packed', 20)]:
        frame = width * height * bits // 8
        print(f'{width}x{height} {fmt} linear frame={frame} excess over one record={frame-size}')
