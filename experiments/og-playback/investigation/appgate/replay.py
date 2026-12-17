"""Replay the 6.02 AVC property check, local Play decision and reader-open path.

No camera, clip, or firmware writes. Inputs are synthetic. All addresses are
ELF virtual addresses. The exercised text/data ranges of the two DSOs do not
overlap. Only the indicated PLT calls are linked into this Unicorn instance.
"""
import hashlib
import struct
from dataclasses import dataclass

from unicorn import Uc, UcError, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_SP, UC_ARM64_REG_PC
from unicorn.arm64_const import UC_ARM64_REG_FP, UC_ARM64_REG_LR

from inspect_fw import FW, Image, MD

M = Image('libmpr')
A = Image('appFw')
assert hashlib.sha256(M.raw).hexdigest() == '1a7a8007828810f948eb4fb95b9a269176355553a69977f6d8f2ae59516f5532'
assert hashlib.sha256(A.raw).hexdigest() == '1e1b9202eaa69198f20df03dbfdab2f103b206cc4ebcd2e7bd817e6a710018a2'

RATE = 0x1df853
PROFILE = 0x22578c
STREAM = 0x10cda8
# Change only the condition field of the original B.cond, in Unicorn memory.
PATCHES = {PROFILE: ('00110054', '02110054'), STREAM: ('61fbff54', '68fbff54')}
SEQ, ENTRY, LIST, ROOT, TRACK, BOX = [0x10000000 + i*0x4000 for i in range(6)]
TASK, MOVIE, MSG, PARAM, STACK = 0x10020000, 0x10024000, 0x10028000, 0x1002c000, 0x100f0000
STOP = 0x100ff000
SELECTOR = 0x8003548
PLAY_STATUS, FAILED = 0x7fcdd20 + 0x8c000 + 0xd78, 0x7fcdd20 + 0xb5000 + 0x988
EVENT = 0x010000db
CONTINUE, REJECT = 0x348c760, 0x348c728
OPEN_OK, OPEN_ERROR = 0x1169b8, 0x116a78


@dataclass(frozen=True)
class Clip:
    width: int
    height: int
    depth: int = 10
    kbps: int = 140000
    rate: int = RATE


