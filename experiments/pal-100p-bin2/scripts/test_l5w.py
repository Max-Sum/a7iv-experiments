"""Run the built ae0bin2w_v1 helpers (levels 5, 6, 8) in Unicorn against the 6.02 CP image with PAL and NTSC records.

    .venv/bin/python experiments/pal-100p-bin2/scripts/test_l5.py
"""
import json
import struct
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import emu_drvparam as emu2
import emu_helper as EH

X = REPO / 'experiments/pal-100p-bin2'
NAME = sys.argv[1] if len(sys.argv) > 1 else 'ae0bin2w_v1'
cp = (REPO / 'firmware/CPAPP-B.BIN').read_bytes()
lib = lambda L: str(X / 'libs' / f'libJit_level{L}_{NAME}.so')
recs = {}
for fam, t in (('NTSC', 0x2C), ('PAL', 0x30)):
    emu2.TIMING = t
    st, _ = emu2.records('a7iv_602')
    recs[fam] = {m: v[1] for m, v in st.items()}
d = json.loads((X / 'designs' / f'{NAME}.json').read_text())
exp = {}
for p in d['patches']:
    a, o, n = int(p['addr'], 16), bytes.fromhex(p['old']), bytes.fromhex(p['new'])
    exp.update({a + k: (o[k], n[k]) for k in range(len(o)) if o[k] != n[k]})
idx = struct.unpack_from('<30I', cp, EH.IDS - EH.CP_BASE).index(0xAE0)
st, nw = (bytes.fromhex(d['stored_record'][k]) for k in ('stock', 'new'))
exp.update({EH.RECS + idx * EH.REC + k: (st[k], nw[k]) for k in range(EH.REC) if st[k] != nw[k]})
res = []


def ok(c, msg):
    res.append(c)
    print(('PASS ' if c else 'FAIL ') + msg)


m = EH.CP(cp, recs['PAL'])
r = EH.Run(lib(5), 5, cp=m).go()
t = r.text()
ok(not r.bad and 'DONE: all %d sites hold' % (len(json.loads((X / 'designs' / f'{NAME}.json').read_text())['patches']) + 1) + '' in t and m.changed() == exp, 'L5 on PAL: DONE, exactly %d bytes changed' % len(exp))
r = EH.Run(lib(5), 5, cp=m).go()
ok('NOTHING TO DO' in r.text() and m.changed() == exp, 'L5 again: nothing to do')
before = m.changed()
r = EH.Run(lib(8), 8, cp=m).go()
ok(not r.bad and m.changed() == before, 'L8 read-only: nothing written')
r = EH.Run(lib(6), 6, cp=m).go()
ok('DONE' in r.text() and m.changed() == {}, 'L6: byte for byte stock')
m2 = EH.CP(cp, recs['NTSC'])
r = EH.Run(lib(5), 5, cp=m2).go()
ok(m2.changed() == {} and 'DONE' not in r.text().replace('NOT DONE', ''), 'L5 on NTSC: refuses, nothing written')
m3 = EH.CP(cp, recs['PAL'])
r = EH.Run(lib(5), 5, cp=m3, lose_write=3).go()
ok(m3.changed() == {} and 'NOT DONE' in r.text(), 'a lost write: everything put back')
print('ALL PASS' if all(res) else 'SOME FAILED', sum(res), '/', len(res))
sys.exit(0 if all(res) else 1)
