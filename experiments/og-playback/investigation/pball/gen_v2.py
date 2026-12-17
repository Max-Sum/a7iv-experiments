# LOCAL 2026-12-13: pball_v2. Universal wide AVC + HEVC (XAVC S + XAVC HS) playback patch in libmpr.so (4 instructions):
#   0x10cda8: b.ne #0x10cd14 -> b.hi #0x10cd14 (61fbff54 -> 68fbff54)  stream classifier: widths 3841..7680 (except 4096) -> 7680 rate logic
#   0x22578c: b.eq #0x2259ac -> b.hs #0x2259ac (00110054 -> 02110054)  AVC profile selector: widths >= 4096 -> 4K profile
#   0x225b6c: b.eq #0x225cb0 -> b.hs #0x225cb0 (200a0054 -> 220a0054)  HEVC 4:2:2 profile selector: widths >= 3840 -> 4K 4:2:2 profile
#   0x225bb0: b.eq #0x225c04 -> b.hs #0x225c04 (a0020054 -> a2020054)  HEVC 4:2:0 profile selector: widths >= 3840 -> 4K 4:2:0 profile
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import *

L = open(f'{REPO}/firmware/libmpr.so', 'rb').read()
S = [
    (0x10cda8, '61fbff54', '68fbff54'),
    (0x22578c, '00110054', '02110054'),
    (0x225b6c, '200a0054', '220a0054'),
    (0x225bb0, 'a0020054', 'a2020054'),
]
G = [
    (0x0, 16),
    (0x10cd90, 16), (0x10cda0, 8), (0x10cdb0, 16),
    (0x225770, 16), (0x225790, 16),
    (0x225b50, 16), (0x225b70, 16),
    (0x225ba0, 16), (0x225bc0, 16),
]
for o, a, b in S:
    assert L[o:o+4].hex() == a, f'mismatch at {hex(o)}: {L[o:o+4].hex()} != {a}'
fmt = lambda x: ', '.join('0x%02x' % c for c in x.ljust(16, b'\0'))
rows = [(o, n, 0, L[o:o+n], b'') for o, n in G] + [(o, 4, 1, bytes.fromhex(a), bytes.fromhex(c)) for o, a, c in S]
rows.sort(key=lambda r: (r[2], r[0]))
out = [
    '/* LOCAL design pball_v2 (2026-12-13), og-30p/pball/gen_v2.py: libmpr 0x10cda8, 0x22578c, 0x225b6c, 0x225bb0.',
    '   Universal wide AVC + HEVC (XAVC S + XAVC HS) playback. Uses the level 19/20 code of readcheck.c (Arcane Lantern, GPL-3.0-only). */',
    '#define MP_DESIGN "pball_v2"',
    '#define MP_LM_ORDERED 1',
    '#define MP_AV_FIRST 0x381000UL',
    '#define MP_AV_BYTES 0x3000UL',
    'struct mp_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };',
    'static const struct mp_site mp_av[] = {',
    '};',
    'static const struct mp_site mp_lm[] = {',
]
out += ['    { 0x%x, %d, %d, { %s }, { %s } },' % (o, n, k, fmt(s), fmt(c)) for o, n, k, s, c in rows] + ['};']
open('expected_mp_pball_v2.h', 'w').write('\n'.join(out) + '\n')
print('Wrote expected_mp_pball_v2.h')

# Emulate 0x2256fc for HEVC 4:2:2 (chroma=2) and HEVC 4:2:0 (chroma=1) stock vs patched
P = bytearray(L)
for o, a, c in S:
    P[o:o+4] = bytes.fromhex(c)

def run_prof(img, fourcc, chroma, w, rate=0x1df853, bitrate=200000):
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    sz = (len(img) + 0xfff) & ~0xfff
    u.mem_map(0, sz)
    u.mem_write(0, img)
    u.mem_map(0x8000000, 0x10000)
    inp = bytearray(0x40)
    struct.pack_into('<I', inp, 0x0c, fourcc)
    struct.pack_into('<I', inp, 0x14, bitrate)
    struct.pack_into('<I', inp, 0x18, chroma)
    struct.pack_into('<I', inp, 0x1c, 10)
    struct.pack_into('<I', inp, 0x24, rate)
    struct.pack_into('<H', inp, 0x2a, w)
    u.mem_write(0x8000000, bytes(inp))
    u.reg_write(UC_ARM64_REG_X1, 0x8000000)
    u.reg_write(UC_ARM64_REG_X2, 0x8001000)
    u.reg_write(UC_ARM64_REG_LR, 0x10)
    u.emu_start(0x2256fc, 0x10, count=200)
    rc = u.reg_read(UC_ARM64_REG_W0)
    val = struct.unpack('<I', u.mem_read(0x8001000, 4))[0]
    return rc, val

for chroma, name in ((2, 'HEVC 4:2:2'), (1, 'HEVC 4:2:0')):
    for w in (1920, 3840, 4992, 5760, 6144):
        st = run_prof(L, 0x68766331, chroma, w)
        pt = run_prof(bytes(P), 0x68766331, chroma, w)
        print(f'{name} w={w}: stock={st} patched={pt}')
        if w in (1920, 3840):
            assert st == pt, f'changed stock behavior for {name} w={w}'
        else:
            assert st[0] == 3 and pt[0] == 0, f'failed for {name} w={w}: {pt}'
print('HEVC PROFILE CHECK OK')
