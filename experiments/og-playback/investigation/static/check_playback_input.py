"""Replay 6.02 av-cam decoder input and status conversion offline.
No camera I/O. Local 30p design based on Arcane Lantern
(https://github.com/ArcaneLantern). Only synthetic PI fields are supplied.
"""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
from hashlib import sha256
import json
from struct import pack, unpack, unpack_from

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm64_const as A
from check_playback import ROOT, DESIGN, classify

BASE = 0xffffffc001000000
CTX, PI, OUT, STACK = 0xc00000, 0xc10000, 0xc20000, 0xc30000


def replay(image, prop, pal=False):
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    u.mem_map(0, 0xc40000)
    u.mem_write(0, image)
    # Rebase only the absolute jump table in the private emulator address space.
    targets = unpack_from('<64Q', image, 0x336860)
    assert all(0xdde24 <= t - BASE <= 0xddef4 for t in targets)
    u.mem_write(0x336860, pack('<64Q', *(t - BASE for t in targets)))
    u.mem_write(CTX, pack('<Q', CTX))
    video = CTX + 0xb8
    u.mem_write(video, pack('<Q', CTX))
    u.mem_write(video + 0x120, pack('<Q', PI + 0x100))
    u.mem_write(video + 0x18, pack('<Q', PI))
    u.mem_write(PI + 0x3f, bytes([prop]))
    u.mem_write(PI + 0x43, bytes([0x80 if pal else 0]))
    u.reg_write(A.UC_ARM64_REG_X0, CTX)
    u.reg_write(A.UC_ARM64_REG_X1, OUT - 0x10)
    u.reg_write(A.UC_ARM64_REG_SP, STACK)

    def stub(cpu, pc, size, arg):
        # Bypass logging, PI queue selection and clock reads. Use index 0
        # and timestamps 0, which pass the two -1 sentinel checks.
        cpu.reg_write(A.UC_ARM64_REG_X0, 0)
        cpu.reg_write(A.UC_ARM64_REG_PC, cpu.reg_read(A.UC_ARM64_REG_LR))

    for pc in (0x27274c, 0x27278c, 0xdee6c, 0xfde18, 0xdeeec, 0xdefb4, 0xfded4):
        u.hook_add(UC_HOOK_CODE, stub, begin=pc, end=pc)
    # Preserve the real call sequence and stop before the external event
    # callback (error) or before processing the other input (success).
    returned = []

    def record_status(cpu, pc, size, arg):
        returned.append(cpu.reg_read(A.UC_ARM64_REG_W0))

    u.hook_add(UC_HOOK_CODE, record_status, begin=0xd0fc4, end=0xd0fc4)
    def before_event(cpu, pc, size, arg):
        cpu.emu_stop()

    u.hook_add(UC_HOOK_CODE, before_event, begin=0xd1120, end=0xd1120)
    u.emu_start(0xd0fa8, 0xd0fd0, count=1800)
    pc = u.reg_read(A.UC_ARM64_REG_PC)
    dims = unpack('<HH', u.mem_read(OUT + 0x24, 4))
    status, = returned
    if status == 2:
        assert pc == 0xd1120
        return dims, status, u.reg_read(A.UC_ARM64_REG_W20), u.reg_read(A.UC_ARM64_REG_W22)
    assert pc == 0xd0fd0 and status == 0 and u.reg_read(A.UC_ARM64_REG_W0) == 1
    return dims, status, None, None


if __name__ == '__main__':
    av = (ROOT / f'{REPO}/firmware/av-cam.carved.bin').read_bytes()
    lm = (ROOT.parent / f'{REPO}/firmware/libmpr.so').read_bytes()
    hashes = json.loads((ROOT / 'designs' / (DESIGN + '.json')).read_text())['artifact_sha256']
    assert sha256(av).hexdigest() == next(v for k, v in hashes.items() if k.startswith('av-cam'))
    assert sha256(lm).hexdigest() == hashes['libmpr.so']
    for w, h, expected in [(3840, 2560, (3840, 2160)), (4096, 2160, (4096, 2160)),
                            (4992, 3328, (0, 0)), (5760, 3840, (0, 0)),
                            (7680, 4320, (7680, 4320))]:
        for rate in (0x1df853, 25 << 16):
            prop = classify(lm, w, h, rate)
            dims, status, event, detail = replay(av, prop, rate == 25 << 16)
            print(f'{w}x{h} {rate/65536:.2f}p prop={prop:#04x} dims={dims} status={status}',
                  f'event={event:#x} detail={detail:#x}' if event else '')
            assert dims == expected
            assert (status, event, detail) == ((2, 0x11, 0xf100000a) if not prop else (0, None, None))
    for pal in (False, True):
        cases = [replay(av, p, pal) for p in range(65)]
        assert all(row[0] != (5760, 3840) for row in cases)
        assert [p for p, row in enumerate(cases) if row[0] == (7680, 4320)] == [59, 60, 61]
        assert cases[0] == ((0, 0), 2, 0x11, 0xf100000a)
    print('65 properties x 2 TV systems: no native 5760x3840 entry')