class Replay:
    def __init__(self, patches):
        self.u = u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        u.mem_map(0x10000000, 0x100000)
        for loc in (SELECTOR, PLAY_STATUS, FAILED, 0x7f8ffd8, 0x8a9a1e8):
            u.mem_map(loc & ~4095, 4096)
        for image, start, end in [
            (M, 0x1000, 0x460000), (A, 0x1714000, 0x50c0000),
            (A, 0x58cf000, 0x58d5000), (A, 0x5a20000, 0x5a21000),
            (A, 0x59b3000, 0x59bf000)]:
            u.mem_map(start, end-start)
            for va, off, size in image.loads:
                p, q = max(start, va), min(end, va+size)
                if p < q:
                    u.mem_write(p, image.raw[off+p-va:off+q-va])
        # Data references used by libmpr callbacks, load bias zero.
        symbols = M.elf.get_section_by_name('.dynsym')
        for rel in M.elf.get_section_by_name('.rela.dyn').iter_relocations():
            if rel['r_info_type'] == 1025:
                target = symbols.get_symbol(rel['r_info_sym'])['st_value']
                if target:
                    self.put(rel['r_offset'], target+rel['r_addend'], 8)
        for pc, (old, new) in patches.items():
            assert M.offset(pc) == pc and M.read(pc, 4).hex() == old and pc % 4 == 0
            u.mem_write(pc, bytes.fromhex(new))
        self.stub = {
            # Loggers, locks, bookkeeping, and parameter access.
            0xbf858, 0x10aff4, 0x7c070, 0x7d3f0, 0x81710, 0x83200, 0x82280,
            0xbf7c4, 0x80050, 0x37258d4, 0x3728730, 0x37287f0, 0x2ee71e8, 0x2ee6ec4,
            0x258271c, 0x258272c, 0x2651438, 0x80120, 0x7e140,
            0x7dab0, 0x80ab0, 0xfe840, 0xfdddc, 0x7ecb0, 0x80d10, 0x82fe0, 0x80700,
            0x3156d38, 0x35da91c, 0x183b6d4, 0x183b730, 0x361da14, 0x35e9bd4,
            0x3608dbc, 0x3218f1c, 0x1716ad0, 0x3623900, 0x3156e4c, 0x31570c8, 0x35a768c,
            0x256d4ec, 0x37284b4,
            # Unrelated playback setup, ancillary SIDB fields and MP4 I/O.
            0x3608750, 0x3608644, 0x3607efc, 0x360801c, 0x1716470,
            0x35ae1cc, 0x35a750c, 0x35a974c, 0x17151e0, 0x1717eb0,
            0x22a730, 0x222994, 0x22a774, 0x22af44, 0x229434, 0x229548, 0x22a6ac,
            0x225020, 0x224cd4, 0x224db0, 0x228c80,
        }
        self.links = {0x17165a0: 0xc45fc, 0x7cc60: 0xc3228, 0x7f660: 0xc2ffc,
                      0x82450: 0x1008d4, 0x80a90: 0xfede8, 0x80e90: 0xc0edc,
                      0x7cdf0: 0xc0d78, 0x7f130: 0xbfc5c}
        self.options = (0, 0)
        self.reads = set()
        self.ds = 0
        self.trace = []
        u.hook_add(UC_HOOK_CODE, self.hook)
        u.hook_add(UC_HOOK_MEM_READ, self.watch)

    def watch(self, u, access, addr, size, value, data):
        if (self.ds <= addr < self.ds+0x84 and self.ds
                and 0x2e2a234 <= u.reg_read(UC_ARM64_REG_PC) < 0x2e2a374):
            self.reads.add((addr-self.ds, size))

    def x(self, i):
        reg = UC_ARM64_REG_X0+i if i < 29 else (UC_ARM64_REG_FP, UC_ARM64_REG_LR)[i-29]
        return self.u.reg_read(reg)

    def put(self, addr, value, size=4):
        self.u.mem_write(addr, value.to_bytes(size, 'little'))

    def get(self, addr, size=4):
        return int.from_bytes(self.u.mem_read(addr, size), 'little')

    def run(self, pc, *args, end=STOP, regs=None):
        u = self.u
        self.trace = []
        self.ds = 0
        self.stop = None
        u.mem_write(STACK-0x10000, bytes(0x10000))
        for i in range(29):
            u.reg_write(UC_ARM64_REG_X0+i, 0)
        u.reg_write(UC_ARM64_REG_FP, 0)
        u.reg_write(UC_ARM64_REG_SP, STACK)
        u.reg_write(UC_ARM64_REG_LR, STOP)
        for i, val in enumerate(args):
            u.reg_write(UC_ARM64_REG_X0+i, val)
        for i, val in (regs or {}).items():
            u.reg_write(UC_ARM64_REG_FP if i == 29 else UC_ARM64_REG_X0+i, val)
        try:
            u.emu_start(pc, end, count=30000)
        except UcError as exc:
            raise RuntimeError(f'pc={u.reg_read(UC_ARM64_REG_PC):x} lr={self.x(30):x} trace={self.trace[-12:]}') from exc
        assert self.stop or u.reg_read(UC_ARM64_REG_PC) == end
        return self.x(0) & 0xffffffff

    def hook(self, u, pc, size, data):
        x, get, put = self.x, self.get, self.put
        if pc in self.links:
            u.reg_write(UC_ARM64_REG_PC, self.links[pc])
            return
        ret = 0
        if pc in self.stub:
            pass
        elif pc in (0x1715020, 0x1dd7a4):
            dst, val, n = (x(0), x(1), x(2)) if pc == 0x1715020 else (x(1), x(2), x(3))
            u.mem_write(dst, bytes([val & 255])*n)
            ret = dst
        elif pc in (0x17151a0, 0x7b360, 0x1718150, 0x7f240, 0x1dd78c):
            dst, src, n = (x(1), x(3), x(2)) if pc == 0x1dd78c else (x(0), x(1), x(2))
            buf = bytes(u.mem_read(src, n))
            if pc in (0x1718150, 0x7f240):
                buf = buf.split(b'\0')[0].ljust(n, b'\0')
            u.mem_write(dst, buf)
            ret = dst
        elif pc in (0x1716bf0, 0x7bd70):
            # Synthetic successful Select with a nominal long-GOP AVC 4K record.
            r = x(2)
            u.mem_write(r, bytes(0x620))
            put(r, 4)
            put(r+0x26, 1, 1)
            put(r+0x30, 3)
            put(r+0x40, 3)
            put(r+0xc0, 1, 1)
            u.mem_write(r+0xc1, b'/CLIP/C0001.MP4\0')
            put(r+0x61a, self.repair, 1)
        elif pc == 0x17182b0:  # find_last_of('/') on the synthetic path
            ret = 5
        elif pc == 0x1716730:  # filename substr
            put(x(8), BOX+0x100, 8)
        elif pc == 0x22a380:
            # Successful MP4 open with the parsed visual sample entry linked below.
            p, c = x(0), self.clip
            u.mem_write(p, bytes(0x310))
            put(p+0x108, ROOT, 8)
            put(p+0x13c, c.kbps)
            put(p+0x144, c.rate >> 16, 2)
            put(p+0x146, c.rate & 65535, 2)
            put(p+0x16c, 48000)
            put(p+0x1d8, 0x61766331)
            put(p+0x260, LIST, 8)
            put(p+0x268, 2 if c.depth == 10 else 1)
            put(p+0x26c, c.depth)
            put(p+0x280, 1)
        elif pc in (0x2ee59c8, 0x183f9c4):
            ret = self.options[pc == 0x183f9c4]
        elif pc == 0x1c14cec:
            assert x(0) == 0x8d
            ret = self.dialog_feature
        elif pc == 0x81a80:  # MPR event transport
            assert x(0) == get(x(1)) == 0x1010 and x(2) == 12
            self.trace.append(('completion', x(0), get(x(1)+4)))
            self.completion = bytes(u.mem_read(x(1), 12))
        elif pc == 0x252fab8:
            self.trace.append(('event', get(x(0)), get(x(0)+12)))
        elif pc in (REJECT, CONTINUE, 0x1b94cf4, OPEN_OK, OPEN_ERROR, 0x114ed4, 0x114d38):
            self.stop = pc
            if pc == 0x1b94cf4:
                self.trace.append(('screen', get(x(1))))
            if pc == REJECT:
                self.trace.append(('flags', get(PLAY_STATUS), get(FAILED, 1)))
            if pc == OPEN_ERROR:
                self.trace.append(('open_reply', get(x(1)), get(x(1)+4)))
            u.emu_stop()
            return
        else:
            if pc == 0x100a90:
                self.trace.append(('error_callback', x(1)))
            elif pc == 0x348eac8:
                self.trace.append(('start_status', get(x(23))))
            elif pc == 0x225728:
                self.trace.append(('avc', True))
            elif pc == 0x1baa124:
                self.trace.append(('handler', pc))
            elif pc == 0x2256fc:
                self.profile_addr = x(2)
                self.trace.append(('size', get(x(1)+0x2a, 2), get(x(1)+0x28, 2)))
            elif pc in (0x228e84, 0x22915c):
                self.trace.append(('profile', x(0), get(self.profile_addr) if not x(0) else None))
            elif pc in (0x228f10, 0x2291e8):
                self.trace.append(('resolution', x(0)))
            elif pc == 0xc32cc:
                self.trace.append(('mp4', x(0)))
            elif pc == 0xc4864:
                self.trace.append(('record', x(0)))
            elif pc == 0x360cab4:
                self.trace.append(('mpr', x(0)))
            elif pc == 0x348c60c:
                self.trace.append(('model_error', get(x(21))))
            elif pc == 0x2e2a234:
                self.ds = x(3)
                self.trace.append(('ds', get(self.ds), get(self.ds+0x14)))
            elif pc == 0x348ad40:
                self.trace.append(('decision', x(0)))
            elif pc == 0x348c550:
                assert get(x(21)+0x1200) == self.repair
                self.trace.append(('cache', get(x(21)+0xa74), get(x(21)+0xa88)))
            elif pc == 0x116844:
                self.trace.append(('reader', x(0)))
            elif pc == 0x10ccec:
                self.trace.append(('stream', x(1)))
            return
        u.reg_write(UC_ARM64_REG_X0, ret)
        u.reg_write(UC_ARM64_REG_PC, x(30))

    def parse(self, clip):
        self.clip = clip
        # VisualSampleEntry including the eight-byte box header. No tkhd or SPS.
        b = bytearray(86)
        struct.pack_into('>I4s', b, 0, len(b), b'avc1')
        struct.pack_into('>H', b, 14, 1)
        struct.pack_into('>HHII', b, 32, clip.width, clip.height, 72 << 16, 72 << 16)
        struct.pack_into('>H', b, 48, 1)
        self.u.mem_write(BOX, bytes(b))
        fp = STACK + 0x1000
        self.put(fp+0x150, 8, 8)
        self.put(fp+0x158, 78, 8)
        self.put(fp+0x78, fp+0x1c2, 8)
        self.run(0x1f71c0, end=0x1f7258, regs={19: ROOT, 20: BOX, 26: ENTRY, 28: fp+0x1b0, 29: fp})
        assert (self.get(ENTRY+10, 2), self.get(ENTRY+12, 2)) == (clip.width, clip.height)
        self.put(ROOT+0x128, TRACK, 8)
        self.put(TRACK+0x68, 0x76696465)
        self.put(LIST, 1)
        self.put(LIST+8, ENTRY, 8)

    def play(self, repair, selector=0):
        self.repair = repair
        self.u.mem_write(SEQ, bytes(0x2000))
        self.put(SEQ+0x18, 1, 1)
        self.put(SEQ+0x192c, repair)
        self.put(SELECTOR, selector)
        self.put(PLAY_STATUS, 0)
        self.put(FAILED, 0, 1)
        self.run(0x348f824, SEQ)
        return self.stop, {t[0]: t[1:] for t in self.trace}

    def reader(self):
        self.u.mem_write(TASK, bytes(0x1000))
        for off in range(0x10, 0x58, 8):
            self.put(TASK+off, MOVIE if off == 0x20 else TASK+off*32, 8)
        self.completion = None
        # Player in preparation. Seed the registered callbacks and player state.
        err = TASK+0x2000
        self.put(TASK+0x30, TASK+0x1000, 8)
        self.put(TASK+0x1000+0x338, err, 8)
        self.put(err, 1, 1)
        self.run(0xfe3bc, err, self.get(0x3027f0, 8))
        assert self.get(err+0x10, 8) == 0x100a90
        self.put(self.get(0x3014f0, 8), self.get(0x301d08, 8), 8)
        self.put(self.get(0x302f48, 8), 1)
        self.put(self.get(0x301508, 8), 1)
        self.run(0x1166d8, TASK)
        return self.stop, {t[0]: t[1:] for t in self.trace}

    def finish_start(self, completion):
        # Seed one outstanding wait. Use the actual app callback to copy the
        # MPR result. Run the app's wait consumer separately, without threads.
        table, bucket, prev, node, slot = 0x8a9a1e8, MSG+0x100, MSG+0x108, MSG+0x120, MSG+0x180
        self.put(table, bucket, 8)
        self.put(table+8, 1, 8)
        self.put(bucket, prev, 8)
        self.put(prev, node, 8)
        self.put(node, 0, 8)
        self.put(node+8, 0x1010)
        self.put(node+16, slot, 8)
        self.put(slot+8, 0xffffffff)
        self.u.mem_write(MSG, completion)
        self.run(0x361d4e0, MSG)
        assert self.get(slot+8) == self.get(MSG+4)
        self.put(PLAY_STATUS, 0)
        self.put(FAILED, 0, 1)
        fp = STACK + 0x1000
        self.u.mem_write(fp, bytes(0x4000))
        self.put(fp+0x2d10, 1)
        self.run(0x348eabc, regs={19: SEQ, 20: fp+0x1708, 21: fp+0x2d08,
                                   22: 1, 23: fp+0x1b30, 26: fp+0x12b8, 29: fp})
        return self.trace

    def consume(self, reply):
        # One item in the reader deque. Stop before waiting or starting stream work.
        self.put(MSG, reply[0])
        self.put(MSG+4, reply[1])
        self.put(TASK+0x38, MSG, 8)
        self.put(TASK+0x48, MSG+0x200, 8)
        self.put(TASK+0x58, MSG+8, 8)
        self.run(0x114c10, regs={19: TASK, 29: STACK+0x1000})
        return self.stop

    def screen(self, reason, feature):
        # Re-enter at the asynchronous event handler with the payload in ds_event.
        self.dialog_feature = feature
        self.put(MSG+0x14, reason)
        self.run(0x1b712c4, SEQ, MSG, EVENT)
        assert self.trace[0] == ('handler', 0x1baa124)
        return self.trace[-1][1]

    def dialog_data(self, screen):
        # Build one hash bucket with the original 0x78-byte key/value pairs.
        # The firmware lookup and both alternative-string callbacks run unchanged.
        table, bucket, prev, node = 0x7f8ffd8, MSG+0x100, MSG+0x108, 0x10040000
        self.put(table, bucket, 8)
        self.put(table+8, 1, 8)
        self.put(bucket, prev, 8)
        for off in range(0, 0xa5f0, 0x78):
            self.put(prev, node, 8)
            self.u.mem_write(node+8, A.read(0x59b3a88+off, 0x78))
            prev, node = node, node+0x80
        self.put(prev, 0, 8)
        self.put(MSG, screen)
        self.run(0x241343c, 0, MSG, MSG+0x200)
        ptr = self.get(MSG+0x200, 8)
        return ptr, self.get(ptr)

    def predicate(self, sel, rec, mode, rate, fmt):
        self.put(PARAM, rate)
        self.put(PARAM+0x14, fmt)
        return self.run(0x2e2a234, sel, rec, mode, PARAM)


