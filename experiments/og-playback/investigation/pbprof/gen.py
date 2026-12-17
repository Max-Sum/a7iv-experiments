# LOCAL 2026-12-13: pbprof_v1. libmpr 0x22578c: b.eq #0x2259ac -> b.hs #0x2259ac (00110054 -> 02110054).
# Clears the AVC width == 4096 gate in libmpr profile/level selector (0x2256fc) so widths >= 4096 use the 4K profile branch.
# Disjoint from 0x10cda0..0x10cdb0, so it composes cleanly with pb4992_v1 or pb57map_v1.
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
L = open(f'{REPO}/firmware/libmpr.so', 'rb').read()
S = [(0x22578c, '00110054', '02110054')]
G = [(0x0, 16), (0x225770, 16), (0x225790, 16)]
for o, a, b in S:
    assert L[o:o+4].hex() == a, f'mismatch at {hex(o)}: {L[o:o+4].hex()} != {a}'
fmt = lambda x: ', '.join('0x%02x' % c for c in x.ljust(16, b'\0'))
rows = [(o, 16, 0, L[o:o+16], b'') for o, n in G] + [(o, 4, 1, bytes.fromhex(a), bytes.fromhex(c)) for o, a, c in S]
rows.sort(key=lambda r: (r[2], r[0]))
out = [
    '/* LOCAL design pbprof_v1 (2026-12-13), og-30p/pbprof/gen.py: libmpr 0x22578c b.eq #0x2259ac -> b.hs #0x2259ac.',
    '   Admits AVC widths >= 4096 into the 4K profile/level selector. Uses the level 19/20 code of readcheck.c (Arcane Lantern, GPL-3.0-only). */',
    '#define MP_DESIGN "pbprof_v1"',
    '#define MP_LM_ORDERED 1',
    '#define MP_AV_FIRST 0x381000UL',
    '#define MP_AV_BYTES 0x3000UL',
    'struct mp_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };',
    'static const struct mp_site mp_av[] = {',
    '};',
    'static const struct mp_site mp_lm[] = {',
]
out += ['    { 0x%x, %d, %d, { %s }, { %s } },' % (o, n, k, fmt(s), fmt(c)) for o, n, k, s, c in rows] + ['};']
open('expected_mp_pbprof_v1.h', 'w').write('\n'.join(out) + '\n')
print('Wrote expected_mp_pbprof_v1.h')
