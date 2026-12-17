REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import sys
import emu_helper as EH

AV = open(f'{REPO}/firmware/av-cam.carved.bin', 'rb').read()
LM = open(f'{REPO}/firmware/libmpr.so', 'rb').read()
LM0 = LM.ljust(EH.pg(len(LM)), b'\0')

want = bytearray(LM0)
want[0x10cda8:0x10cdac] = bytes.fromhex('68fbff54')
want[0x22578c:0x225790] = bytes.fromhex('02110054')
want[0x225b6c:0x225b70] = bytes.fromhex('220a0054')
want[0x225bb0:0x225bb4] = bytes.fromhex('a2020054')
want = bytes(want)

res = []
def ok(c, m):
    res.append(c)
    print(('PASS ' if c else 'FAIL ') + m)

def run(l, lm):
    r = EH.Run('libJit_level%d_pball_v2.so' % l, l, av=AV, lm=lm).go()
    return r, r.lm_now(), bytes(r.av)

r, m, a = run(18, LM0)
ok(not r.bad and m == LM0 and a == AV, 'L18 read-only on stock')

r, m, a = run(19, LM0)
ok(not r.bad and 'DONE' in r.text() and 'NOT DONE' not in r.text() and m == want and a == AV, 'L19 on stock: exactly the 4 sites')

r2, m2, _ = run(19, m)
ok(m2 == want and 'NOTHING' in r2.text(), 'L19 again: nothing to do')

r3, m3, _ = run(20, m)
ok(m3 == LM0 and 'DONE' in r3.text(), 'L20: stock again')

r5 = EH.Run('libJit_level19_pball_v2.so', 19, av=AV, lm=LM0, lose_write=4).go()
ok(r5.lm_now() == LM0 and 'NOT DONE' in r5.text(), 'L19 with 4th write lost: rolled back to stock')

print('ALL PASS' if all(res) else 'SOME FAILED', sum(res), '/', len(res))
if not all(res):
    sys.exit(1)
