# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Local read-only probe based on Arcane Lantern CT6.
from preset import SENSOR,ENCODER,HERE,SENSOR_PINS
import json,sys
sys.path.insert(0,sys.argv[1])
import open_gate_apply as kit
_,r,_=kit.one_session_modules()
level=int(sys.argv[2])
if level not in (8,18): raise SystemExit('Read only')
name=SENSOR if level==8 else ENCODER
r.DESIGN_LIBS.setdefault(SENSOR,{l:(f'libJit_level{l}_{SENSOR}.so',s) for l,s in SENSOR_PINS.items()})
r.DESIGN_LIBS[ENCODER]={int(k):tuple(v) for k,v in json.loads((HERE/'hd100pins_v2.json').read_text())[ENCODER].items()}
sha=SENSOR_PINS[8] if level==8 else r.DESIGN_LIBS[name][level][1]
sys.argv=['ct6_level1_run.py','--level',str(level),'--design',name,'--go','--firmware-shown','6.02','--library-sha256',sha]
clear=kit.last_result_sha()
if clear: sys.argv.extend(['--clear-result',clear])
r.main()
