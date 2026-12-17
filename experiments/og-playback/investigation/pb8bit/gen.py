# LOCAL 2026-12-13: 8-bit 5.7K playback experiment (level 29/30 av-cam code-page patches):
#   pb8fmt_v1:  av-cam 0x20fc08  mov w8, #0xa -> mov w8, #0x9  (48018052 -> 28018052)  8-bit 5-bit compressed YC (27.6 MB)
#   pb8meta_v1: av-cam 0x233094  b.ne #0x2330fc -> nop         (41030054 -> 1f2003d5)  report YC comp 5 for 8K-mapped 8-bit
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import hashlib

P = open(f'{REPO}/firmware/plain.bin', 'rb').read()
AV = P[0x1c64b400:0x1c64b400 + 0xc00000]
assert AV[:0x800000] == open(f'{REPO}/firmware/av-cam.carved.bin', 'rb').read()

DATA = 0xbac000
GUARD = 0xbaceec
assert AV[GUARD:GUARD + 6] == bytes.fromhex('0a1ee0100102')

fmt = lambda x: ', '.join('0x%02x' % c for c in x.ljust(16, b'\0'))

designs = [
    ('pb8fmt_v1',  0x20f000, 0x20fc08, '48018052', '28018052',
     'av-cam 0x20fc08 mov w8,#0xa -> #0x9 (8-bit 5-bit compressed YC)'),
    ('pb8meta_v1', 0x233000, 0x233094, '41030054', '1f2003d5',
     'av-cam 0x233094 b.ne -> nop (8-bit 8K metadata reports comp 5)'),
]

for name, code_page, site, old_hex, new_hex, desc in designs:
    old = bytes.fromhex(old_hex)
    new = bytes.fromhex(new_hex)
    assert AV[site:site + 4] == old, f'{name}: mismatch at {hex(site)}: {AV[site:site+4].hex()} != {old_hex}'
    page = AV[code_page:code_page + 0x1000]
    s = [
        f'/* LOCAL design {name} (2026-12-13), og-30p/pb8bit/gen.py: {desc}.',
        '   Data guard: decoder capability row 3 (7690x4320). Uses levels 29/30 of readcheck.c (Arcane Lantern, GPL-3.0-only). */',
        f'#define AD_DESIGN "{name}"',
        '#define AD_KVA 0xffffffc001000000UL',
        '#define AD_ALIGN 0x200000UL',
        f'#define AD_CODE_PAGE 0x{code_page:x}UL',
        f'#define AD_DATA_PAGE 0x{DATA:x}UL',
        'struct ad_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };',
        'static const struct ad_site ad_code[] = {',
        f'    {{ 0x{site:x}, 4, 1, {{ {fmt(old)} }}, {{ {fmt(new)} }} }},',
        '};',
        'static const struct ad_site ad_data[] = {',
        f'    {{ 0x{GUARD:x}, 4, 0, {{ {fmt(AV[GUARD:GUARD+4])} }}, {{ {fmt(b"")} }} }},',
        '};',
        'static const u8 ad_code_file[0x1000] = {',
    ]
    for i in range(0, 0x1000, 16):
        s.append('    ' + ', '.join('0x%02x' % c for c in page[i:i + 16]) + ',')
    s.append('};')
    open(f'expected_ad_{name}.h', 'w').write('\n'.join(s) + '\n')
    print(f'Wrote expected_ad_{name}.h  page_sha256={hashlib.sha256(page).hexdigest()[:16]}')
