"""Minimal Unicorn model of the A7 IV for running a built libJit helper (readcheck.c levels 5/6/8 and 18/19/20) offline.
Written for the local og-30p test (2026-12-12); the model is ours, the helper is Arcane Lantern's readcheck.c (GPL-3.0-only).
Coprocessor memory: cpapp-b.bin at 0x108000 + a sensor object chain + the 30 stored drive-parameter records (emu2.py, NTSC or PAL).
av-cam.bin at physical 0x401000000; libmpr.so mapped in the process at LM_AT. Every write is recorded."""
import struct
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_INTR, UC_HOOK_CODE, UC_PROT_ALL
from unicorn import arm64_const as R

LOAD, STACK, STUBS, HEAP = 0x10000000, 0x20000000, 0x30000000, 0x40000000
AVCAM_PHYS, BUFPHYS, LM_AT = 0x401000000, 0x410000000, 0x7F82D15000
CP_BASE = 0x108000
IMAGER, CTRL, OBJ, RECS, IDS, REC = 0x12B9CE0, 0x2300000, 0x2300800, 0x1FD1224, 0xC98330, 0x15C
RESULT = "/tmp_wbshd/readcheck_result.txt"
pg = lambda n: (n + 0xFFF) & ~0xFFF

class CP:
    def __init__(self, image, records):
        self.m = {}; self.image = image
        for k, v in enumerate(image): pass
        self.over = bytearray(0)
        self.extra = {}
        self.put(IMAGER, struct.pack('<I', CTRL)); self.put(CTRL + 0x684, struct.pack('<I', OBJ))
        self.put(OBJ, struct.pack('<IIIII', 0xC995A4, 30, IDS, 0, RECS))
        ids = struct.unpack_from('<30I', image, IDS - CP_BASE)
        for i, mode in enumerate(ids): self.put(RECS + i * REC, records[mode])
        self.base = dict(self.extra); self.writes = []
    def put(self, a, b):
        for k, x in enumerate(b): self.extra[a + k] = x
    def get(self, a, n):
        out = bytearray(n)
        for k in range(n):
            x = a + k
            if x in self.extra: out[k] = self.extra[x]
            elif CP_BASE <= x < CP_BASE + len(self.image): out[k] = self.image[x - CP_BASE]
        return bytes(out)
    def write(self, a, b):
        self.writes.append((a, bytes(b))); self.put(a, b)
    def changed(self):
        res = {}
        for a, v in self.extra.items():
            orig = self.base.get(a, self.image[a - CP_BASE] if CP_BASE <= a < CP_BASE + len(self.image) else 0)
            if v != orig: res[a] = (orig, v)
        return res

