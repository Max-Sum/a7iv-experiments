"""Replay the SET_PB_FORMAT receiver in the local 6.02 Thumb image."""

from hashlib import sha256
from struct import pack, unpack_from

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
from unicorn import arm_const as R

from replay_av import (
    HANDLER,
    PLAIN,
    TIM,
    Clip,
    Machine,
    avcam,
    display,
    open_channel,
    start,
)

BASE = 0x108000
ASYNC = 0x19E9510
STACK = 0x1F00000
MSG = 0x1D00000
END = 0x1E00000
CP = (PLAIN.parent / "CPAPP-B.BIN").read_bytes()


def check(pb):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(BASE, 0x2000000 - BASE)
    u.mem_write(BASE, CP)

    def read(address, fmt):
        return unpack_from("<" + fmt, u.mem_read(address, 32))

    def run(start, stop=None, **regs):
        for reg, value in regs.items():
            u.reg_write(getattr(R, "UC_ARM_REG_" + reg.upper()), value)
        u.reg_write(R.UC_ARM_REG_SP, STACK)
        u.reg_write(R.UC_ARM_REG_LR, END | 1)
        dest = BASE + stop if stop is not None else END
        u.emu_start((BASE + start) | 1, dest, count=50000)
        assert u.reg_read(R.UC_ARM_REG_PC) == dest, hex(u.reg_read(R.UC_ARM_REG_PC) - BASE)
        return u.reg_read(R.UC_ARM_REG_R0)

    sends = []

    def mock(cpu, address, size, unused):
        if address == BASE + 0x501DB0:
            addr = cpu.reg_read(R.UC_ARM_REG_R1)
            sends.append(bytes(cpu.mem_read(addr, cpu.reg_read(R.UC_ARM_REG_R2))))
        elif address == BASE + 0x9CA38:
            cpu.mem_write(cpu.reg_read(R.UC_ARM_REG_R0) + 4, pack("<I", 1))
        cpu.reg_write(R.UC_ARM_REG_R0, 0)
        cpu.reg_write(R.UC_ARM_REG_PC, cpu.reg_read(R.UC_ARM_REG_LR))

    for offset in (0x501B50, 0x501B06, 0x9E6C4, 0x4EDB30, 0x9CA38, 0x501DB0):
        u.hook_add(UC_HOOK_CODE, mock, begin=BASE + offset, end=BASE + offset)
    # Video payload from av-cam. Assume normal mode, valid sync, no audio
    # update and an accepted send. Stop after the display-format send.
    u.mem_write(MSG + 8, bytes(pb))
    assert run(0xA699C, r0=MSG) == 1
    assert read(ASYNC + 0x1F0, "7I") == tuple(pb)
    run(0x9D2A4, 0xA1442, r0=ASYNC)
    vef, vdf = sends
    assert unpack_from("<HH", vef) == (0x2002, 0xE)
    assert unpack_from("<HH", vdf) == (0x2001, 0x324)
    assert vef[8] == pb[0]
    dims = unpack_from("<HHBB", vdf, 8)
    u.mem_write(MSG + 0x100, vef[8:])
    u.mem_write(MSG + 0x200, vdf[8:])
    # Enter just after the virtual payload accessor in each receiver.
    # 0x11 is one of the VEF states that process this command.
    run(0x548DA8, 0x548DB6, r0=0x11, r5=MSG + 0x100)
    run(0x548E20, 0x548E3A, r6=MSG + 0x100)
    cls = u.reg_read(R.UC_ARM_REG_R8)
    run(0x51C8F6, 0x51C902, r0=MSG + 0x200)
    # Follow the class argument on the PbResize implementation to its
    # resource request. Hardware and live resource occupancy are unknown.
    run(0x53EB9A, 0x3A7378, r0=MSG + 0x300, r3=cls)
    request = (u.reg_read(R.UC_ARM_REG_R0), u.reg_read(R.UC_ARM_REG_R1))
    assert request[0] == 0x400108
    print(
        f"  CP clip={vef[8]:#x} VEF class={cls}, VDF w,h,aspect,format={dims}, PbResize acquire={request[0]:#x}/{request[1]}"
    )

    # Initialize the 33 resource descriptors without hardware or contention.
    # Constructor clears use ARM memset. The code below runs only in Unicorn.
    def clear(cpu, addr, size, unused):
        cpu.mem_write(cpu.reg_read(R.UC_ARM_REG_R0), bytes(cpu.reg_read(R.UC_ARM_REG_R1)))
        cpu.reg_write(R.UC_ARM_REG_PC, cpu.reg_read(R.UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, clear, begin=BASE + 0x47E6AC, end=BASE + 0x47E6AC)
    run(0x97E00C, 0x97E538)
    run(0x9836CC, 0x9836DE)
    assert run(0x983304, r0=0x14606EC, r1=request[0]) == 0
    # Test all descriptors via their virtual capability and mode accessors.
    matches = []
    (mask,) = read(0xB97940 + request[1] * 4, "I")
    for index in range(33):
        (node,) = read(0x100A9C8 + index * 4, "I")
        func = run(0x97E668, r0=node)
        mode = run(0x97E672, r0=node)
        if (func & 0x400000) and (func & 0x108) == 0x108 and mask & mode:
            matches.append(index)
    run(0x982EEE, 0x982FF8, r0=0x14606EC, r1=request[0], r2=request[1])
    (first,) = read(u.reg_read(R.UC_ARM_REG_R4) + 0x8C, "B")
    print(f"  mode mask={mask:#x}, eligible descriptors={matches}, first ID={first}")
    assert matches == ([32] if cls == 4 else [26, 27])
    assert first == matches[0]
    return cls, dims, request[1]


if __name__ == "__main__":
    with PLAIN.open("rb") as f:
        f.seek(0x2B3A6000)
        assert f.read(len(CP)) == CP
    print("CPAPP-B SHA-256", sha256(CP).hexdigest())
    mpr = Machine((PLAIN.parent / "libmpr.so").read_bytes())
    for clip in [Clip("C0785", 1, 8), Clip("C0792", 2, 10), Clip("4K", 2, 10, 0x1C, 3840, 2160)]:
        m = avcam()
        open_channel(m, 0)
        start(m, clip, mpr)
        pb = display(m)
        expected = (4, (7680, 4320, 1, 3), 2) if clip.prop == 0x3B else (2, (3840, 2160, 1, 3), 1)
        assert check(pb) == expected
        if clip.name == "C0792":
            # Isolate display timing from decoder START in a private RAM copy.
            m.put(TIM + 0x13C, "HH", 3840, 2160)
            alternate = display(m)
            assert alternate == (0x10, *pb[1:])
            assert m.get(HANDLER + 0x268F0 + 0x29, "B") == (0xD,)
            print("  C0792 display-only control, decoder format still 0xd:")
            assert check(alternate) == (2, (3840, 2160, 1, 3), 1)