def check_predicate(r):
    print('predicate, format 2, rate columns 0..12')
    for sel, rec, mode in [(0, 0, 0), (1, 0, 0), (0, 8, 1), (1, 8, 1), (0, 8, 2)]:
        row = [r.predicate(sel, rec, mode, rate, 2) for rate in range(13)]
        print(f'  selector={sel} setting={rec} mode={mode}: {row}')
    assert r.predicate(0, 0, 0, 3, 2) == 0
    assert r.predicate(1, 0, 0, 3, 2) == 5
    assert r.predicate(0, 0, 0, 0, 2) == 0
    assert r.predicate(0, 0, 0, 3, 0) == 1
    assert r.predicate(0, 0, 0, 0, 0) == 1
    for f6 in (0, 1):
        for f7 in (0, 1):
            r.options = (f6, f7)
            row = [r.predicate(0, 0, 0, 3, fmt) for fmt in range(8)]
            assert row == [1, 0, 0, 0, 0, 0, 1-f6, 1-f7]
            print(f'  options={r.options} NTSC rate 3, formats 0..7: {row}')
    r.options = (0, 0)
    assert r.reads == {(0, 4), (20, 4)}
    print('  movie reads (offset, bytes):', sorted(r.reads))


def check_ui(r):
    evt, _, ptr = struct.unpack('<IIQ', A.read(0x57c1988, 16))
    assert evt == EVENT and A.string(ptr) == 'MODEL_MOVIE_PLAY_START_FAILED'
    print(f'event {evt:#x} {A.string(ptr)}')
    assert r.screen(1, 0) == r.screen(1, 1) == 0x41e
    with (FW/'plain.bin').open('rb') as fp:
        fp.seek(0xb9b0000)
        english = fp.read(0x68000)
        fp.seek(0xbf30000)
        chinese = fp.read(0x62000)
    for reason in range(1, 6):
        screen = r.screen(reason, 1)
        assert screen == 0x41d+reason
        label = struct.unpack('<Q', A.read(0x58424b0+screen*16, 8))[0]
        ptr, resource = r.dialog_data(screen)
        assert resource >> 24 == 2
        key = struct.pack('<I', (resource & 0xffffff) | 0x1e000000)
        print(f'  reason {reason} screen={screen:#x} {A.string(label)} data={ptr:#x} resource={resource:#x}')
        for start, bank in [(0xb9b0000, english), (0xbf30000, chinese)]:
            i = bank.index(key)+4
            msg = bank[i:bank.index(0, i)].decode()
            if reason == 1:
                assert msg in ('Unable to display.', '无法显示。')
            print(f'    plain.bin {start+i:#x} {msg!r}')


