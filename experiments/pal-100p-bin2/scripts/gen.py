"""Generate ae0bin2c_v1: PAL 1080p 100p (drive mode 0xae0) read out with 2x2 binning from a centred window.

The sensor uses the register-matrix column of the 2x2 crop mode 0x5004. The window is the centre 2338x1322 of
the 2x2-binned frame (2334x1314 crop), so the stored record keeps the stock 0xae0 geometry and the buffer,
front end and encoder stay stock. Each changed cell is written below with the rule it follows.

    .venv/bin/python experiments/pal-100p-bin2/scripts/gen.py

Writes designs/ae0bin2c_v1.json and headers/expected_sites_ae0bin2c_v1.h. Local design based on Arcane Lantern's
kit and helper (https://github.com/ArcaneLantern), GPL-3.0-only.
"""
import json
import struct
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')] + [str(REPO / 'experiments/og-30p/scripts')]
import emu_drvparam as E
import gen_sites

NAME = 'ae0bin2c_v1'
CP = (REPO / 'firmware/CPAPP-B.BIN').read_bytes()
BASE = 0x108000
IDS = struct.unpack_from('<30I', CP, 0xC98330 - BASE)
TABLES = {0x14: (0xC983A8, 20), 0x18: (0xD95AA8, 38), 0x1C: (0xC99230, 28), 0x20: (0xD96394, 14),
          0x24: (0xC98600, 28), 0x38: (0xD95F20, 38), 0x44: (0xD96538, 18)}
COLUMN_MAP = 0xFB401C
GEOMETRY = 0xC3DC7C - 12 * 20      # entries of {u32 mode id, u16 binning, u16 H offset / 4, u16, u16 V offset}

# Window in 2x2-binned pixels. The binned frame is 3504x2336 (mode 0x5002). Offsets stay even so the Bayer phase holds.
FULL_W, FULL_H = 3504, 2336
CROP_W, CROP_H = 2334, 1314                     # stock 0xae0 crop
H_PAD, V_PAD = 2, 4                             # stock 0xae0 pads, so readout is 2338x1322 as stock
H_OFF = (FULL_W - CROP_W) // 2 // 2 * 2         # 584
V_OFF = (FULL_H - CROP_H) // 2 // 2 * 2         # 510
LINE = 3528                                     # receiver line in 2x2 modes: 6+6+3504+6+6 (0x5002) = 590+22+2304+22+590 (0x5004)


def cell(table, mode, field):
    base, stride = TABLES[table]
    return base + IDS.index(mode) * stride + 2 * field


def u16(addr):
    return struct.unpack_from('<H', CP, addr - BASE)[0]


def geometry_entry(mode):
    for a in range(GEOMETRY, GEOMETRY + 12 * 60, 12):
        if struct.unpack_from('<I', CP, a - BASE)[0] == mode:
            return a + 4
    raise KeyError(hex(mode))


