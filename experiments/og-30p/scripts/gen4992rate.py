"""ogfile4992_30_r140_v1: ogfile4992_30_v1 plus a 140M middle tier for 4992x3328 29.97p.

Three stock 29.97p profiles that ogfile4992_30_v1 leaves at their stock rate get Sony's own 140 Mb/s
rate words (shift 8, value 8543, as in the stock 140M profiles 102500 and 101608):
  key 5       AVC 4:2:0 8-bit, stock 57/60M
  key 101904  HEVC 4:2:0 10-bit, stock 50/58M
  key 101610  HEVC 4:2:2 10-bit, stock 70/80M
ogfile4992_30_v1 already raises their level (AVC 6.0, HEVC 6.0), which allows 140M.
LOCAL TEST DESIGN, based on Arcane Lantern's ogfile57r300m1_v4 (https://github.com/ArcaneLantern, GPL-3.0-only).

	python scripts/gen4992rate.py      (from experiments/og-30p, repository .venv)
"""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import json, re, struct
from pathlib import Path
import mp_tables, mkheader
from build import build as build_helper

AV = mp_tables.AV
BASE, NEW = 'ogfile4992_30_v1', 'ogfile4992_30_r140_v1'
KEYS = {5: 0x4, 101904: 0xe, 101610: 0xe}
RATE_140 = struct.pack('<2I', 8, 8543)


def profile(key, fmt):
    r = [i + 0xcc for i in range(0x398000, 0x3c4000, 0x100)
         if struct.unpack_from('<I', AV, i + 0xcc + 0x20)[0] == key and struct.unpack_from('<I', AV, i + 0xcc)[0] == fmt]
    assert len(r) == 1, (key, r)
    return r[0]


def mbps(b):
    s, v = struct.unpack('<2I', b)
    return v * 2 ** (s + 6) / 1e6


def read_header(path):
    tables = {}
    cur = None
    for line in Path(path).read_text().splitlines():
        m = re.match(r'static const struct mp_site (mp_\w+)\[\]', line)
        if m:
            cur = tables.setdefault(m[1], [])
            continue
        m = re.match(r'\s*\{ 0x([0-9a-f]+), (\d+), (\d), \{ ([^}]*) \}, \{ ([^}]*) \} \},', line)
        if m and cur is not None:
            n = int(m[2])
            b = lambda s: bytes(int(x, 16) for x in s.split(', '))[:n]
            cur.append((int(m[1], 16), n, int(m[3]), b(m[4]), b(m[5])))
    return tables['mp_av'], tables['mp_lm']


def main():
    D = json.load(open(f'designs/{BASE}.json'))
    av, lm = read_header(f'headers/expected_mp_{BASE}.h')
    assert sum(e[2] == 1 for e in av) == sum(p['binary'] == 'av-cam.bin' for p in D['patches'])
    newp = []
    for key, fmt in KEYS.items():
        p = profile(key, fmt)
        for rel in ((0xb0, 0xb8) if fmt == 0x4 else (0xac, 0xb4)):
            o = p + rel
            old = AV[o:o + 8]
            assert not any(e[0] < o + 8 and o < e[0] + e[1] for e in av), ('site overlaps the base design', hex(o))
            what = 'bit rate' if rel in (0xb0, 0xac) else 'highest bit rate'
            newp.append({'binary': 'av-cam.bin', 'kind': 'A2-rate', 'file_off': hex(o), 'va': hex(0xffffffc001000000 + o),
                         'old': old.hex(), 'new': RATE_140.hex(),
                         'note': f'profile key {key}: {what} +{rel:#x}: {mbps(old):.1f} -> {mbps(RATE_140):.1f} million '
                                 '(shift and value 8, 8543: Sony\'s own 140M profiles) [4992 29.97p middle tier]', 'code': False})
            av.append((o, 8, 1, old, RATE_140))
    out = dict(D, design=NEW, based_on=BASE,
               local='LOCAL TEST DESIGN 2026-12-13: ogfile4992_30_v1 plus 140M on the three lower 29.97p rows (gen4992rate.py). '
                     'Based on Arcane Lantern\'s ogfile57r300m1_v4, GPL-3.0-only.',
               summary=dict(D['summary'], rate_140_sites=len(newp)), patches=D['patches'] + newp)
    json.dump(out, open(f'designs/{NEW}.json', 'w'), indent=1)
    hdr = Path(f'headers/expected_mp_{NEW}.h')
    mkheader.write(hdr, NEW, av, lm, f'LOCAL design {NEW}: {BASE} plus a 140M middle tier (gen4992rate.py). '
                   'Based on Arcane Lantern\'s work, GPL-3.0-only.')
    build_helper(hdr, out=Path('libs'), name_format='{name}_L{level}.so')
    for p in newp:
        print(p['file_off'], p['note'])


if __name__ == '__main__':
    main()