def check_routes(r, profile, stream):
    print(f'profile patch={profile}, stream patch={stream}')
    print('  size depth kbps | profile_rc/output resolution mpr model (rate,format) decision | reader_rc separate_stream')
    clips = [Clip(3840, 2160), Clip(3840, 2560), Clip(3840, 3328), Clip(4095, 2560),
             Clip(4096, 2160), Clip(4096, 2560), Clip(4097, 2560), Clip(4992, 2560),
             Clip(4992, 3328), Clip(4992, 3328, 10, 301000), Clip(5248, 3456),
             Clip(5376, 3584), Clip(5760, 3840), Clip(5760, 3840, 8, 100000),
             Clip(7680, 4320), Clip(7681, 4320)]
    for c in clips:
        r.parse(c)
        w, h = c.width, c.height
        cached, db = r.play(0)
        assert cached == CONTINUE and db['ds'] == (3, 2) and 'profile' not in db
        outcome, app = r.play(1)
        opened, reader = r.reader()
        assert app['size'] == reader['size'] == (w, h)
        assert app['avc'] == reader['avc'] == (True,)
        assert app['profile'] == reader['profile']
        failed = w not in (3840, 4096) and not (profile and w >= 4096)
        rc, code = app['profile']
        assert rc == (3 if failed else 0)
        assert app['mp4'] == app['record'] == reader['reader'] == (rc,)
        assert app['mpr'] == ((2,) if failed else (0,))
        assert app['model_error'] == ((0xbd,) if failed else (0,))
        assert 'stream' not in app and 'stream' not in reader
        if failed:
            assert opened == OPEN_ERROR and reader['open_reply'] == (0x40000003, 3)
            assert r.consume(reader['open_reply']) == 0x114ed4
            assert reader['error_callback'] == (3,) and reader['completion'] == (0x1010, 2)
            start_trace = r.finish_start(r.completion)
            assert start_trace == [
                ('start_status', 0xbd), ('event', EVENT, 1), ('flags', 1, 1)]
            assert r.screen(start_trace[1][2], 1) == 0x41e
        else:
            assert opened == OPEN_OK and r.completion is None
            expected = 0x17a0033 if c.depth == 10 and c.kbps in (100000, 140000) else 0x1640033
            assert code == expected
        resolution = {(4096, 2160): 6, (7680, 4320): 4}.get((w, h), 3)
        assert app['resolution'] == reader['resolution'] == (resolution,)
        assert app['ds'] == ((0, 0) if failed else (3, 2 if resolution == 3 else 0))
        denied = failed or resolution != 3
        assert outcome == (REJECT if denied else CONTINUE)
        assert app['decision'] == (int(denied),)
        if denied:
            assert app['event'] == (EVENT, 1) and app['flags'] == (1, 1)
            assert r.screen(app['event'][1], 1) == 0x41e
        else:
            assert 'event' not in app
        prop = r.run(0x10ccec, 0, w, h, RATE, 1)
        expected = {3840: 0x1c, 4096: 0x29, 7680: 0x3b}.get(w, 0x3b if stream and 3840 < w < 7680 else 0)
        assert prop == expected
        output = '-' if code is None else hex(code)
        print(f'  {w}x{h} {c.depth} {c.kbps} | {rc}/{output} {resolution} {app["mpr"][0]} '
              f'{app["model_error"][0]:#x} {app["ds"]} {app["decision"][0]} | {rc} {prop:#x}')
    assert r.consume((0x40000003, 0)) == 0x114d38
    assert r.finish_start(struct.pack('<III', 0x1010, 0, 0)) == [
        ('start_status', 0), ('flags', 0, 0)]
    r.parse(Clip(3840, 2560))
    assert r.play(1, selector=1)[1]['event'] == (EVENT, 5)
    print('  Cached nominal record passed the predicate. PAL control sent reason 5.')
    print('  For every reader error 3: callback 3, completion (0x1010, 2), model 0xbd, event (0x010000db, 1).')


