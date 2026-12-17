REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import sys
import emu_helper as EH

AV = open(f'{REPO}/firmware/av-cam.carved.bin', 'rb').read()
LM = open(f'{REPO}/firmware/libmpr.so', 'rb').read()
LM0 = LM.ljust(EH.pg(len(LM)), b'\0')

want = bytearray(LM0)
want[0x22578c:0x225790] = bytes.fromhex('02110054')
want = bytes(want)

pb57 = bytearray(LM0)
pb57[0x10cda0:0x10cda4] = bytes.fromhex('00d08252')
pb57 = bytes(pb57)

pb57_and_prof = bytearray(pb57)
pb57_and_prof[0x22578c:0x225790] = bytes.fromhex('02110054')
pb57_and_prof = bytes(pb57_and_prof)

pb4992 = bytearray(LM0)
pb4992[0x10cda0:0x10cda4] = bytes.fromhex('00708252')
pb4992[0x10cdac:0x10cdb0] = bytes.fromhex('2c000014')
pb4992 = bytes(pb4992)

pb4992_and_prof = bytearray(pb4992)
pb4992_and_prof[0x22578c:0x225790] = bytes.fromhex('02110054')
pb4992_and_prof = bytes(pb4992_and_prof)

bad_guard = bytearray(LM0)
bad_guard[0x225770] ^= 0xff
bad_guard = bytes(bad_guard)

res = []
def ok(c, m):
    res.append(c)
    print(('PASS ' if c else 'FAIL ') + m)

def run(l, lm):
    r = EH.Run('libJit_level%d_pbprof_v1.so' % l, l, av=AV, lm=lm).go()
    return r, r.lm_now(), bytes(r.av)

r, m, a = run(18, LM0)
ok(not r.bad and m == LM0 and a == AV, 'L18 read-only on stock')

r, m, a = run(19, LM0)
ok(not r.bad and 'DONE' in r.text() and 'NOT DONE' not in r.text() and m == want and a == AV, 'L19 on stock: exactly 0x22578c')

r2, m2, _ = run(19, m)
ok(m2 == want and 'NOTHING' in r2.text(), 'L19 again: nothing to do')

r3, m3, _ = run(20, m)
ok(m3 == LM0 and 'DONE' in r3.text(), 'L20: stock again')

r4, m4, _ = run(19, pb57)
ok(not r4.bad and 'DONE' in r4.text() and m4 == pb57_and_prof, 'L19 composes cleanly with pb57map_v1')

r5, m5, _ = run(19, pb4992)
ok(not r5.bad and 'DONE' in r5.text() and m5 == pb4992_and_prof, 'L19 composes cleanly with pb4992_v1')

r6, m6, _ = run(19, bad_guard)
ok(m6 == bad_guard and 'nothing is written' in r6.text(), 'L19 with guard mismatch: refused, nothing written')

print('ALL PASS' if all(res) else 'SOME FAILED', sum(res), '/', len(res))
if not all(res):
    sys.exit(1)
