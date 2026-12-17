REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import sys
import emu_helper as EH

AV = open(f'{REPO}/firmware/av-cam.image.bin', 'rb').read()

class Run29(EH.Run):
    def on_svc(self, uc, intno, _):
        nr = self.x(8)
        a = [self.x(i) for i in range(6)]
        if nr == 222 and a[3] & 0x10:
            va, ln, fd, off = a[0], a[1], a[4], a[5]
            f = self.fds.get(fd)
            if not f or f[0] != '/dev/mem' or not (EH.AVCAM_PHYS <= off and off + ln <= EH.AVCAM_PHYS + len(self.av)):
                self.bad = 'fixed mmap %#x' % off
                self.ret(-1)
                return
            uc.mem_write(va, bytes(self.av[off - EH.AVCAM_PHYS:off - EH.AVCAM_PHYS + ln]))
            self.maps[va] = (off, ln, 'av')
            self.ret(va)
            return
        if nr == 215:
            lo, hi = a[0], a[0] + a[1]
            for va in [v for v, (p, l, k) in self.maps.items() if k == 'av' and lo <= v < hi]:
                p, l, k = self.maps.pop(va)
                self.av[p - EH.AVCAM_PHYS:p - EH.AVCAM_PHYS + l] = uc.mem_read(va, l)
            self.maps.pop(a[0], None)
            self.ret(0)
            return
        return super().on_svc(uc, intno, _)

res = []
def ok(c, m):
    res.append(c)
    print(('PASS ' if c else 'FAIL ') + m)

def run(name, lv, av):
    r = Run29(f'libJit_level{lv}_{name}.so', lv, av=av, files={'/proc/cpuinfo': b'processor : 0\n'}).go()
    return r, bytes(r.av)

for name, code_page, site, new_hex in [
    ('pb8fmt_v1',  0x20f000, 0x20fc08, '28018052'),
    ('pb8meta_v1', 0x233000, 0x233094, '1f2003d5'),
]:
    want = bytearray(AV)
    want[site:site + 4] = bytes.fromhex(new_hex)
    want = bytes(want)

    r, a = run(name, 29, AV)
    ok(not r.bad and 'DONE: every site' in r.text() and a == want, f'{name} L29 on stock: DONE, 1 word changed')

    r2, a2 = run(name, 29, a)
    ok(a2 == want and 'NOTHING TO DO' in r2.text(), f'{name} L29 again: nothing to do')

    r3, a3 = run(name, 30, a)
    ok(a3 == AV and 'DONE' in r3.text(), f'{name} L30: stock byte for byte')

    bad = bytearray(AV); bad[0xbaceec] ^= 1
    r4, a4 = run(name, 29, bytes(bad))
    ok(a4 == bytes(bad) and 'nothing is written' in r4.text(), f'{name} L29 guard mismatch: refused')

    bad = bytearray(AV); bad[code_page + 0x10] ^= 1
    r5, a5 = run(name, 29, bytes(bad))
    ok(a5 == bytes(bad) and 'nothing is written' in r5.text(), f'{name} L29 code-page mismatch: refused')

    bad = bytearray(AV); bad[site:site + 4] = b'\0' * 4
    r6, a6 = run(name, 29, bytes(bad))
    ok(a6 == bytes(bad) and 'neither' in r6.text(), f'{name} L29 unexpected site bytes: refused')

print('ALL PASS' if all(res) else 'SOME FAILED', sum(res), '/', len(res))
if not all(res):
    sys.exit(1)