def changes():
    """(address, new u16 or bytes, note) for every cell that differs from stock 0xae0."""
    m, ref = 0xAE0, 0x5004
    left = 12 + H_OFF - H_PAD                   # 0x5004: 590 = 12 + 600 - 22
    out = [
        (COLUMN_MAP + 4 * IDS.index(m), CP[COLUMN_MAP + 4 * IDS.index(ref) - BASE:][:4],
         'S0 register-matrix column of 0xae0 <- 0x5004 (2x2 crop)'),
        # 0x14: crop offsets of the active area in binned pixels: 0x5004 584 = 600 - 22 + 6, 388 = 400 - 16 + 4
        (cell(0x14, m, 2), H_OFF - H_PAD + 6, '0x14 f2 H offset'),
        (cell(0x14, m, 3), V_OFF - V_PAD + 4, '0x14 f3 V offset'),
        # 0x18: receiver window. H: left margin, pad, width, pad, right margin sum to the 2x2 line; V lead-in of 2x2 modes
        (cell(0x18, m, 3), u16(cell(0x18, ref, 3)), '0x18 f3 (8 in 2x2 modes)'),
        (cell(0x18, m, 4), left, '0x18 f4 left margin'),
        (cell(0x18, m, 8), LINE - left - 2 * H_PAD - CROP_W, '0x18 f8 right margin'),
        (cell(0x18, m, 12), u16(cell(0x18, ref, 12)), '0x18 f12 V lead-in (10 in 2x2 modes)'),
        (cell(0x18, m, 13), u16(cell(0x18, ref, 13)), '0x18 f13 (4 in 2x2 modes)'),
        # 0x1C f3/f4: binning code, 3 for 2x2 (0x5002, 0x5004), 2 for 3x3
        (cell(0x1C, m, 3), 3, '0x1c f3 binning code'),
        (cell(0x1C, m, 4), 3, '0x1c f4 binning code'),
        # 0x20: lens-correction offsets in sensor pixels: 0x5004 1168 = 2 x 584, 777 = 2 x 388 + 1, 787 = 777 + 10
        (cell(0x20, m, 1), u16(cell(0x20, ref, 1)), '0x20 f1 (514 in 2x2 modes)'),
        (cell(0x20, m, 3), 2 * (H_OFF - H_PAD + 6), '0x20 f3 LC H offset'),
        (cell(0x20, m, 4), 2 * (V_OFF - V_PAD + 4) + 1, '0x20 f4 LC V offset'),
        (cell(0x20, m, 6), 2 * (V_OFF - V_PAD + 4) + 1 + 10, '0x20 f6 (f4 + 10 as 0x5004)'),
        # 0x24 f0/f2: binning H,V bytes 0x0202
        (cell(0x24, m, 0), u16(cell(0x24, ref, 0)), '0x24 f0 (2 in 2x2 modes)'),
        (cell(0x24, m, 2), u16(cell(0x24, ref, 2)), '0x24 f2 binning 2x2'),
        # 0x38 f9: 22 in 2x2 modes; f13 aux rows = sensor rows / 48 + 1 (0x5002 97, 0x5004 65, 0xae1 55 for 2634 rows)
        (cell(0x38, m, 9), u16(cell(0x38, ref, 9)), '0x38 f9 (22 in 2x2 modes)'),
        (cell(0x38, m, 13), 2 * CROP_H // 48 + 1, '0x38 f13 aux/PDAF rows'),
        # 0x44: f4 sensor reg 0x19 = 59 - (4672 - sensor rows) / 100; f5 8 and f6 5000 as both 2x2 modes;
        # f8 readout length in line pairs: (rows + 54) / 2 as 0x5002
        (cell(0x44, m, 4), round(59 - (4672 - 2 * CROP_H) / 100), '0x44 f4 sensor reg 0x19'),
        (cell(0x44, m, 5), u16(cell(0x44, ref, 5)), '0x44 f5 (8 in 2x2 modes)'),
        (cell(0x44, m, 6), u16(cell(0x44, ref, 6)), '0x44 f6 (5000 in 2x2 modes)'),
        (cell(0x44, m, 8), (CROP_H + 54) // 2, '0x44 f8 readout length'),
    ]
    g = geometry_entry(m)
    out += [(g, 0x0101, 'S4 geometry binning 2x2'), (g + 2, (H_OFF - H_PAD + 6) // 4, 'S4 geometry H offset / 4'),
            (g + 6, V_OFF - V_PAD + 4, 'S4 geometry V offset')]
    return out


def patches():
    res = []
    for addr, new, note in changes():
        old = CP[addr - BASE:addr - BASE + (len(new) if isinstance(new, bytes) else 2)]
        new = new if isinstance(new, bytes) else struct.pack('<H', new)
        if old != new:
            res.append(dict(kind='S', addr=hex(addr), old=old.hex(), new=new.hex(), note=note, where='file'))
    return res


def record_diff(a, b):
    wa, wb = (struct.unpack('<%dH' % (len(r) // 2), r) for r in (a, b))
    return [(hex(2 * i), x, y) for i, (x, y) in enumerate(zip(wa, wb)) if x != y]


def main():
    p = patches()
    E.TIMING = 0x30                              # PAL timing rows, as the camera computes the stored record
    stock, _ = E.records('a7iv_602')
    new, log = E.records('a7iv_602', [(int(x['addr'], 16), bytes.fromhex(x['new'])) for x in p])
    assert not log and new[0xAE0][2] is None, log
    a, b = stock[0xAE0][1], new[0xAE0][1]
    for mid in stock:                            # no other mode may change
        assert mid == 0xAE0 or stock[mid][1] == new[mid][1], hex(mid)
    for row in record_diff(a, b):
        print('record', *row)
    design = dict(design=NAME, mode_id='0xae0',
                  note='LOCAL design (2026-12-13), not Arcane Lantern\'s: PAL 1080p 100p (0xae0) on the 2x2 column of 0x5004, centred '
                       '2338x1322 binned window (sensor 4676x2644, 1.5x crop). Based on Arcane Lantern\'s kit (https://github.com/ArcaneLantern), '
                       'GPL-3.0-only.',
                  window=dict(binned=[FULL_W, FULL_H], crop=[CROP_W, CROP_H], offset=[H_OFF, V_OFF]),
                  stored_record=dict(stock=a.hex(), new=b.hex()), patches=p)
    (HERE / 'designs' / f'{NAME}.json').write_text(json.dumps(design, indent=1) + '\n')
    head = ('/* Generated by experiments/pal-100p-bin2/scripts/gen.py (LOCAL design %s, 2026-12-13; not an Arcane Lantern design). Do not edit.\n'
            '   Based on Arcane Lantern\'s helper/readcheck.c and its site-header format (https://github.com/ArcaneLantern), GPL-3.0-only.\n'
            '   PAL 1080p 100p (drive mode 0xae0) with 2x2 binning from a centred 2338x1322 binned window. */' % NAME)
    n, offs = gen_sites.write(str(HERE / 'headers' / f'expected_sites_{NAME}.h'), NAME, p, a, b, '0xae0', head)
    print(f'{n} sites, {len(offs)} record bytes')


if __name__ == '__main__':
    main()
