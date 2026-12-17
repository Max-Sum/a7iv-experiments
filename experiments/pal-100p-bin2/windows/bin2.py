# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Local runner, changed from pal-100p-10bit/windows/presets/preset.py: 2x2-binned centred readout for PAL HD 100p.
"""PAL HD 100p with 2x2 binning. RAM only; a cold boot restores stock.

    python bin2.py test            simulated sessions, no camera
    python bin2.py W               full-width 2x2 (ae0bin2w_v2, 3504x1190, squeezed 1.66; load test) + 4:2:2 10-bit
                                   (ae0bin2w_v1, 3504x1746, crashed the camera at 100p on 2026-12-13)
    python bin2.py WS              undo W: stock readout + 4:2:0 8-bit
    python bin2.py Wcheck          read-only: level 8 of ae0bin2w_v2 and level 18
    python bin2.py B / BS          bisect: W's sensor tables with the stock image record (ae0bin2ws_v1) / undo
    python bin2.py HA / HB         bisect the image record: new words below / from 0x400 (HAS / HBS undo)
    python bin2.py E / F / S       centred 2x2 window (ae0bin2c_v1) + 4:2:2 10-bit / 4:2:0 8-bit / undo
    python bin2.py check           read-only: level 8 of ae0bin2c_v1 and level 18

Run from the kit's CT6_memory_read_check folder. Start from a cold-booted camera: the 12-bit HQ presets patch the same cells.
"""
import argparse
import json
import re
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
SENSOR, WIDE, BISECT, ENCODER = 'ae0bin2c_v1', 'ae0bin2w_v2', 'ae0bin2ws_v1', 'hd100pal422_v2'
HALF_A, HALF_B = 'ae0bin2wa_v1', 'ae0bin2wb_v1'
PRESETS = {'E': (SENSOR, 5, 19, '2x2 readout, 4:2:2 10-bit'), 'F': (SENSOR, 5, 20, '2x2 readout, 4:2:0 8-bit'),
           'S': (SENSOR, 6, 20, 'stock'), 'W': (WIDE, 5, 19, 'full-width 2x2 readout, 4:2:2 10-bit'),
           'WS': (WIDE, 6, 20, 'stock'), 'B': (BISECT, 5, 19, 'full-width 2x2 tables, stock image record, 4:2:2 10-bit'),
           'BS': (BISECT, 6, 20, 'stock'),
           'HA': (HALF_A, 5, 19, 'W tables, image record words below 0x400 new'), 'HAS': (HALF_A, 6, 20, 'stock'),
           'HB': (HALF_B, 5, 19, 'W tables, image record words from 0x400 new'), 'HBS': (HALF_B, 6, 20, 'stock')}


def load_runner():
    """Import ct6_level1_run with its level 5/6 DONE line accepting any site count (the designs have 25 and 30 sites)."""
    path = HERE / 'ct6_level1_run.py'
    src = re.sub(r'DONE: all \(\?:[0-9|]+\) sites', r'DONE: all \\d+ sites', path.read_text(encoding='utf-8'))
    mod = types.ModuleType('ct6_level1_run')
    mod.__file__ = str(path)
    sys.modules['ct6_level1_run'] = mod
    exec(compile(src, str(path), 'exec'), mod.__dict__)
    return mod


def main():
    arg = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    arg.add_argument('preset', choices=[*PRESETS, 'test', 'check', 'Wcheck'])
    args = arg.parse_args()
    print('HD100 PAL 2x2 | Arcane Lantern https://github.com/ArcaneLantern | local runner', flush=True)
    sys.path.insert(0, str(HERE))
    load_runner()
    import open_gate_apply as kit
    c, r, session = kit.one_session_modules()
    pins = json.loads((HERE / 'bin2pins.json').read_text())
    for design in (SENSOR, WIDE, BISECT, HALF_A, HALF_B, ENCODER):
        r.DESIGN_LIBS[design] = {int(k): tuple(v) for k, v in pins[design].items()}

    def plan(key):
        sensor, s, e, _ = PRESETS[key]
        return [(s, sensor, pins[sensor][str(s)][1], 'level56', '2x2 readout' if s == 5 else 'stock readout'),
                (e, ENCODER, pins[ENCODER][str(e)][1], 'level1920', '422 10-bit' if e == 19 else '420 8-bit')]

    for key in (PRESETS if args.preset in ('test', 'check', 'Wcheck') else [args.preset]):
        steps = plan(key)
        kit.check_libraries(steps)
        ad = session.DesignAdapter(r, c)
        good, bad = session.selftest(steps, session.libraries(steps, ad), ad)
        if bad:
            raise SystemExit('\n'.join(map(str, bad)))
        print(key, PRESETS[key][3], len(good), 'simulation checks passed', flush=True)
    if args.preset == 'test':
        return
    if kit.usb_state() != 'drive':
        raise SystemExit('Connect one ILCE-7M4 6.02 in USB Mass Storage mode.')
    if args.preset in ('check', 'Wcheck'):
        import subprocess
        for level in (8, 18):
            subprocess.run([sys.executable, '-B', str(HERE / 'bin2probe.py'), str(level), WIDE if args.preset == 'Wcheck' else SENSOR],
                           check=True)
        return
    print('PAL / Movie / XAVC S HD / 100p 100M / Proxy OFF. Keep power connected.', flush=True)
    try:
        kit.one_session_apply(plan(args.preset), '6.02', 'PAL', kit.last_result_sha())
    except BaseException:
        print('Incomplete. Do not record. Cold boot before retrying.', flush=True)
        raise
    print('Verified writes:', PRESETS[args.preset][3], flush=True)


if __name__ == '__main__':
    main()
