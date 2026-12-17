"""Generate ae0bin2w_v1: PAL 1080p 100p (drive mode 0xae0) read out with 2x2 binning over the full sensor width.

The sensor uses the register-matrix column of 0x5002 (2x2, 3504x2336) with a centred V window of CROP_H rows. The
receiver takes the whole 3504-pixel line as 0x5002 does. The HD image record 0xbfa518 is replaced with one built by
sgc.py that scales 3504 x CROP_H to 1920x1080 (H 1.825, V 1.617: the picture is squeezed 1.129 horizontally).
Each changed table cell is written below with the rule it follows.

    .venv/bin/python experiments/pal-100p-bin2/scripts/gen2.py

Writes designs/ae0bin2w_v1.json and headers/expected_sites_ae0bin2w_v1.h. Local design based on Arcane Lantern's
kit and helper (https://github.com/ArcaneLantern), GPL-3.0-only.
"""
import json
import struct
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')] + [str(REPO / 'experiments/og-30p/scripts'),
                                                                               str(Path(__file__).resolve().parent)]
import emu_drvparam as E
import gen_sites
import sgc

NAME = sys.argv[1] if len(sys.argv) > 1 else 'ae0bin2w_v2'
CP = (REPO / 'firmware/CPAPP-B.BIN').read_bytes()
BASE = 0x108000
IDS = struct.unpack_from('<30I', CP, 0xC98330 - BASE)
TABLES = {0x14: (0xC983A8, 20), 0x18: (0xD95AA8, 38), 0x1C: (0xC99230, 28), 0x20: (0xD96394, 14),
          0x24: (0xC98600, 28), 0x28: (0xC98948, 12), 0x38: (0xD95F20, 38), 0x44: (0xD96538, 18)}
COLUMN_MAP = 0xFB401C
GEOMETRY = 0xC3DC7C - 12 * 20      # entries of {u32 mode id, u16 binning, u16 H offset / 4, u16, u16 V offset}
RECORD = 0xBFA518                  # HD image record of 0xae0 (selector 0x255988, sub 3)

FULL_H = 2336                      # 2x2-binned rows of 0x5002
CROP_H = int(sys.argv[2]) if len(sys.argv) > 2 else 1190   # v1 1746 crashed at 100p; v2 1190 keeps 3516 x 1198 x 100 = 421 Mpx/s,
                                   # the load of the custom firmware's 3.5K HD at 60p (its 100p/120p are hidden)
