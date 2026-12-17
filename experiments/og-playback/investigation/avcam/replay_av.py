"""Offline 6.02 movie playback probes. Run with ../.venv/bin/python -B replay_av.py."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from struct import calcsize, pack, unpack, unpack_from

from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc, UcError
from unicorn import arm64_const as arm

from inspect_av import BASE, PLAIN, ROOT, at, data, u64

# Separate synthetic objects. Every address in this range exists only in Unicorn.
CTX, PI, CMD, TIM, OUTPUT = 0x1100000, 0x1110000, 0x1120000, 0x1130000, 0x1200000
VIDEO, DEC, MANAGER = CTX + 0xB8, 0x1400000, 0x1500000
HANDLER, PARAM = MANAGER + 8, DEC + 0x2860
SLOT, VLD, ACK, FMC, SP, RET = 0x1610000, 0x1620000, 0x1630000, 0x1640000, 0x17F0000, 0x17FF000
DMM = 0x2B192000
CAP = 0xBACEB0


@dataclass(frozen=True)
class Clip:
    name: str
    chroma_idc: int
    bits: int
    prop: int = 0x3B
    width: int = 5760
    height: int = 3840


class Machine:
    def __init__(self, image):
        self.cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.cpu.mem_map(0, 0xC00000)
        self.cpu.mem_write(0, image)
        self.cpu.mem_map(0x1100000, 0x700000)
        self.stubs = {}
        self.visited = []

    def get(self, addr, fmt="I"):
        return unpack("<" + fmt, self.cpu.mem_read(addr, calcsize("<" + fmt)))

    def put(self, addr, fmt, *args):
        self.cpu.mem_write(addr, pack("<" + fmt, *args))

    def x(self, n):
        return self.cpu.reg_read(getattr(arm, f"UC_ARM64_REG_X{n}"))

    def hook(self, pc, result=0):
        def callback(cpu, address, size, arg):
            self.visited.append(address)
            value = self.stubs[address]
            if callable(value):
                value = value()
            if value is not None:
                cpu.reg_write(arm.UC_ARM64_REG_X0, value)
                cpu.reg_write(arm.UC_ARM64_REG_PC, cpu.reg_read(arm.UC_ARM64_REG_LR))

        if pc not in self.stubs:
            self.cpu.hook_add(UC_HOOK_CODE, callback, begin=pc, end=pc)
        self.stubs[pc] = result

    def run(self, entry, *args, end=RET, regs=None):
        self.visited.clear()
        for n, value in (dict(enumerate(args)) | (regs or {})).items():
            self.cpu.reg_write(getattr(arm, f"UC_ARM64_REG_X{n}"), value)
        self.cpu.reg_write(arm.UC_ARM64_REG_LR, RET)
        self.cpu.reg_write(arm.UC_ARM64_REG_SP, SP)
        try:
            self.cpu.emu_start(entry, end, count=50000)
        except UcError as exc:
            raise RuntimeError(
                f"{entry:#x} stopped at {self.cpu.reg_read(arm.UC_ARM64_REG_PC):#x}, LR={self.x(30):#x}"
            ) from exc
        pc = self.cpu.reg_read(arm.UC_ARM64_REG_PC)
        assert pc == end, (hex(entry), hex(pc), hex(end))
        return self.x(0)


def pools():
    with PLAIN.open("rb") as f:
        f.seek(DMM)
        raw = f.read(0xB000)
    sizes = {}
    for off in (0x9DCC, 0x9DBC, 0xA33C):
        unit, zero, key, tail = unpack_from("<4I", raw, off)
        assert not zero and tail == 0xFFFFFFFF
        rows = [
            (p, unpack_from("<I", raw, p + 8)[0])
            for p in range(0, 0x9000, 4)
            if unpack_from("<II", raw, p) == (7, key)
        ]
        (size,) = {s for _, s in rows}
        sizes[unit] = size
        print(
            f"DMM {unit:#x} -> {key:#x}: {len(rows)} x {size:,}, first={DMM + rows[0][0]:#x}, size bytes={pack('<I', size).hex(' ')}"
        )
        if unit == 0x498:
            assert rows == [(p, 30824400) for p in (0x5518, 0x552C, 0x5540)]
    return sizes


def avcam():
    m = Machine(data)
    # Rebase absolute dispatch pointers only in the private copy.
    for table, count in [(0x336860, 64), (0x33EED8, 12), (0x33EF38, 50), (0x33F0C8, 5), (0x33F0F0, 10)]:
        ptrs = [u64(table + 8 * i) - BASE for i in range(count)]
        assert all(0 < t < 0x300000 for t in ptrs)
        m.put(table, f"{count}Q", *ptrs)
    for pc in (
        0x27274C,
        0x27278C,
        0x272E38,
        0x272E90,  # logs and locks
        0xDEE6C,
        0xFDE18,
        0xDEEEC,
        0xDEFB4,
        0xFDED4,  # PI index and timestamps
        0xFD65C,
        0x124D50,
        0xFDDD4,
        0x274990,  # queue and clock setup
        0xDD218,
        0xDDFE4,
        0x110EFC,
        0x20FE14,
    ):  # parameter dumps
        m.hook(pc)

    def fill():
        m.cpu.mem_write(m.x(0), bytes([m.x(1) & 255]) * m.x(2))
        return m.x(0)

    m.hook(0x2F67C, fill)
    m.put(CTX, "Q", CTX)
    m.put(VIDEO, "QQ", CTX, OUTPUT)
    m.put(TIM + 8, "Q", CTX)
    m.put(TIM + 0x18, "Q", CTX)
    m.put(DEC, "Q", CTX)
    m.put(OUTPUT + 0x60, "Q", SLOT)
    m.put(OUTPUT + 0x78, "Q", VLD)
    return m


def open_channel(m, usecase):
    # Model the host command. The real sender writes and copies the 0x50-byte payload.
    m.put(CMD + 0x1C, "B", 5)
    m.put(CMD + 0x30, "QI", 0x80000000, 0x100000)
    m.put(CMD + 0x50, "QH", PI, 90)
    m.put(CMD + 0x90, "Q", PI + 0x100)
    m.put(CMD + 0xA6, "B", usecase)
    m.run(0xDCFD4, VIDEO, CMD, end=0xDD150)
    event = m.x(1)
    assert m.get(event, "HHH") == (0x2103, 0x200, 0x58)
    payload = bytes(m.cpu.mem_read(event + 8, 0x50))
    m.cpu.mem_write(CMD + 0x400, payload)
    m.run(0x22CBF0, DEC, CMD + 0x400, end=0x22D07C)
    channel = m.x(1)
    assert bytes(m.cpu.mem_read(channel + 0xA8, 0x50)) == payload
    assert m.get(channel + 0xB4, "II") == (usecase, 4)
    # Resume where the queued channel record is unpacked. Substitute a channel
    # object and an unused channel index. Stop before calling ImolaCreateCh.
    m.put(channel + 8, "Q", CTX + 0x80)
    m.hook(0x21E8F0, MANAGER)
    m.put(HANDLER + 0x107C, "i", -1)
    m.put(HANDLER + 0x109C, "i", -1)
    allocations = []

    def allocate():
        allocations.append(m.x(2))
        return 1

    m.hook(0x222BD0, allocate)
    selected = []

    def observe_cap():
        selected.append(m.x(8))

    m.hook(0x20E7FC, observe_cap)
    m.run(0x224C48, regs={23: channel, 21: CTX}, end=0x20EF5C)
    assert 0x20E7FC in m.visited
    cap = m.get(m.cpu.reg_read(arm.UC_ARM64_REG_SP), "HHBB")
    (internal,) = m.get(MANAGER + 0x26994)
    row = 0 if usecase in (0x26, 0x27) else 3
    assert selected == [CAP + row * 20]
    assert cap == unpack_from("<HHBB", data, CAP + row * 20)
    assert allocations == ([0x47D, 0x47F] if row == 0 else [0x47C, 0x47E])
    # Preserve the real post-call cache writes under a successful API result.
    m.hook(0x2231BC, SLOT)
    m.hook(0x2231A0, SLOT)
    m.cpu.reg_write(arm.UC_ARM64_REG_X0, 0)
    m.cpu.emu_start(0x20EF60, 0x21FA80, count=1000)
    assert m.cpu.reg_read(arm.UC_ARM64_REG_PC) == 0x21FA80
    assert m.get(HANDLER + 0x10B8, "HHBB") == cap
    m.put(SLOT, "I", 0x2A8)
    m.put(DEC + 0x18, "I", 0)
    return internal, row, cap


def display(m):
    m.hook(0x1103BC, 0)  # clock selection
    m.hook(0x10BAA8, 1)  # asynchronous send accepted
    m.run(0x10B590, TIM, end=0x10B608)
    if not m.x(0):
        assert 0x10BAA8 not in m.visited
        return None
    assert 0x10BAA8 in m.visited
    return m.get(SP - 0x40 - 0x60 + 0x18 + 8, "7B")


def start(m, clip, mpr):
    chroma = mpr.run(0x10D5B8, 0, clip.chroma_idc)
    depth = mpr.run(0x10D5D4, 0, clip.bits)
    m.put(PI + 0x3F, "4B", clip.prop, 0, chroma, depth)
    m.put(TIM + 0x48 + 0x1C, "B", 5)
    m.run(0x10F068, TIM, end=0xD0FD0)
    assert m.x(0) == 1
    nominal = m.get(TIM + 0x13C, "HH")
    pb = display(m)
    assert pb is not None
    m.run(0xDD744, VIDEO, 0, 2, end=0xDD900)
    event = m.x(1)
    assert m.get(event, "HHH") == (0x2103, 0x201, 0x68)
    payload = bytes(m.cpu.mem_read(event + 8, 0x60))
    m.cpu.mem_write(CMD + 0x500, payload)
    assert m.get(OUTPUT + 0x10 + 0xE8A7E, "HH") == nominal
    assert m.get(CMD + 0x500 + 0x5C, "HH") == nominal
    assert m.get(CMD + 0x500 + 0x54) == (1,)
    initial = []

    def extent():
        initial.append((m.x(2), *m.get(DEC + 0x55A44)))
        return 0

    m.hook(0x271FE4, extent)
    for pc in (0x229AF4, 0x22DE34, 0x229334, 0x273E94, 0x20FD38, 0x266148):
        m.hook(pc)  # queue resets, timing, OPA allocation and ImolaDecStart
    m.hook(0x21EE70, MANAGER)
    m.hook(0x21CF1C, HANDLER)
    for pc in (0x20FB64, 0x20FC4C, 0x22DB68, 0x21FD8C):
        m.hook(pc, None)
    m.run(0x22D494, DEC, CMD + 0x500, end=0x22DFEC)
    assert all(p in m.visited for p in (0x22DB68, 0x20FB64, 0x20FC4C, 0x266148))
    assert 0x21FD8C not in m.visited
    assert bytes(m.cpu.mem_read(PARAM + 0x60, 0x60)) == payload
    assert m.get(DEC + 0x23DD8 + 0x34E0, "II") == nominal
    (fmt,) = m.get(HANDLER + 0x268F0 + 0x29, "B")
    rate, scan = m.get(PARAM + 0x60 + 0x24, "II")
    print(
        f"{clip.name}: PI chroma/depth={chroma}/{depth}, START rate/scan={rate}/{scan}, +54=1, nominal={nominal}, pool={initial[0][0]:#x} x {initial[0][1]}, fmt={fmt:#x}"
    )
    # The clip-format name lookup subtracts one at 0x1110bc.
    names = [
        at(u64(table + 8 * (value - (table == 0x30ABA0))))
        for table, value in zip(
            (0x30A9E0, 0x30AB00, 0x30AB80, 0x30ABA0, 0x30AC10, 0x30AC40, 0x30AC70), pb
        )
    ]
    assert names[3:5] == ["AVC_L_MP4", "YC422"]
    print(
        "  SET_PB_FORMAT +8..+e:",
        bytes(pb).hex(" "),
        names,
    )
    assert (rate, scan) == (4, 0) and depth == {8: 0, 10: 1}[clip.bits]
    assert pb[1:] == (2, 1, 3, 1, 0, 0)
    assert m.get(TIM + 0x138) == (chroma,)
    assert m.get(PARAM + 0x60 + 0x48) == (depth,)
    assert nominal == ((7680, 4320) if clip.prop == 0x3B else (3840, 2160))
    return fmt, initial[0]


def sa_case(infra, entry):
    # Capture SetState's argument and run GetSaUseCase with that state.
    infra.run(entry, CTX, end=0x9D840)
    state = infra.x(1)
    infra.hook(0x9F580, state)
    return state, infra.run(0x13E3B8, CTX)


def sequence(m, clip, sei=2):
    # Supply an AVC parse result, not a decoded bitstream. Fill the macroblock
    # fields AND the separate output dimensions. Leave other codecs' sizes zero.
    def parsed():
        base = m.x(2)
        w, h = clip.width, clip.height
        m.put(base + 0x10, "I", ((w // 16 - 1) << 6) | ((h // 16 - 1) << 16) | (clip.chroma_idc << 24))
        m.put(base + 0x18, "I", ((clip.bits - 8) << 20) | ((clip.bits - 8) << 23))
        m.put(base + 0x28, "IHH", w // 16 | ((h // 16) << 10), w, h)
        if sei != 2:
            m.put(base + 0x4C, "II", 0x494D4944, 3 if sei else 0)
        return 0

    def ready():
        m.put(m.x(3), "B", 0xA)
        return 0

    m.hook(0x220AA4, ready)
    m.hook(0x2217C8, parsed)
    m.hook(0x2380D4, 1)  # assume the internal stop can be posted
    m.hook(0x212DC8, None)
    ebc = []

    def observe():
        ebc.append((m.x(20), m.x(8)))

    m.hook(0x212DFC, observe)
    m.hook(0x2312D8, None)
    m.hook(0x230640, None)
    success = m.run(0x2310E0, DEC)
    assert 0x212DC8 in m.visited and 0x2312D8 in m.visited and 0x230640 not in m.visited
    assert bool(success) == (0x2380D4 not in m.visited)
    (unit,) = m.get(DEC + 0x55168)
    (count,) = m.get(DEC + 0x55A44)
    assert len(ebc) == 1
    assert bool(success) == (ebc[0][0] == ebc[0][1])
    return unit, count, success, ebc[0]


def picture(m, clip):
    def decoded():
        p = m.x(2)
        m.put(p + 0x20, "I", (clip.bits - 8) << 20)
        m.put(p + 0x34, "HH", clip.width, clip.height)
        return 0

    m.hook(0x2215F8, decoded)
    m.hook(0x23551C, None)
    assert m.run(0x230658, DEC, VLD) == 1
    # Enter after timestamp lookup. Continue through aspect, format, stride
    # and bit-depth metadata, stopping before the unrelated PTS dereference.
    m.run(0x232FCC, regs={19: DEC, 20: VLD, 23: PARAM, 25: FMC}, end=0x233428)
    (aspect,) = m.get(FMC + 0x26, "B")
    assert (0x23551C in m.visited) == (aspect == 6)
    assert m.get(FMC + 0x32, "HH") == (clip.width, clip.height)
    layout, depth = m.get(FMC + 0x28, "BB")
    (flag,) = m.get(FMC + 0x57, "B")
    print(f"  picture aspect={aspect}, +28={layout}, +29={depth}, +57={flag}")
    return aspect


def transfer(m, size, available, requested):
    # Exercise the actual refill loop, signed DMM completions, progressive
    # dequeue, alignment, size branch and frame-transfer submission.
    requests = []
    errors = []

    def request():
        requests.append(m.x(2))
        return 0

    def command_available():
        m.put(m.x(2) + 1, "B", 1)
        return 0

    def error_event():
        msg = m.x(1)
        assert m.get(msg, "HHH") == (0x2103, 0x219, 0x10)
        errors.append(m.get(msg + 0xC)[0])
        return 0

    m.hook(0x2711DC, request)
    m.hook(0x220B28, command_available)
    m.hook(0x272CD8, error_event)
    m.hook(0x234EC0, None)
    m.hook(0x234EF8, None)
    m.hook(0x234DC0, None)
    m.hook(0x2320EC, None)
    m.put(DEC + 0x546F8, "III", 0, 0, 0)
    m.put(DEC + 0x54940, "I", 0)
    m.put(DEC + 0x559FC, "B", 1)
    m.run(0x22945C, PARAM)
    assert m.run(0x229418, PARAM) == 0
    m.run(0x2293C4, PARAM, VLD)
    assert m.run(0x229418, PARAM) == 1
    m.run(0x22E7E8, DEC)
    if requested > 10:
        assert len(requests) == 10
        m.run(0x22E7E8, DEC)
    assert len(requests) == requested and set(requests) == set(m.get(DEC + 0x55168))
    for i in range(requested):
        m.put(ACK + 2, "h", 0 if i < available else -1)
        m.put(ACK + 0xC, "I", i)
        m.put(ACK + 0x18, "QI", 0x60000000 + i * 0x4000000, size)
        m.run(0x235888, DEC, ACK)
    assert m.get(DEC + 0x546F8) == (available,) and m.get(DEC + 0x54940) == (available,)

    # Observe the call instead of modeling the transfer engine.
    def halt():
        m.cpu.emu_stop()

    m.hook(0x22149C, halt)
    cpu = m.cpu
    m.visited.clear()
    cpu.reg_write(arm.UC_ARM64_REG_X0, DEC)
    cpu.reg_write(arm.UC_ARM64_REG_SP, SP)
    cpu.reg_write(arm.UC_ARM64_REG_LR, RET)
    cpu.emu_start(0x231FE0, RET, count=50000)
    pc = cpu.reg_read(arm.UC_ARM64_REG_PC)
    assert pc in (RET, 0x22149C) and 0x2320EC in m.visited
    (stride,) = m.get(SP - 0xD0 + 0x50 + 0x30)
    if available == 0:
        assert pc == RET and not errors and 0x234EC0 not in m.visited
        return "waiting", None
    assert m.get(DEC + 0x546F8) == (available - 1,)
    if 0x234DC0 in m.visited:
        assert errors == [0xE0000004] and 0x234EC0 not in m.visited
        return "alignment", stride
    assert 0x234EC0 in m.visited
    if pc == RET:
        assert errors == [0xE0000004] and 0x234EF8 in m.visited
        return "YC SIZE_ERR", stride
    assert not errors and m.get(m.x(2) + 0x28) == (stride,)
    return "FMC call", stride


def run_clip(clip, mpr, sizes, sa):
    m = avcam()
    internal, row, cap = open_channel(m, sa)
    assert (internal, row, cap) == (10, 3, (7690, 4320, 1, 2))
    fmt, initial = start(m, clip, mpr)
    assert fmt == (0xA if clip.bits == 8 else 0xD if clip.prop == 0x3B else 0xE)
    results = [sequence(m, clip, sei) for sei in (0, 1, 2)]
    unit, count = results[-1][:2]
    assert all(r[:2] == (unit, count) for r in results)
    expected_ebc = [5, 1, 1] if clip.bits == 8 else [4, 0, 0]
    assert [r[3] for r in results] == [(v, 0) for v in expected_ebc]
    print(
        f"  parse pool={unit:#x} x {count}, EBC (wanted, cached) for SEI 0,1,2: {[r[3] for r in results]}"
    )
    aspect = picture(m, clip)
    assert aspect == (2 if clip.width in (3840, 7680) and clip.height in (2160, 4320) else 6)
    size = sizes[unit]
    available = 3 if unit == 0x498 else 8
    assert transfer(m, size, 0, count) == ("waiting", None)
    result, stride = transfer(m, size, available, count)
    need = stride * clip.height
    assert result == ("FMC call" if size >= need else "YC SIZE_ERR")
    assert transfer(m, need - 1, 1, count) == ("YC SIZE_ERR", stride)
    assert transfer(m, need, 1, count) == ("FMC call", stride)
    print(
        f"  {available} completions, {stride} x {clip.height} = {need:,} B, margin={size - need:+,} B: {result}. One buffer: {need - 1:,} fails, {need:,} passes."
    )
    if clip.prop == 0x3B:
        assert initial == (0x498, 8) and stride == (8640 if clip.bits == 8 else 7200)
        assert (unit, count) == initial
        m.put(PARAM + 0x60 + 0x5C, "HH", clip.width, clip.height)
        m.put(CMD + 0x900 + 0x10, "Q", PARAM + 0x60)
        m.run(0x20FB64, HANDLER, FMC, FMC + 0x100, CMD + 0x900)
        assert m.get(FMC + 0x29, "B") == ((0xA if clip.bits == 8 else 0xE),)
        m.put(PARAM + 0x60 + 0x5C, "HH", 7680, 4320)
        m.put(TIM + 0x13C, "HH", clip.width, clip.height)
        assert display(m) is None
        m.put(TIM + 0x13C, "HH", 7680, 4320)
        m.put(TIM + 0x138, "I", 4)
        assert display(m) is None
        m.put(VLD + 0x34, "H", clip.width - 1)
        assert transfer(m, size, 1, count)[0] == "alignment"
        m.put(VLD + 0x34, "HH", clip.width, clip.height - 1)
        assert transfer(m, size, 1, count)[0] == "alignment"
        if clip.bits == 10:
            m.put(VLD + 0x34, "HH", 7680, 4320)
            assert transfer(m, size, 3, count) == ("YC SIZE_ERR", 9600)
            print("  Counterfactual 7680x4320 VLD output in 0xd: 41,472,000 B, YC SIZE_ERR.")
        print(
            "  Controls: raw 5760x3840 and chroma enum 4 rejected by display builder. Odd VLD width/height rejected before YC comparison."
        )


def codec_controls():
    # Test the actual result handlers with opposite external status bytes.
    # These are synthetic control cases, not statuses observed on the camera.
    m = avcam()
    open_channel(m, 0)
    emitted = []

    def notify():
        emitted.append(m.get(m.x(1) + 0xC)[0])
        return 0

    m.hook(0x272CD8, notify)
    # First validate OPEN guards, then three START inputs at the point of use.
    for stream, address, nbytes, ok in [(4, 1, 1, 1), (3, 1, 1, 0), (4, 0, 1, 0), (4, 1, 0, 0)]:
        m.put(CMD + 0x10, "I", stream)
        m.put(CMD + 0x18, "QI", address, nbytes)
        assert m.run(0x228C54, PARAM, CMD) == ok
    m.put(CMD + 0x20, "I", 1)
    assert m.run(0x228C54, PARAM, CMD) == 1
    for augi, info, saved, dest in [
        (0, 1, 0, 0x22DC90),
        (1, 0, 0, 0x22DCF4),
        (1, 1, 2, 0x22DD58),
        (1, 1, 1, 0x22DB0C),
    ]:
        m.put(CMD + 8, "Q", augi)
        m.put(CMD + 0x18, "Q", info)
        m.put(PARAM + 0x60 + 0x48, "I", saved)
        m.run(0x22DAD8, regs={20: CMD, 21: PARAM}, end=dest)
    print("OPEN and pre-copy START negative controls passed.")
    for entry, getter, where in [
        (0x22ED4C, 0x2217C8, DEC + 0x551C8),
        (0x230658, 0x2215F8, DEC + 0x55488),
    ]:
        for status in (0, 1):

            def result(value=status):
                m.put(m.x(2), "B", value)
                return 0

            m.hook(getter, result)
            emitted.clear()
            m.run(entry, DEC, where)
            assert emitted == ([0xE0000005] if status else [])
        print(f"{entry:#x} synthetic status 00 continues, 01 emits {emitted[0]:#x}")
    for skip in (0, 1, 2, 3, 4):

        def skipped(value=skip):
            m.put(m.x(2) + 0xA, "H", value)
            return 0

        m.hook(0x2215F8, skipped)
        emitted.clear()
        assert m.run(0x230658, DEC, VLD) == int(skip in (0, 2, 3))
        assert emitted == ([0xE0000005] if skip in (1, 4) else [])
    # The encoder is a cross-check on Imola enum semantics only.
    pairs = Counter()
    for i in range(0x2B1):
        p = 0x38393C + 0x90 * i
        chroma, bits = unpack_from("<II", data, p + 0x14)
        pairs[chroma, bits, *data[p + 0x82 : p + 0x84]] += 1
    assert pairs == {(0, 0, 0, 1): 391, (0, 1, 1, 1): 115, (1, 1, 1, 2): 183}
    print("Encoder (source chroma,depth, Imola depth,chroma) counts:", dict(pairs))
    for compression, fmt, stride in ((5, 0xD, 7200), (6, 0xE, 8640)):
        m.put(CMD + 0xE0, "H", 5760)
        m.put(CMD + 0xF4, "III", 1, compression, 1)
        m.run(0x217584, regs={19: FMC, 20: CMD}, end=0x217760)
        assert m.get(FMC + 0x24, "IB") == (stride, fmt)
    for width, height, expected in [
        (2048, 1080, 0x36A),
        (2049, 1080, 0x369),
        (4096, 2160, 0x369),
        (4097, 2160, 0x498),
    ]:
        assert m.run(0x22DDE0, DEC, width, height) == expected
    print("Pool threshold and encoder format controls passed.")


def main():
    assert data[:0x800000] == (ROOT / f"{REPO}/firmware/av-cam.carved.bin").read_bytes()
    print("carve SHA-256", sha256(data[:0x800000]).hexdigest())
    snap = REPO / "camera-dumps/span_03_3_401b89000.bin"   # level 31 dump from the camera, not in git
    if snap.exists():
        assert snap.read_bytes()[CAP - 0xB89000 : CAP - 0xB89000 + 80] == data[CAP : CAP + 80]
        print("All four capability records match the existing post-failure snapshot.")
    for a in (0xDDE6C, 0xDDE70, 0x1108A8, 0x20FC00, 0x20FC08, 0x23059C, 0x2306C8, 0x234EC0, 0x234EC4):
        print(f"{a:#x}: {data[a : a + 4].hex(' ')}")
    sizes = pools()
    codec_controls()
    mpr = Machine((PLAIN.parent / "libmpr.so").read_bytes())
    infra = Machine((PLAIN.parent / "libInfraAvbbc.so").read_bytes())
    for entry in [0x13ECD8, 0x13EE78]:
        state, sa = sa_case(infra, entry)
        internal, row, cap = open_channel(avcam(), sa)
        print(
            f"Infra {entry:#x}: state={state:#x} sa={sa:#x}, create +54={internal:#x}, row={row} {cap}"
        )
    assert sa_case(infra, 0x13ECD8) == (4, 0)
    assert sa_case(infra, 0x13EE78) == (38, 38)
    states = avcam()
    for table, guard, action, target in [
        (0x36C9F0, 0x23A4D4, 0x23A4DC, 11),
        (0x36CBA0, 0x23A6B4, 0x23A6BC, 7),
        (0x36CA08, 0x23A4EC, 0x23A4F4, 9),
        (0x36C6D8, 0x23A0CC, 0x23A0D4, 10),
        (0x36C540, 0x239F14, 0x239F1C, 8),
        (0x36CA20, 0x23A514, 0x23A51C, 11),
    ]:
        assert (u64(table) - BASE, u64(table + 8) - BASE) == (guard, action)
        dest = u64(table + 16) - BASE
        assert states.run(dest) == target
        print(f"Transition {table:#x} -> {at(u64(0xB986A0 + 8 * target))}")
    for sa in (0xF, 0x27):
        print(f"sa={sa:#x}:", open_channel(avcam(), sa))
    for clip in (
        Clip("C0785", 1, 8),
        Clip("C0792", 2, 10),
        Clip("4K control", 2, 10, 0x1C, 3840, 2160),
        Clip("mismatch control", 2, 10, 0x1C, 3840, 2560),
        Clip("4K class with 5.7K VLD", 2, 10, 0x1C, 5760, 3840),
    ):
        run_clip(clip, mpr, sizes, 0)


if __name__ == "__main__":
    main()
