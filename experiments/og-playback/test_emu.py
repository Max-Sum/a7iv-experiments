#!/usr/bin/env python3
"""Unicorn emulation test suite for ogpb_lm_v1 (L18/19/20), ogpb_fmt_v1 (L29/30), ogpb_meta_v1 (L29/30), and ogpb_reg_v1 (L18/19/20)."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
import emu_helper as EH

AV_FULL = open(f'{REPO}/firmware/av-cam.image.bin', 'rb').read()
AV_CARVED = open(f'{REPO}/firmware/av-cam.carved.bin', 'rb').read()
LM = open(f'{REPO}/firmware/libmpr.so', 'rb').read()
LM0 = LM.ljust(EH.pg(len(LM)), b'\0')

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

def lib(name):
    return os.path.join(BASE, 'libs', name)

# ---- 1. Test ogpb_lm_v1 (level 18/19/20) ----
r = EH.Run(lib('libJit_level18_ogpb_lm_v1.so'), 18, av=AV_CARVED, lm=LM0).go()
ok(not r.bad and r.lm_now() == LM0 and bytes(r.av) == AV_CARVED, 'ogpb_lm_v1 L18 read-only on stock')

r = EH.Run(lib('libJit_level19_ogpb_lm_v1.so'), 19, av=AV_CARVED, lm=LM0).go()
patched_lm = r.lm_now()
ok(not r.bad and 'DONE' in r.text() and 'NOT DONE' not in r.text() and patched_lm != LM0 and bytes(r.av) == AV_CARVED,
   'ogpb_lm_v1 L19 apply on stock')

r2 = EH.Run(lib('libJit_level19_ogpb_lm_v1.so'), 19, av=AV_CARVED, lm=patched_lm).go()
ok(r2.lm_now() == patched_lm and 'NOTHING' in r2.text(), 'ogpb_lm_v1 L19 idempotent')

r3 = EH.Run(lib('libJit_level20_ogpb_lm_v1.so'), 20, av=AV_CARVED, lm=patched_lm).go()
ok(r3.lm_now() == LM0 and 'DONE' in r3.text(), 'ogpb_lm_v1 L20 undo -> byte-for-byte stock')

bad_lm = bytearray(LM0); bad_lm[0x225b50] ^= 0xff
r4 = EH.Run(lib('libJit_level19_ogpb_lm_v1.so'), 19, av=AV_CARVED, lm=bytes(bad_lm)).go()
ok(r4.lm_now() == bytes(bad_lm) and 'nothing is written' in r4.text(), 'ogpb_lm_v1 L19 guard mismatch refused')

r5 = EH.Run(lib('libJit_level19_ogpb_lm_v1.so'), 19, av=AV_CARVED, lm=LM0, lose_write=5).go()
ok(r5.lm_now() == LM0 and 'NOT DONE' in r5.text(), 'ogpb_lm_v1 L19 partial write rollback -> stock')

# ---- 2. Test ogpb_fmt_v1 & ogpb_meta_v1 (level 29/30) ----
for name, code_page, first_site in [
    ('ogpb_fmt_v1',  0x20f000, 0x20fbc8),
    ('ogpb_meta_v1', 0x233000, 0x233094),
]:
    r = Run29(lib(f'libJit_level29_{name}.so'), 29, av=AV_FULL, files={'/proc/cpuinfo': b'processor : 0\n'}).go()
    patched_av = bytes(r.av)
    ok(not r.bad and 'DONE: every site' in r.text() and patched_av != AV_FULL, f'{name} L29 apply on stock')

    r2 = Run29(lib(f'libJit_level29_{name}.so'), 29, av=patched_av, files={'/proc/cpuinfo': b'processor : 0\n'}).go()
    ok(bytes(r2.av) == patched_av and 'NOTHING TO DO' in r2.text(), f'{name} L29 idempotent')

    r3 = Run29(lib(f'libJit_level30_{name}.so'), 30, av=patched_av, files={'/proc/cpuinfo': b'processor : 0\n'}).go()
    ok(bytes(r3.av) == AV_FULL and 'DONE' in r3.text(), f'{name} L30 undo -> byte-for-byte stock')

    bad = bytearray(AV_FULL); bad[0xbaceec] ^= 1
    r4 = Run29(lib(f'libJit_level29_{name}.so'), 29, av=bytes(bad), files={'/proc/cpuinfo': b'processor : 0\n'}).go()
    ok(bytes(r4.av) == bytes(bad) and 'nothing is written' in r4.text(), f'{name} L29 data guard mismatch refused')

    bad = bytearray(AV_FULL); bad[code_page + 0x10] ^= 1
    r5 = Run29(lib(f'libJit_level29_{name}.so'), 29, av=bytes(bad), files={'/proc/cpuinfo': b'processor : 0\n'}).go()
    ok(bytes(r5.av) == bytes(bad) and 'nothing is written' in r5.text(), f'{name} L29 code page mismatch refused')

    bad = bytearray(AV_FULL); bad[first_site:first_site + 4] = b'\0' * 4
    r6 = Run29(lib(f'libJit_level29_{name}.so'), 29, av=bytes(bad), files={'/proc/cpuinfo': b'processor : 0\n'}).go()
    ok(bytes(r6.av) == bytes(bad) and 'neither' in r6.text(), f'{name} L29 unexpected site bytes refused')

# ---- 3. Test ogpb_reg_v1 (appFw.so, level 18/19/20) ----
APP = open(f'{REPO}/firmware/appFw.so', 'rb').read()
APP_OFF = 0x2e2a000
APP_STOCK = APP[APP_OFF:APP_OFF + 0x1000]
APP_MAPS = f'{EH.LM_AT:x}-{EH.LM_AT + 0x3000000:x} r-xp 00000000 00:00 0 /usr/lib/appFw.so\n'.encode()

def run_app(so, level, page_bytes, lose_write=None):
    r = EH.Run(so, level, av=AV_CARVED, lm=None, files={'/proc/self/maps': APP_MAPS}, lose_write=lose_write)
    r.lm_len = 0x3000000
    r.uc.mem_map(EH.LM_AT + APP_OFF, 0x1000)
    r.uc.mem_write(EH.LM_AT + APP_OFF, page_bytes)
    r.go()
    return r, bytes(r.uc.mem_read(EH.LM_AT + APP_OFF, 0x1000))

r, now = run_app(lib('libJit_level18_ogpb_reg_v1.so'), 18, APP_STOCK)
ok(not r.bad and now == APP_STOCK and bytes(r.av) == AV_CARVED and 'READY' in r.text(), 'ogpb_reg_v1 L18 read-only on stock')

r, patched_app = run_app(lib('libJit_level19_ogpb_reg_v1.so'), 19, APP_STOCK)
ok(not r.bad and 'DONE' in r.text() and 'NOT DONE' not in r.text() and patched_app != APP_STOCK and bytes(r.av) == AV_CARVED,
   'ogpb_reg_v1 L19 apply on stock')

r2, now2 = run_app(lib('libJit_level19_ogpb_reg_v1.so'), 19, patched_app)
ok(now2 == patched_app and 'NOTHING' in r2.text(), 'ogpb_reg_v1 L19 idempotent')

r3, now3 = run_app(lib('libJit_level20_ogpb_reg_v1.so'), 20, patched_app)
ok(now3 == APP_STOCK and 'DONE' in r3.text(), 'ogpb_reg_v1 L20 undo -> byte-for-byte stock')

bad_app = bytearray(APP_STOCK); bad_app[0x288] ^= 0xff
r4, now4 = run_app(lib('libJit_level19_ogpb_reg_v1.so'), 19, bytes(bad_app))
ok(now4 == bytes(bad_app) and 'nothing is written' in r4.text(), 'ogpb_reg_v1 L19 guard mismatch refused')

r5, now5 = run_app(lib('libJit_level19_ogpb_reg_v1.so'), 19, APP_STOCK, lose_write=2)
ok(now5 == APP_STOCK and 'NOT DONE' in r5.text(), 'ogpb_reg_v1 L19 partial write rollback -> stock')

print('ALL PASS' if all(res) else 'SOME FAILED', sum(res), '/', len(res))
if not all(res):
    sys.exit(1)
