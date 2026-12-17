# LOCAL 2026-12-13: pball_v1. Universal wide-AVC playback patch in libmpr.so (2 instructions):
#   0x10cda8: b.ne #0x10cd14 -> b.hi #0x10cd14 (61fbff54 -> 68fbff54)  maps widths 3841..7680 (except 4096) to 7680 (8K) rate logic
#   0x22578c: b.eq #0x2259ac -> b.hs #0x2259ac (00110054 -> 02110054)  admits AVC widths >= 4096 into 4K profile/level selector
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
L = open(f'{REPO}/firmware/libmpr.so', 'rb').read()
S = [
    (0x10cda8, '61fbff54', '68fbff54'),
    (0x22578c, '00110054', '02110054'),
]
G = [(0x0, 16), (0x10cd90, 16), (0x10cda0, 8), (0x10cdb0, 16), (0x225770, 16), (0x225790, 16)]
for o, a, b in S:
    assert L[o:o+4].hex() == a, f'mismatch at {hex(o)}: {L[o:o+4].hex()} != {a}'
fmt = lambda x: ', '.join('0x%02x' % c for c in x.ljust(16, b'\0'))
rows = [(o, n, 0, L[o:o+n], b'') for o, n in G] + [(o, 4, 1, bytes.fromhex(a), bytes.fromhex(c)) for o, a, c in S]
rows.sort(key=lambda r: (r[2], r[0]))
out = [
    '/* LOCAL design pball_v1 (2026-12-13), og-30p/pball/gen.py: libmpr 0x10cda8 b.ne->b.hi; 0x22578c b.eq->b.hs.',
    '   Universal wide-AVC playback (4097..7680 wide). Uses the level 19/20 code of readcheck.c (Arcane Lantern, GPL-3.0-only). */',
    '#define MP_DESIGN "pball_v1"',
    '#define MP_LM_ORDERED 1',
    '#define MP_AV_FIRST 0x381000UL',
    '#define MP_AV_BYTES 0x3000UL',
    'struct mp_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };',
    'static const struct mp_site mp_av[] = {',
    '};',
    'static const struct mp_site mp_lm[] = {',
]
out += ['    { 0x%x, %d, %d, { %s }, { %s } },' % (o, n, k, fmt(s), fmt(c)) for o, n, k, s, c in rows] + ['};']
open('expected_mp_pball_v1.h', 'w').write('\n'.join(out) + '\n')
print('Wrote expected_mp_pball_v1.h')