def main():
    for pc, pair in PATCHES.items():
        for data in pair:
            _, _, op, args = next(MD.disasm_lite(bytes.fromhex(data), pc))
            print(f'libmpr.so VA={pc:#x} offset={M.offset(pc):#x} {data} {op} {args}')
    for patches in [(), (STREAM,), (PROFILE,), (PROFILE, STREAM)]:
        r = Replay({pc: PATCHES[pc] for pc in patches})
        if not patches:
            check_predicate(r)
            check_ui(r)
        check_routes(r, PROFILE in patches, STREAM in patches)
        del r
    for name, width, height, edits, prop in [
        ('pb4992_v1', 4992, 3328, {0x10cda0: ('00c08352', '00708252'),
                                   0x10cdac: ('7f404671', '2c000014')}, 0x1c),
        ('pb57map_v1', 5760, 3840, {0x10cda0: ('00c08352', '00d08252')}, 0x3b),
    ]:
        for profile in (False, True):
            changes = edits | ({PROFILE: PATCHES[PROFILE]} if profile else {})
            r = Replay(changes)
            r.parse(Clip(width, height))
            stop, app = r.play(1)
            opened, reader = r.reader()
            stream = r.run(0x10ccec, 0, width, height, RATE, 1)
            assert stream == prop
            assert stop == (CONTINUE if profile else REJECT)
            assert opened == (OPEN_OK if profile else OPEN_ERROR)
            print(f'{name} + profile={profile}: decision={app["decision"][0]}, '
                  f'reader={reader["reader"][0]}, separate stream={stream:#x}')
            del r
    print('All assertions passed.')


if __name__ == '__main__':
    main()