class Run:
    def __init__(self, so, level, cp=None, av=None, lm=None, files=None, lose_write=None):
        self.uc = uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.level, self.cp, self.out, self.bad = level, cp, {}, None
        self.av = bytearray(av) if av is not None else None
        self.lm_len = pg(len(lm)) if lm is not None else 0
        self.files = files or {}
        self.fds, self.nextfd, self.maps, self.heap = {}, 3, {}, HEAP
        self.lose_write, self.nwrites = lose_write, 0
        e = ELFFile(open(so, 'rb')) if isinstance(so, str) else so
        hi = max(s['p_vaddr'] + s['p_memsz'] for s in e.iter_segments() if s['p_type'] == 'PT_LOAD')
        uc.mem_map(LOAD, pg(hi)); 
        for s in e.iter_segments():
            if s['p_type'] == 'PT_LOAD': uc.mem_write(LOAD + s['p_vaddr'], s.data())
        uc.mem_map(STACK - 0x100000, 0x100000); uc.mem_map(STUBS, 0x1000); uc.mem_map(HEAP, 0x1000000)
        uc.mem_write(STUBS, b'\x1f\x20\x03\xd5' * 1024)   # nop sled; hooked
        dynsym = e.get_section_by_name('.dynsym'); self.imports = {}
        n = 0
        for sec in e.iter_sections():
            if not isinstance(sec, RelocationSection): continue
            for r in sec.iter_relocations():
                t = r['r_info_type']
                if t == 1027:   # R_AARCH64_RELATIVE
                    uc.mem_write(LOAD + r['r_offset'], struct.pack('<Q', LOAD + r['r_addend']))
                elif t in (1025, 1026, 257):  # GLOB_DAT, JUMP_SLOT, ABS64
                    name = dynsym.get_symbol(r['r_info_sym']).name
                    sym = dynsym.get_symbol(r['r_info_sym'])
                    if sym['st_shndx'] != 'SHN_UNDEF': addr = LOAD + sym['st_value']
                    else:
                        addr = STUBS + 0x10 * n; n += 1; self.imports[addr] = name
                    uc.mem_write(LOAD + r['r_offset'], struct.pack('<Q', addr + r['r_addend']))
                else: raise RuntimeError('reloc %d' % t)
        ia = e.get_section_by_name('.init_array')
        self.ctors = [struct.unpack_from('<Q', bytes(uc.mem_read(LOAD + ia['sh_addr'] + 8 * k, 8)))[0] for k in range(ia['sh_size'] // 8)]
        if lm is not None:
            uc.mem_map(LM_AT, self.lm_len); uc.mem_write(LM_AT, lm)
            self.files['/proc/self/maps'] = (b"00400000-00409000 r-xp 00000000 fc:8f 81970 /usr/bin/im.elf\n"
                + b"%x-%x r-xp 00000000 fc:8f 55354 /usr/lib/libmpr.so\n" % (LM_AT, LM_AT + self.lm_len))
        uc.hook_add(UC_HOOK_INTR, self.on_svc)
        uc.hook_add(UC_HOOK_CODE, self.on_stub, begin=STUBS, end=STUBS + 0xFFF)
    def x(self, n): return self.uc.reg_read(getattr(R, 'UC_ARM64_REG_X%d' % n))
    def ret(self, v):
        self.uc.reg_write(R.UC_ARM64_REG_X0, v & 0xFFFFFFFFFFFFFFFF)
    def cstr(self, a):
        s = b''
        while True:
            c = bytes(self.uc.mem_read(a, 1))
            if c == b'\0': return s.decode()
            s += c; a += 1
    def buf_va(self, phys):
        for va, (ph, ln, kind) in self.maps.items():
            if kind == 'mem' and ph <= phys < ph + ln: return va + phys - ph
        return None
    def on_stub(self, uc, addr, size, _):
        name = self.imports.get(addr)
        if name is None: return
        if name == '_Z9dmm_allocjPj':
            uc.mem_write(self.x(1), struct.pack('<I', 7)); self.ret(BUFPHYS)
        elif name == '_Z8dmm_freej': self.ret(0)
        elif name == 'sen_dma_transfer':
            d, src, dst, n = self.x(0) & 0xFFFFFFFF, self.x(1), self.x(2), self.x(3) & 0xFFFFFFFF
            cpa, bp = (src, dst) if d == 0 else (dst, src)
            if cpa & 63 or n & 63 or not 0 < n <= 4096 or bp != BUFPHYS:
                self.bad = 'bad transfer %d %#x %#x %d' % (d, src, dst, n); uc.emu_stop(); return
            va = self.buf_va(BUFPHYS)
            if d == 0: uc.mem_write(va, self.cp.get(cpa, n))
            else:
                self.nwrites += 1
                if self.lose_write != self.nwrites: self.cp.write(cpa, bytes(uc.mem_read(va, n)))
            self.ret(0)
        else:
            self.bad = 'unexpected import ' + name; uc.emu_stop(); return
        uc.reg_write(R.UC_ARM64_REG_PC, self.x(30))
    def on_svc(self, uc, intno, _):
        nr = self.x(8); a = [self.x(i) for i in range(6)]
        r = -38
        if nr == 56:   # openat
            p = self.cstr(a[1])
            if p in ('/dev/mem', '/proc/self/mem') or p in self.files or p == RESULT:
                fd = self.nextfd; self.nextfd += 1
                self.fds[fd] = [p, 0]
                if p == RESULT: self.out[p] = b''
                r = fd
            else: r = -2
        elif nr == 57: self.fds.pop(a[0], None); r = 0
        elif nr == 63:
            f = self.fds.get(a[0])
            if f and f[0] in self.files:
                d = self.files[f[0]][f[1]:f[1] + a[2]]; uc.mem_write(a[1], d); f[1] += len(d); r = len(d)
            else: r = -9
        elif nr == 64:
            f = self.fds.get(a[0]); d = bytes(uc.mem_read(a[1], a[2]))
            if f and f[0] == RESULT: self.out[RESULT] += d
            r = a[2]
        elif nr == 61: r = 0
        elif nr == 175: r = 0
        elif nr == 113: uc.mem_write(a[1], b'\0' * 16); r = 0
        elif nr == 222:   # mmap
            ln, prot, flags, fd, off = a[1], a[2], a[3], a[4], a[5]
            va = self.heap; self.heap += pg(ln) + 0x1000
            if flags & 0x20: self.maps[va] = (0, pg(ln), 'anon'); r = va
            else:
                f = self.fds.get(fd)
                if not f or f[0] != '/dev/mem': r = -9
                elif off == (BUFPHYS & ~0xFFF): self.maps[va] = (off, pg(ln), 'mem'); r = va
                elif self.av is not None and AVCAM_PHYS <= off and off + ln <= AVCAM_PHYS + len(self.av):
                    uc.mem_write(va, bytes(self.av[off - AVCAM_PHYS:off - AVCAM_PHYS + ln])); self.maps[va] = (off, ln, 'av'); r = va
                else: self.bad = 'mmap of unexpected phys %#x len %#x' % (off, ln); r = -1
        elif nr == 215:
            m = self.maps.pop(a[0], None)
            if m and m[2] == 'av': self.av[m[0] - AVCAM_PHYS:m[0] - AVCAM_PHYS + m[1]] = uc.mem_read(a[0], m[1])
            r = 0
        elif nr in (67, 68):   # pread64 / pwrite64
            f = self.fds.get(a[0]); buf, n, off = a[1], a[2], a[3]
            if f and f[0] == '/proc/self/mem':
                if not (LM_AT <= off and off + n <= LM_AT + self.lm_len): self.bad = '/proc/self/mem outside libmpr %#x' % off; r = -14
                elif nr == 67: uc.mem_write(buf, bytes(uc.mem_read(off, n))); r = n
                else:
                    self.nwrites += 1
                    if self.lose_write != self.nwrites: uc.mem_write(off, bytes(uc.mem_read(buf, n)))
                    r = n
            elif f and f[0] == '/dev/mem' and nr == 67:
                # the kernel's view: the av-cam bytes as currently mapped (shared) or as stored
                data = None
                for va, (ph, ln, kind) in self.maps.items():
                    if kind == 'av' and ph <= off and off + n <= ph + ln: data = bytes(uc.mem_read(va + off - ph, n))
                if data is None and self.av is not None and AVCAM_PHYS <= off: data = bytes(self.av[off - AVCAM_PHYS:off - AVCAM_PHYS + n])
                if data is None: r = -14
                else: uc.mem_write(buf, data); r = n
            else: self.bad = 'pread/pwrite on %r' % (f,); r = -9
        else:
            self.bad = 'syscall %d' % nr
        self.ret(r)
    def go(self):
        RET = STUBS + 0xF00
        for c in self.ctors:
            self.uc.reg_write(R.UC_ARM64_REG_SP, STACK - 0x1000); self.uc.reg_write(R.UC_ARM64_REG_X30, RET)
            self.uc.emu_start(c, RET, count=500_000_000)
        return self
    def text(self): return self.out.get(RESULT, b'').decode('utf8', 'replace')
    def lm_now(self): return bytes(self.uc.mem_read(LM_AT, self.lm_len))
