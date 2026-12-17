# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Local PAL HD encoder experiment based on Arcane Lantern's CT6 runner.
import json,sys
from pathlib import Path
import open_gate_apply as a
c,R,o=a.one_session_modules()
name='hd100pal422_v2'
pins=json.loads(Path(__file__).with_name('hd100pins_v2.json').read_text())[name]
R.DESIGN_LIBS[name]={int(k):tuple(v) for k,v in pins.items()}
level={'read':18,'apply':19,'restore':20}[sys.argv[1]]
args=['--selftest'] if sys.argv[2:]==['test'] else []
if not args:
    if sys.argv[2:]!=['live']: raise SystemExit('choose test or live')
    args=['--go','--firmware-shown','6.02','--library-sha256',pins[str(level)][1]]
    clear=a.last_result_sha()
    if clear: args+=['--clear-result',clear]
print('Local HD100 experiment based on Arcane Lantern https://github.com/ArcaneLantern')
sys.argv=['ct6_level1_run.py','--level',str(level),'--design',name]+args
R.main()
