"""Replay stock selector and S4K setting writes. Stop at the shutdown boundary."""
import json
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm64_const as reg
from gen import HERE, REPO

version = sys.argv[1] if len(sys.argv) > 1 else 'v2'
design = json.loads((HERE / 'designs' / f'fpsswitch_{version}.json').read_text())
app = (REPO / 'firmware/appFw.so').read_bytes()
u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
u.mem_map(0, 0x50bc000)
u.mem_write(0, app[:0x50bc000])
for p in design['patches']:
    u.mem_write(int(p['va'], 16), bytes.fromhex(p['new']))
NT, FMT, FPS = 0x8003548, 0x7feaed0, 0x7feaf70
OBJ, STACK = 0x10000800, 0x10004000
u.mem_map(0x7fc0000, 0x80000)
u.mem_map(0x8f5f000, 4096)
u.mem_map(0x10000000, 0x4000)
u.mem_write(OBJ, struct.pack('<Q', OBJ+8))
events = []


def word(a):
    return int.from_bytes(u.mem_read(a, 4), 'little')


def put(a, v):
    u.mem_write(a, struct.pack('<I', v))


def trace(mu, pc, size, _):
    if pc == 0x276ba40:
        assert mu.reg_read(reg.UC_ARM64_REG_X0) == OBJ+8
        ptr = mu.reg_read(reg.UC_ARM64_REG_X1)
        assert struct.unpack('<3I', mu.mem_read(ptr, 12)) == (24, 3, 1)
        events.append(('shutdown', word(NT), word(FPS)))
    elif pc == 0x264e0b4:
        events.append(('local', mu.reg_read(reg.UC_ARM64_REG_W1)))
    elif pc == 0x2649eb0:
        events.append(('set', word(NT), mu.reg_read(reg.UC_ARM64_REG_W1)))
        return
    elif pc == 0x364badc:
        raise AssertionError('stock assertion')
    elif pc == 0x276c444 and fail_region:
        put(NT, original)
        mu.reg_write(reg.UC_ARM64_REG_PC, pc+4)
        return
    elif pc in (0x276c510, 0x276c3d4, 0x276c410, 0x276c418, 0x276c43c,
                0x276c48c, 0x2649edc, 0x2649fcc, 0x2649fd4, 0x2649f58):
        return
    elif not (0x276c2f8 <= pc < 0x276c548 or 0x2649eb0 <= pc < 0x264a2c8
              or 0x262b7e0 <= pc < 0x262b860 or 0x2649cb0 <= pc < 0x2649d28):
        return
    elif word(pc) >> 26 != 0x25:
        return
    else:
        # Skip ancillary calls, including backup, notifications and locking.
        mu.reg_write(reg.UC_ARM64_REG_X0, 1)
        mu.reg_write(reg.UC_ARM64_REG_PC, pc+4)
        return
    mu.reg_write(reg.UC_ARM64_REG_PC, mu.reg_read(reg.UC_ARM64_REG_LR))


u.hook_add(UC_HOOK_CODE, trace)
def replay(region, target, manual=False, fail=False):
    global original, fail_region
    original, fail_region = region, fail
    events.clear()
    put(NT, region)
    put(FMT, 7)
    put(FPS, 3 if region else 4)
    put(0x8f5fff0, 0)
    u.reg_write(reg.UC_ARM64_REG_X0, OBJ)
    u.reg_write(reg.UC_ARM64_REG_W1, target)
    u.reg_write(reg.UC_ARM64_REG_SP, STACK)
    u.reg_write(reg.UC_ARM64_REG_LR, OBJ)
    end = OBJ if manual else 0x1cd71bc
    u.emu_start(0x276c4b4 if manual else 0x1cd71b8, end, count=1200)
    assert u.reg_read(reg.UC_ARM64_REG_PC) == end and u.reg_read(reg.UC_ARM64_REG_SP) == STACK
    return list(events)


for region in (0, 1):
    for v in range(5):
        got = replay(region, v)
        expected = [('local', v)] if region == v % 2 else [('set', 1-region, v), ('shutdown', 1-region, v)]
        assert got == expected, (region, v, got, expected)
    old = 3 if region else 4
    assert replay(region, 1-region, manual=True) == [('shutdown', 1-region, old)]
    assert replay(region, 1-region, fail=True) == [('shutdown', region, old)]
print('Both directions: target written before shutdown. Manual selector and failed region guards passed.')
