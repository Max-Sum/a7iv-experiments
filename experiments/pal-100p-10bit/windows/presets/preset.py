# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""Local HD100 presets based on Arcane Lantern CT6. No flash or startup changes."""
from pathlib import Path
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / 'a7iv-open-gate-test/windows/tools/camera_tests/CT6_memory_read_check'
SENSOR = 'ae0c8pal_v1'
ENCODER = 'hd100pal422_v2'
SENSOR_PINS = {
    5:'c8d58269535f8d9949448c72bc5e55d83fd4fe053d52ae473e64dfa033349de2',
    6:'030137f47be54ad481ebfa64e799949d396a5f13ba902386edca9a22bede573f',
    8:'8065ae9858a3ae602e498a54ed27ad8b79fce5abc860a2468f39838fab60bef6',
}
PRESETS = {'A':(False,False), 'B':(False,True), 'C':(True,False), 'D':(True,True)}
LABEL = {'A':'Stock 8-bit', 'B':'10-bit', 'C':'HQ readout / 8-bit control', 'D':'HQ 10-bit'}


def steps(key, pins):
    hq, ten = PRESETS[key]
    s, e = (5 if hq else 6), (19 if ten else 20)
    return [(s,SENSOR,SENSOR_PINS[s],'level56','12-bit type' if hq else 'stock readout'),
            (e,ENCODER,pins[e][1],'level1920','422 10-bit' if ten else '420 8-bit')]


def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('preset',choices=[*PRESETS,'test','check'])
    arg.add_argument('--kit',type=Path,default=KIT)
    args=arg.parse_args()
    print('HD100 PAL | Arcane Lantern https://github.com/ArcaneLantern | local presets',flush=True)
    folder=args.kit.resolve()
    sys.path.insert(0,str(folder))
    import open_gate_apply as kit
    c,r,session=kit.one_session_modules()
    pins={int(k):tuple(v) for k,v in json.loads((HERE/'hd100pins_v2.json').read_text())[ENCODER].items()}
    r.DESIGN_LIBS[ENCODER]=pins
    r.DESIGN_LIBS.setdefault(SENSOR,{level:(f'libJit_level{level}_{SENSOR}.so',sha) for level,sha in SENSOR_PINS.items()})
    for level,sha in SENSOR_PINS.items():
        if r.DESIGN_LIBS[SENSOR][level][1]!=sha:
            raise SystemExit('Unexpected sensor helper')
    for key in (PRESETS if args.preset in ('test','check') else [args.preset]):
        plan=steps(key,pins)
        kit.check_libraries(plan)
        ad=session.DesignAdapter(r,c)
        libs=session.libraries(plan,ad)
        good,bad=session.selftest(plan,libs,ad)
        if bad: raise SystemExit(str(bad))
        print(key,LABEL[key],len(good),'simulation checks passed',flush=True)
    if args.preset=='test': return
    if kit.usb_state()!='drive': raise SystemExit('Connect one ILCE-7M4 6.02 in USB Mass Storage mode.')
    if args.preset=='check':
        import subprocess
        for level,name in [(8,SENSOR),(18,ENCODER)]:
            subprocess.run([sys.executable,'-B',str(HERE/'probe.py'),str(folder),str(level)],check=True)
        return
    print('PAL / Movie / XAVC S HD / 100p 100M / Proxy OFF. Keep power connected.',flush=True)
    try:
        kit.one_session_apply(plan,'6.02','PAL',kit.last_result_sha())
    except BaseException:
        print('Incomplete. Do not record. Cold boot before retrying.',flush=True)
        raise
    print('Verified writes:',LABEL[args.preset],flush=True)


if __name__=='__main__': main()