V_PAD = 4                          # 0x5002 pads
V_OFF = (FULL_H - CROP_H) // 2 // 2 * 2          # 294, even so the Bayer phase holds
PDAF = -(-2 * CROP_H // 48)        # 73: aux/PDAF rows, sensor rows / 48 rounded up (ae0bin2c_v1 used the same rule)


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
    """(address, new u16 or bytes, note) for every table cell that differs from stock 0xae0."""
    m, ref = 0xAE0, 0x5002
    voff = V_OFF - V_PAD + 4                    # 0x5004: 388 = 400 - 16 + 4; 0x5002: 0
    out = [
        (COLUMN_MAP + 4 * IDS.index(m), CP[COLUMN_MAP + 4 * IDS.index(ref) - BASE:][:4],
         'S0 register-matrix column of 0xae0 <- 0x5002 (2x2 full)'),
        (cell(0x14, m, 2), 0, '0x14 f2 H offset (full width)'),
        (cell(0x14, m, 3), voff, '0x14 f3 V offset'),
    ]
    # 0x18: receiver window as 0x5002 (f3 8, 6 + 6 + 3504 + 6 + 6; V lead-in 10, 4), active rows CROP_H
    for f in (3, 4, 5, 6, 7, 8, 12, 13, 14, 16):
        out.append((cell(0x18, m, f), u16(cell(0x18, ref, f)), '0x18 f%d as 0x5002' % f))
    out.append((cell(0x18, m, 15), CROP_H, '0x18 f15 active rows'))
    out += [
        (cell(0x1C, m, 3), 3, '0x1c f3 binning code (3 in 2x2)'),
        (cell(0x1C, m, 4), 3, '0x1c f4 binning code'),
        (cell(0x20, m, 1), u16(cell(0x20, ref, 1)), '0x20 f1 (514 in 2x2 modes)'),
        (cell(0x20, m, 3), 0, '0x20 f3 LC H offset (full width)'),
        (cell(0x20, m, 4), 2 * voff + 1, '0x20 f4 LC V offset: 2 x V + 1 (0x5002 1, 0x5004 777)'),
        (cell(0x20, m, 6), 2 * voff + 1 + 18, '0x20 f6: f4 + 18 as 0x5002'),
        (cell(0x24, m, 0), u16(cell(0x24, ref, 0)), '0x24 f0 (2 in 2x2 modes)'),
        (cell(0x24, m, 2), u16(cell(0x24, ref, 2)), '0x24 f2 binning 2x2'),
        (cell(0x28, m, 4), sgc.target(CROP_H, PDAF, voff)['rdw'] // 2, '0x28 f4 = record read width / 2 (ae0 1184 = 2368 / 2)'),
        (cell(0x38, m, 9), u16(cell(0x38, ref, 9)), '0x38 f9 (22 in 2x2 modes)'),
        (cell(0x38, m, 13), PDAF, '0x38 f13 aux/PDAF rows'),
        (cell(0x44, m, 4), round(59 - (4672 - 2 * CROP_H) / 100), '0x44 f4 sensor reg 0x19 = 59 - (4672 - rows) / 100'),
        (cell(0x44, m, 5), u16(cell(0x44, ref, 5)), '0x44 f5 (8 in 2x2 modes)'),
        (cell(0x44, m, 6), u16(cell(0x44, ref, 6)), '0x44 f6 (5000 in 2x2 modes)'),
        (cell(0x44, m, 8), (CROP_H + 54) // 2, '0x44 f8 readout length (rows + 54) / 2 as 0x5002'),
    ]
    g = geometry_entry(m)
    out += [(g, 0x0101, 'S4 geometry binning 2x2'), (g + 2, 0, 'S4 geometry H offset / 4'), (g + 6, voff, 'S4 geometry V offset')]
    return out


def patches():
    res = []
    for addr, new, note in changes():
        old = CP[addr - BASE:addr - BASE + (len(new) if isinstance(new, bytes) else 2)]
        new = new if isinstance(new, bytes) else struct.pack('<H', new)
        if old != new:
            res.append(dict(kind='S', addr=hex(addr), old=old.hex(), new=new.hex(), note=note, where='file'))
    if 'norec' in sys.argv[3:]:                  # bisect: sensor tables only, stock image record
        return res
    rec, _ = sgc.build(sgc.target(CROP_H, PDAF, V_OFF - V_PAD + 4))
    for arg in sys.argv[3:]:                     # bisect: 'lo=0x400' keeps the new words from 0x400 on, 'hi=0x400' those below
        if arg[:3] in ('lo=', 'hi='):
            cut, old = int(arg[3:], 16), CP[RECORD - BASE:RECORD - BASE + len(rec)]
            rec = rec[:cut] + old[cut:] if arg[:3] == 'hi=' else old[:cut] + rec[cut:]
    res.append(dict(kind='R', addr=hex(RECORD), old=CP[RECORD - BASE:RECORD - BASE + len(rec)].hex(), new=rec.hex(),
                    note='HD image record of 0xae0: 3504x%d (2x2) -> 1920x1080, built by scripts/sgc.py' % CROP_H, where='file'))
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
                  note='LOCAL design (2026-12-13), not Arcane Lantern\'s: PAL 1080p 100p (0xae0) on the 2x2 column of 0x5002, full '
                       'width 3504 x %d binned rows (V offset %d), image record scaled to 1920x1080 (squeezed 1.129 horizontally). '
                       'Record fitted from stock records and the full-width record of Erlla\'s sony-a7m4-custom-firmware v0.1.5. '
                       'Based on Arcane Lantern\'s kit (https://github.com/ArcaneLantern), GPL-3.0-only.' % (CROP_H, V_OFF),
                  window=dict(binned=[3504, CROP_H], offset=[0, V_OFF]),
                  stored_record=dict(stock=a.hex(), new=b.hex()), patches=p)
    (HERE / 'designs' / f'{NAME}.json').write_text(json.dumps(design, indent=1) + '\n')
    head = ('/* Generated by experiments/pal-100p-bin2/scripts/gen2.py (LOCAL design %s, 2026-12-13; not an Arcane Lantern design). Do not edit.\n'
            '   Based on Arcane Lantern\'s helper/readcheck.c and its site-header format (https://github.com/ArcaneLantern), GPL-3.0-only.\n'
            '   PAL 1080p 100p (drive mode 0xae0) with 2x2 binning over the full width, 3504x%d scaled to 1920x1080. */' % (NAME, CROP_H))
    n, offs = gen_sites.write(str(HERE / 'headers' / f'expected_sites_{NAME}.h'), NAME, p, a, b, '0xae0', head)
    print(f'{n} sites, {len(offs)} record bytes')


if __name__ == '__main__':
    main()
