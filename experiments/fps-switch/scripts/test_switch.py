"""Run actual CT6 helpers, then the patched menu and boot instructions with stubbed Sony APIs."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm64_const as reg

from gen import generate, HERE

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import emu_helper as eh

version = sys.argv[1] if len(sys.argv) > 1 else 'v1'
runner = 'fps_switch.py' if version == 'v1' else 'fps_switch_v2.py'
NAME = 'fpsswitch_' + version
HEADER = HERE / 'headers' / f'expected_mp_{NAME}.h'
DESIGN = HERE / 'designs' / f'{NAME}.json'
header, design = generate(version)
assert HEADER.read_bytes() == header.encode() and DESIGN.read_bytes() == design.encode()
with tempfile.TemporaryDirectory() as tmp:
    ct6 = Path(tmp) / 'windows/tools/camera_tests/CT6_memory_read_check'
    (ct6 / 'helper').mkdir(parents=True)
    (ct6 / 'ct6_level1_run.py').touch()
    subprocess.run([sys.executable, REPO / 'tools/deploy.py', HERE / 'windows' / runner, '--kit', tmp], check=True)
    subprocess.run([sys.executable, ct6 / runner, 'test'], check=True)

app = (REPO / 'firmware/appFw.so').read_bytes()
av = (REPO / 'firmware/av-cam.carved.bin').read_bytes()
patches = json.loads(design)['patches']
pages = {int(p['va'], 16) & ~4095 for p in patches}
stock = {a: app[a:a+4096] for a in pages}
wanted = dict(stock)
for p in patches:
    a = int(p['va'], 16)
    page, off = a & ~4095, a & 4095
    data = bytes.fromhex(p['new'])
    wanted[page] = wanted[page][:off] + data + wanted[page][off+len(data):]


def helper(level, image, verdict, loss=None):
    maps = f'{eh.LM_AT:x}-{eh.LM_AT+0x50bc000:x} r-xp 00000000 00:00 0 /usr/lib/appFw.so\n'
    lib = HERE / 'libs' / f'libJit_level{level}_{NAME}.so'
    r = eh.Run(str(lib), level, av=av, files={'/proc/self/maps': maps.encode()}, lose_write=loss)
    r.lm_len = 0x50bc000
    for a, data in image.items():
        r.uc.mem_map(eh.LM_AT+a, 4096)
        r.uc.mem_write(eh.LM_AT+a, data)
    r.go()
    assert not r.bad and verdict in r.text() and bytes(r.av) == av, r.text()[-800:]
    return {a: bytes(r.uc.mem_read(eh.LM_AT+a, 4096)) for a in pages}


assert helper(18, stock, 'READY') == stock
assert helper(19, stock, 'DONE') == wanted
assert helper(18, wanted, 'APPLIED') == wanted
assert helper(19, wanted, 'NOTHING') == wanted
assert helper(20, wanted, 'DONE') == stock
assert helper(19, stock, 'NOT DONE', 3) == stock
conflict = dict(stock)
conflict[0x290a000] = bytes(4096)
assert helper(19, conflict, 'nothing is written') == conflict
print('CT6 apply, read, rollback, conflict and undo passed')

u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
NT, FMT, FPS, PENDING = 0x8003548, 0x7feaed0, 0x7feaf70, 0x8f5fff0
SUBMIT, BOOT = 0x1cd71b8, 0x2107f78
RATE, REGION, RELEASE = 0x264e0b4, 0x276c4b4, 0x258272c
STACK, OBJ = 0x10001000, 0x10000800
for page, data in wanted.items():
    u.mem_map(page, 4096)
    u.mem_write(page, data)
for page in (0x8003000, 0x7fea000, 0x8f5f000, 0x10000000):
    u.mem_map(page, 4096)
calls = []


def stub(mu, pc, size, _):
    assert mu.reg_read(reg.UC_ARM64_REG_X0) == OBJ
    calls.append((pc, mu.reg_read(reg.UC_ARM64_REG_W1) if pc != RELEASE else None))
    mu.reg_write(reg.UC_ARM64_REG_X0, 0)
    mu.reg_write(reg.UC_ARM64_REG_PC, mu.reg_read(reg.UC_ARM64_REG_LR))


for addr in (RATE, REGION, RELEASE):
    u.hook_add(UC_HOOK_CODE, stub, begin=addr, end=addr)


def put(addr, value):
    u.mem_write(addr, struct.pack('<I', value))


def run(pc, arg=0, obj=OBJ, end=None):
    calls.clear()
    u.reg_write(reg.UC_ARM64_REG_X0, obj)
    u.reg_write(reg.UC_ARM64_REG_W1, arg)
    u.reg_write(reg.UC_ARM64_REG_SP, STACK)
    u.reg_write(reg.UC_ARM64_REG_LR, OBJ)
    stop = end or pc+4
    u.emu_start(pc, stop, count=100)
    assert u.reg_read(reg.UC_ARM64_REG_PC) == stop and u.reg_read(reg.UC_ARM64_REG_SP) == STACK
    return list(calls)


release = [(RELEASE, None)]
for region in (0, 1):
    for v in range(5):
        put(NT, region)
        put(FMT, 7)
        put(FPS, 4 if v != 4 else 0)
        put(PENDING, 0)
        flags = FPS + 8 + 0x15
        vis = int(next(p['va'] for p in patches if p['note'] == f'S4K visibility {v}'), 16)
        run(vis, end=OBJ)
        assert u.reg_read(reg.UC_ARM64_REG_W0) == 1
        for mask in range(32):
            u.mem_write(flags, bytes((mask >> k) & 1 for k in range(5)))
            run(0x1c83310-56*v, obj=FPS+8)
            peer = v if region == v % 2 else (1, 0, 3, 2, 3)[v]
            assert u.reg_read(reg.UC_ARM64_REG_W20) == (mask >> peer) & 1
        u.mem_write(flags, bytes(5))
        if version == 'v2':
            assert run(SUBMIT, v) == ([(RATE, v)] if region == v % 2 else [(REGION, 1-region)])
            continue
        if region == v % 2:
            assert run(SUBMIT, v) == [(RATE, v)]
            assert run(BOOT) == release
            continue
        assert run(SUBMIT, v) == [(REGION, 1-region)]
        assert run(SUBMIT, v) == []
        put(NT, 1-region)
        assert run(BOOT) == [(RATE, v)] + release
        assert run(BOOT) == release
        for addr, value in [(NT, region), (FMT, 8), (FPS, v), (PENDING, 0), (flags+v, 1)]:
            put(PENDING, 0x734b0000+v)
            before = bytes(u.mem_read(addr, 4))
            put(addr, value)
            assert run(BOOT) == release
            if addr != PENDING:
                u.mem_write(addr, before)
            assert run(BOOT) == release
if version == 'v2':
    subprocess.run([sys.executable, HERE / 'scripts/test_shutdown.py'], check=True)
    print('v2 CT6 and menu checks passed')
    raise SystemExit(0)
put(FMT, 8)
assert run(SUBMIT, 1) == [(RATE, 1)]
put(FMT, 7)
put(PENDING, 0xdeadbeef)
assert run(BOOT) == release and run(SUBMIT, 5) == [(RATE, 5)]
assert bytes(u.mem_read(PENDING, 4)) == struct.pack('<I', 0xdeadbeef)
print('Emulated both regions, five rates, 320 menu masks, duplicate and lost requests, boot guards')
