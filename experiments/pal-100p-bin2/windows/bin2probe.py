# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Local read-only probe for bin2.py, based on Arcane Lantern CT6: level 8 (sensor) or level 18 (encoder).
import json
import sys
from bin2 import HERE, SENSOR, WIDE, ENCODER, load_runner

level = int(sys.argv[1])
sensor = sys.argv[2] if len(sys.argv) > 2 else SENSOR
if sensor not in (SENSOR, WIDE):
    raise SystemExit('unknown design')
if level not in (8, 18):
    raise SystemExit('Read only')
sys.path.insert(0, str(HERE))
load_runner()
import open_gate_apply as kit
_, r, _ = kit.one_session_modules()
pins = json.loads((HERE / 'bin2pins.json').read_text())
for design in (sensor, ENCODER):
    r.DESIGN_LIBS[design] = {int(k): tuple(v) for k, v in pins[design].items()}
name = sensor if level == 8 else ENCODER
sys.argv = ['ct6_level1_run.py', '--level', str(level), '--design', name, '--go', '--firmware-shown', '6.02',
            '--library-sha256', r.DESIGN_LIBS[name][level][1]]
clear = kit.last_result_sha()
if clear:
    sys.argv += ['--clear-result', clear]
r.main()
