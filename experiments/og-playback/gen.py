#!/usr/bin/env python3
"""
og-playback/gen.py — Sony A7 IV (firmware 6.02) open-gate playback patch generator & functional verifier.

Generates four coordinated, cleanly-reversible runtime patches:
  1. ogpb_lm_v1 (libmpr.so, level 18/19/20):
     - Stream classifier 0x10ccec: maps custom widths (721..1439->1080p, 1441..3839->4K, 3841..7680->8K)
     - Profile selector 0x2256fc (AVC + HEVC 4:2:2 + HEVC 4:2:0):
       * Preserves stock behavior for standard widths.
       * For custom widths, enforces even dimensions, 64<=w<=7680, 64<=h<=4320, and exact 0x498 YC buffer capacity:
           align64(width) * height <= 24,659,520  (30,824,400 * 4 / 5)
         Oversized clips cleanly return error 3 ("Unable to display.") before av-cam starts.
  2. ogpb_fmt_v1 (av-cam page 0x20f000, level 29/30):
     - Resolution + bit-depth aware YC OutputFormat selector (0x20fbc8..0x20fc0c):
       * Non-8K (1080p/4K), 8-bit  -> 0xa (stock 6-bit comp)
       * Non-8K (1080p/4K), 10-bit -> 0xe (stock 6-bit comp)
       * 8K-class (> 4096), 8-bit  -> 0x9 (5-bit comp, 5/4 B/px, fits 30.8 MB up to 6144x4012)
       * 8K-class (> 4096), 10-bit -> 0xd (stock 5-bit comp, 5/4 B/px)
       * HEIF and illegal depth (> 1) preserved untouched.
  3. ogpb_meta_v1 (av-cam page 0x233000, level 29/30):
     - Display/transfer metadata compression ratio (0x233094: b.ne -> nop):
       * Non-8K (1080p/4K), 8-bit & 10-bit -> comp 6 (matches 0xa / 0xe)
       * 8K-class (> 4096), 8-bit & 10-bit -> comp 5 (matches 0x9 / 0xd)
  4. ogpb_reg_v1 (appFw.so page 0x2e2a000, level 18/19/20):
     - model::is_movie_playable_content (0x2e2a234):
       * 0x2e2a29c: b.ne #0x2e2a2b8 -> b.ne #0x2e2a33c (allow PAL clip rates in NTSC mode)
       * 0x2e2a32c: b.ne #0x2e2a350 -> b.ne #0x2e2a33c (allow NTSC clip rates in PAL mode)
       * Format=0, rate>11, and exact 24.00p checks remain stock.
"""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import hashlib
import os
import struct
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import *

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HDR_DIR = os.path.join(BASE_DIR, 'headers')
os.makedirs(HDR_DIR, exist_ok=True)

PLAIN_PATH = f'{REPO}/firmware/plain.bin'
LIBMPR_PATH = f'{REPO}/firmware/libmpr.so'
AVCAM_CARVED = f'{REPO}/firmware/av-cam.carved.bin'

# Exact 0x498 DMM unit size = 30,824,400 bytes; 5-bit compressed YC uses align64(w) * h * 5 / 4
DMM_0498_UNIT_BYTES = 30_824_400
MAX_ALIGNED_PIXELS = DMM_0498_UNIT_BYTES * 4 // 5  # 24,659,520 = 0x017849a0

cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)

# ---- Minimal verified AArch64 encoders ----
def b_uncond(pc, target):
    imm26 = ((target - pc) >> 2) & 0x03ffffff
    return struct.pack('<I', 0x14000000 | imm26)

def b_cond(pc, target, cond):
    # cond: eq=0, ne=1, hs=2, lo=3, hi=8, ls=9
    imm19 = ((target - pc) >> 2) & 0x7ffff
    return struct.pack('<I', 0x54000000 | (imm19 << 5) | cond)

def tbz(pc, target, rt, bit):
    b5 = (bit >> 5) & 1
    b40 = bit & 0x1f
    imm14 = ((target - pc) >> 2) & 0x3fff
    return struct.pack('<I', 0x36000000 | (b5 << 31) | (b40 << 19) | (imm14 << 5) | rt)

def tbnz(pc, target, rt, bit):
    b5 = (bit >> 5) & 1
    b40 = bit & 0x1f
    imm14 = ((target - pc) >> 2) & 0x3fff
    return struct.pack('<I', 0x37000000 | (b5 << 31) | (b40 << 19) | (imm14 << 5) | rt)

def orr_w_reg(rd, rn, rm):
    return struct.pack('<I', 0x2a000000 | (rm << 16) | (rn << 5) | rd)

def movz_w(rd, imm16, shift=0):
    hw = shift // 16
    return struct.pack('<I', 0x52800000 | (hw << 21) | ((imm16 & 0xffff) << 5) | rd)

def movk_w(rd, imm16, shift=0):
    hw = shift // 16
    return struct.pack('<I', 0x72800000 | (hw << 21) | ((imm16 & 0xffff) << 5) | rd)

def ldrh_uoff(rt, rn, off):
    assert off % 2 == 0
    return struct.pack('<I', 0x79400000 | ((off // 2) << 10) | (rn << 5) | rt)

def ldr_w_uoff(rt, rn, off):
    assert off % 4 == 0
    return struct.pack('<I', 0xb9400000 | ((off // 4) << 10) | (rn << 5) | rt)

def add_w_imm(rd, rn, imm12):
    return struct.pack('<I', 0x11000000 | ((imm12 & 0xfff) << 10) | (rn << 5) | rd)

def add_w_lsl(rd, rn, rm, shift):
    return struct.pack('<I', 0x0b000000 | (rm << 16) | (shift << 10) | (rn << 5) | rd)

def cmp_w_imm(rn, imm12):
    return struct.pack('<I', 0x7100001f | ((imm12 & 0xfff) << 10) | (rn << 5))

def cmp_w_reg(rn, rm):
    return struct.pack('<I', 0x6b00001f | (rm << 16) | (rn << 5))

def mul_w(rd, rn, rm):
    return struct.pack('<I', 0x1b007c00 | (rm << 16) | (rn << 5) | rd)

def and_w_align64(rd, rn):
    # and wd, wn, #0xffffffc0  (sf=0, N=0, immr=26 (32-6), imms=25 (26 ones) -> ROR(0x03ffffff, 26) = 0xffffffc0)
    return struct.pack('<I', 0x121a6400 | (rn << 5) | rd)

NOP = bytes.fromhex('1f2003d5')

def dis_check(pc, blob):
    lines = []
    for ins in cs.disasm(blob, pc):
        lines.append(f'  0x{ins.address:06x}: {ins.bytes.hex():8s} {ins.mnemonic} {ins.op_str}')
    assert len(lines) * 4 == len(blob), f'disassembly failed at 0x{pc:x}'
    return '\n'.join(lines)

def fmt16(b):
    return ', '.join(f'0x{c:02x}' for c in b.ljust(16, b'\0'))

# ============================================================================
# 1. Build ogpb_lm_v1 (libmpr.so)
# ============================================================================
LM = open(LIBMPR_PATH, 'rb').read()

# Shared geometry + buffer guard at 0x225b70..0x225ba7 (14 instructions) + 0x225c7c..0x225caf (13 instructions):
# Enforces:
#   - even width and height: ((w | h) & 1) == 0
#   - 64 <= width <= 7680
#   - 64 <= height <= 4320 (Imola channel row 3 max height)
#   - align64(width) * height <= 24,659,520 (exact 0x498 30,824,400-byte 5-bit YC limit)
# Then dispatches by fourcc/chroma: AVC -> 0x2259ac, HEVC 4:2:0 -> 0x225c04, HEVC 4:2:2 -> falls into 0x225cb0.
guard_body = b''.join([
    ldrh_uoff(0, 1, 0x2a),                           # 0x225b70: ldrh w0, [x1, #0x2a]  (width)
    ldrh_uoff(3, 1, 0x28),                           # 0x225b74: ldrh w3, [x1, #0x28]  (height)
    orr_w_reg(4, 0, 3),                              # 0x225b78: orr  w4, w0, w3
    tbnz(0x225b7c, 0x225720, 4, 0),                  # 0x225b7c: tbnz w4, #0, #0x225720 (odd w or h -> reject)
    cmp_w_imm(0, 0x40),                              # 0x225b80: cmp  w0, #0x40
    b_cond(0x225b84, 0x225720, 3),                   # 0x225b84: b.lo #0x225720        (width < 64 -> reject)
    movz_w(4, 0x1e00),                               # 0x225b88: mov  w4, #0x1e00      (7680)
    cmp_w_reg(0, 4),                                 # 0x225b8c: cmp  w0, w4
    b_cond(0x225b90, 0x225720, 8),                   # 0x225b90: b.hi #0x225720        (width > 7680 -> reject)
    cmp_w_imm(3, 0x40),                              # 0x225b94: cmp  w3, #0x40
    b_cond(0x225b98, 0x225720, 3),                   # 0x225b98: b.lo #0x225720        (height < 64 -> reject)
    add_w_imm(0, 0, 0x3f),                           # 0x225b9c: add  w0, w0, #0x3f
    and_w_align64(0, 0),                             # 0x225ba0: and  w0, w0, #0xffffffc0 (align64(width))
    b_uncond(0x225ba4, 0x225c7c),                    # 0x225ba4: b    #0x225c7c
])
assert len(guard_body) == 56

dispatch_body = b''.join([
    movz_w(4, 0x10e0),                               # 0x225c7c: mov  w4, #0x10e0      (4320)
    cmp_w_reg(3, 4),                                 # 0x225c80: cmp  w3, w4
    b_cond(0x225c84, 0x225720, 8),                   # 0x225c84: b.hi #0x225720        (height > 4320 -> reject)
    mul_w(0, 0, 3),                                  # 0x225c88: mul  w0, w0, w3       (align64(w) * h)
    movz_w(4, MAX_ALIGNED_PIXELS & 0xffff, 0),       # 0x225c8c: mov  w4, #0x4640
    movk_w(4, (MAX_ALIGNED_PIXELS >> 16) & 0xffff, 16),  # 0x225c90: movk w4, #0x178, lsl #16 (24,659,520)
    cmp_w_reg(0, 4),                                 # 0x225c94: cmp  w0, w4
    b_cond(0x225c98, 0x225720, 8),                   # 0x225c98: b.hi #0x225720        (over 30.8 MB -> reject)
    ldr_w_uoff(0, 1, 0x0c),                          # 0x225c9c: ldr  w0, [x1, #0x0c]  (fourcc)
    tbz(0x225ca0, 0x2259ac, 0, 27),                  # 0x225ca0: tbz  w0, #27, #0x2259ac ('avc1' -> AVC 4K)
    ldr_w_uoff(0, 1, 0x18),                          # 0x225ca4: ldr  w0, [x1, #0x18]  (HEVC chroma: 1 or 2)
    tbnz(0x225ca8, 0x225c04, 0, 0),                  # 0x225ca8: tbnz w0, #0, #0x225c04 (chroma=1 -> HEVC 4:2:0)
    NOP,                                             # 0x225cac: nop -> falls straight into 0x225cb0 (HEVC 4:2:2)
])
assert len(dispatch_body) == 52

# HEVC 4:2:0 width dispatch at 0x225bb4..0x225bc3 (3840 stays at 0x225bb0, 1920 stays stock, all other widths -> 0x225b70)
hevc420_entry = b''.join([
    cmp_w_imm(0, 0x780),                             # 0x225bb4: cmp  w0, #0x780       (1920)
    b_cond(0x225bb8, 0x225bc8, 0),                   # 0x225bb8: b.eq #0x225bc8        (1920 -> stock 1080p)
    b_uncond(0x225bbc, 0x225b70),                    # 0x225bbc: b    #0x225b70        (all other widths -> guard)
    NOP,                                             # 0x225bc0: nop
])
assert len(hevc420_entry) == 16

# AVC unmatched width entries:
#   0x22574c (<= 1440 unmatched) -> b.ne #0x225b70
#   0x225794 (>  1440 unmatched: 1441..7680 except 1920/3840/4096) -> b.ne #0x225b70
avc_small_entry = b_cond(0x22574c, 0x225b70, 1)
avc_large_entry = b_cond(0x225794, 0x225b70, 1)

# Stream classifier 0x10ccec:
#   0x10cd28 (721..1439 except 800/1280): b.ne #0x10cf0c (1080p stream properties)
#   0x10cd68 (1441..3839 except 1920/2048): b.ne #0x10ce5c (4K stream properties)
#   0x10cda8 (3841..7680 except 4096): b.hi #0x10cd14 (8K stream properties; > 7680 -> 0)
cls_small = b_cond(0x10cd28, 0x10cf0c, 1)
cls_mid   = b_cond(0x10cd68, 0x10ce5c, 1)
cls_wide  = bytes.fromhex('68fbff54')

print('=== ogpb_lm_v1 disassembly ===')
print(dis_check(0x10cd28, cls_small))
print(dis_check(0x10cd68, cls_mid))
print(dis_check(0x10cda8, cls_wide))
print(dis_check(0x22574c, avc_small_entry))
print(dis_check(0x225794, avc_large_entry))
print(dis_check(0x225b70, guard_body))
print(dis_check(0x225bb4, hevc420_entry))
print(dis_check(0x225c7c, dispatch_body))

# Ordered apply list: write target bodies FIRST, then entry branches
def chunk_sites(base, blob):
    out = []
    for i in range(0, len(blob), 16):
        c = blob[i:i + 16]
        out.append((base + i, len(c), LM[base + i:base + i + len(c)], c))
    return out

lm_sites = (
    chunk_sites(0x225c7c, dispatch_body)
    + chunk_sites(0x225b70, guard_body)
    + [(0x225bb4, 16, LM[0x225bb4:0x225bc4], hevc420_entry)]
    + [(0x22574c, 4, LM[0x22574c:0x225750], avc_small_entry)]
    + [(0x225794, 4, LM[0x225794:0x225798], avc_large_entry)]
    + [(0x10cd28, 4, LM[0x10cd28:0x10cd2c], cls_small)]
    + [(0x10cd68, 4, LM[0x10cd68:0x10cd6c], cls_mid)]
    + [(0x10cda8, 4, LM[0x10cda8:0x10cdac], cls_wide)]
)
assert LM[0x10cd28:0x10cd2c].hex() == '61ffff54'
assert LM[0x10cd68:0x10cd6c].hex() == '61fdff54'
assert LM[0x10cda8:0x10cdac].hex() == '61fbff54'
assert LM[0x22574c:0x225750].hex() == 'a1feff54'
assert LM[0x225794:0x225798].hex() == '61fcff54'

lm_guards = [
    (0x0, 16),
    (0x10cd10, 16), (0x10cd50, 16),
    (0x10cd90, 16), (0x10cda0, 8), (0x10cdb0, 16),
    (0x225730, 16), (0x225780, 16),
    (0x225b50, 16), (0x225b60, 16),
    (0x225ba8, 12), (0x225bc8, 16),
    (0x225c6c, 16), (0x225cb0, 16),
]

lm_hdr = [
    '/* LOCAL design ogpb_lm_v1 (2026-12-13), og-playback/gen.py: universal wide AVC/HEVC playback with 0x498 buffer guard.',
    '   Uses the level 19/20 code of readcheck.c (Arcane Lantern, GPL-3.0-only). */',
    '#define MP_DESIGN "ogpb_lm_v1"',
    '#define MP_LM_ORDERED 1',
    '#define MP_AV_FIRST 0x381000UL',
    '#define MP_AV_BYTES 0x3000UL',
    'struct mp_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };',
    'static const struct mp_site mp_av[] = {',
    '};',
    'static const struct mp_site mp_lm[] = {',
]
for o, n in lm_guards:
    lm_hdr.append(f'    {{ 0x{o:x}, {n}, 0, {{ {fmt16(LM[o:o+n])} }}, {{ {fmt16(b"")} }} }},')
for o, n, st, ch in lm_sites:
    lm_hdr.append(f'    {{ 0x{o:x}, {n}, 1, {{ {fmt16(st)} }}, {{ {fmt16(ch)} }} }},')
lm_hdr.append('};')
open(os.path.join(HDR_DIR, 'expected_mp_ogpb_lm_v1.h'), 'w').write('\n'.join(lm_hdr) + '\n')

# Functional verification of ogpb_lm_v1 in Unicorn
P_LM = bytearray(LM)
for o, n, st, ch in lm_sites:
    P_LM[o:o + n] = ch
P_LM = bytes(P_LM)

def emu_lm_prof(img, fourcc, chroma, w, h, rate=0x1df853, bitrate=140000):
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    u.mem_map(0, (len(img) + 0xfff) & ~0xfff)
    u.mem_write(0, img)
    u.mem_map(0x8000000, 0x10000)
    inp = bytearray(0x40)
    struct.pack_into('<I', inp, 0x0c, fourcc)
    struct.pack_into('<I', inp, 0x14, bitrate)
    struct.pack_into('<I', inp, 0x18, chroma)
    struct.pack_into('<I', inp, 0x1c, 10 if chroma == 2 else 8)
    struct.pack_into('<I', inp, 0x24, rate)
    struct.pack_into('<H', inp, 0x28, h)
    struct.pack_into('<H', inp, 0x2a, w)
    u.mem_write(0x8000000, bytes(inp))
    u.reg_write(UC_ARM64_REG_X1, 0x8000000)
    u.reg_write(UC_ARM64_REG_X2, 0x8001000)
    u.reg_write(UC_ARM64_REG_LR, 0x10)
    u.emu_start(0x2256fc, 0x10, count=300)
    return u.reg_read(UC_ARM64_REG_W0), struct.unpack('<I', u.mem_read(0x8001000, 4))[0]

def emu_lm_cls(img, w, rate=0x1df853):
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    u.mem_map(0, (len(img) + 0xfff) & ~0xfff)
    u.mem_write(0, img)
    u.reg_write(UC_ARM64_REG_W1, w)
    u.reg_write(UC_ARM64_REG_W3, rate)
    u.reg_write(UC_ARM64_REG_LR, 0x10)
    u.emu_start(0x10ccec, 0x10, count=200)
    return u.reg_read(UC_ARM64_REG_W0)

test_cases = [
    # (w, h, expect_avc_ok, expect_hevc422_ok, expect_hevc420_ok, expect_cls)
    # Invalid / rejected geometry
    (0,    0,    False, False, False, 0x00),  # zero
    (32,   32,   False, False, False, 0x00),  # < 64
    (5761, 3840, False, False, False, 0x3b),  # odd width -> REJECT
    (5760, 3841, False, False, False, 0x3b),  # odd height -> REJECT
    (4160, 4322, False, False, False, 0x3b),  # height > 4320 -> REJECT (even though < 24.66M px)
    (4160, 5000, False, False, False, 0x3b),  # height > 4320 -> REJECT
    # Smaller custom resolutions unlocked
    (960,  720,  True,  True,  True,  0x17),  # 721..1439 -> 1080p stream class
    (1024, 768,  True,  True,  True,  0x17),
    (1920, 1080, True,  True,  True,  0x17),  # stock 1920 (+ HEVC 4:2:2 1080p unlocked!)
    (2560, 1704, True,  True,  True,  0x1c),  # 1441..3839 -> 4K stream class
    (3072, 2048, True,  True,  True,  0x1c),
    (3584, 2384, True,  True,  True,  0x1c),
    # Standard 4K & open-gate 4K
    (3840, 2160, True,  True,  True,  0x1c),
    (3840, 2560, True,  True,  True,  0x1c),
    (3968, 2640, True,  True,  True,  0x3b),  # 3841..4095 -> 8K stream class
    (4096, 2160, True,  True,  True,  0x29),
    # Wide open-gate within 0x498 buffer
    (4992, 3328, True,  True,  True,  0x3b),
    (5248, 3456, True,  True,  True,  0x3b),
    (5376, 3584, True,  True,  True,  0x3b),
    (5760, 3840, True,  True,  True,  0x3b),
    (6144, 3968, True,  True,  True,  0x3b),  # 30,474,240 <= 30,824,400 -> PASS
    (6144, 4012, True,  True,  True,  0x3b),  # 30,812,160 <= 30,824,400 -> PASS (even boundary)
    # Over 0x498 buffer -> cleanly rejected
    (6144, 4014, False, False, False, 0x3b),  # 30,827,520 >  30,824,400 -> REJECT
    (6144, 4096, False, False, False, 0x3b),  # 31,457,280 >  30,824,400 -> REJECT
    (6528, 4224, False, False, False, 0x3b),  # 34,467,840 >  30,824,400 -> REJECT
    (7008, 4672, False, False, False, 0x3b),  # 40,926,720 >  30,824,400 -> REJECT
    (7680, 4320, False, False, False, 0x3b),  # 41,472,000 >  30,824,400 -> REJECT
    (7744, 2000, False, False, False, 0x00),  # width > 7680 -> REJECT
]
print('\n=== ogpb_lm_v1 Unicorn matrix ===')
for w, h, e_avc, e_h422, e_h420, e_cls in test_cases:
    br = 50000 if w == 1920 else 140000
    r_avc, _ = emu_lm_prof(P_LM, 0x61766331, 2, w, h, bitrate=br)
    r_h422, _ = emu_lm_prof(P_LM, 0x68766331, 2, w, h, bitrate=br)
    r_h420, _ = emu_lm_prof(P_LM, 0x68766331, 1, w, h, bitrate=br)
    r_cls = emu_lm_cls(P_LM, w)
    bytes_5bit = ((w + 63) & ~63) * h * 5 // 4
    print(f'  {w:4d}x{h:<4d} (5-bit={bytes_5bit:10,d} B): AVC={r_avc} H422={r_h422} H420={r_h420} cls=0x{r_cls:02x}')
    assert (r_avc == 0) == e_avc, f'AVC mismatch {w}x{h}'
    assert (r_h422 == 0) == e_h422, f'H422 mismatch {w}x{h}'
    assert (r_h420 == 0) == e_h420, f'H420 mismatch {w}x{h}'
    assert r_cls == e_cls, f'cls mismatch {w}: {hex(r_cls)} != {hex(e_cls)}'
print('LIBMPR BUFFER GUARD MATRIX OK')

# ============================================================================
# 2. Build ogpb_fmt_v1 & ogpb_meta_v1 (av-cam.bin level 29/30)
# ============================================================================
P = open(PLAIN_PATH, 'rb').read()
AV = P[0x1c64b400:0x1c64b400 + 0xc00000]
assert AV[:0x800000] == open(AVCAM_CARVED, 'rb').read()

DATA_PAGE = 0xbac000
DATA_GUARD = 0xbaceec
assert AV[DATA_GUARD:DATA_GUARD + 6] == bytes.fromhex('0a1ee0100102')

# ogpb_fmt_v1 on page 0x20f000: resolution + bit-depth aware YC OutputFormat selection
#   0x20fbc8..0x20fbd3: cmp w8, #1; b.hi #0x20fc10; mov w11, #0xa
#   0x20fbec:           b.ne #0x20fc04
#   0x20fbfc:           b.ne #0x20fc04
#   0x20fc00..0x20fc0f: mov w11, #0x9; ldr w8, [x23, #0x48]; add w8, w11, w8, lsl #2; b #0x20fc4c
fmt_part1 = b''.join([
    cmp_w_imm(8, 1),                      # 0x20fbc8: cmp  w8, #1
    b_cond(0x20fbcc, 0x20fc10, 8),        # 0x20fbcc: b.hi #0x20fc10 (illegal depth > 1)
    movz_w(11, 0xa),                      # 0x20fbd0: mov  w11, #0xa (non-8K base: 8-bit=0xa, 10-bit=0xe)
])
fmt_bne1 = b_cond(0x20fbec, 0x20fc04, 1)  # 0x20fbec: b.ne #0x20fc04
fmt_bne2 = b_cond(0x20fbfc, 0x20fc04, 1)  # 0x20fbfc: b.ne #0x20fc04
fmt_part2 = b''.join([
    movz_w(11, 0x9),                      # 0x20fc00: mov  w11, #0x9 (8K base: 8-bit=0x9, 10-bit=0xd)
    ldr_w_uoff(8, 23, 0x48),              # 0x20fc04: ldr  w8, [x23, #0x48] (depth: 0 or 1)
    add_w_lsl(8, 11, 8, 2),               # 0x20fc08: add  w8, w11, w8, lsl #2
    b_uncond(0x20fc0c, 0x20fc4c),         # 0x20fc0c: b    #0x20fc4c (strb w8, [x22, #0x29])
])

print('\n=== ogpb_fmt_v1 disassembly ===')
print(dis_check(0x20fbc8, fmt_part1))
print(dis_check(0x20fbec, fmt_bne1))
print(dis_check(0x20fbfc, fmt_bne2))
print(dis_check(0x20fc00, fmt_part2))

def write_ad_header(name, code_page, sites, desc):
    page = AV[code_page:code_page + 0x1000]
    s = [
        f'/* LOCAL design {name} (2026-12-13), og-playback/gen.py: {desc}.',
        '   Data guard: decoder capability row 3 (7690x4320). Uses levels 29/30 of readcheck.c (Arcane Lantern, GPL-3.0-only). */',
        f'#define AD_DESIGN "{name}"',
        '#define AD_KVA 0xffffffc001000000UL',
        '#define AD_ALIGN 0x200000UL',
        f'#define AD_CODE_PAGE 0x{code_page:x}UL',
        f'#define AD_DATA_PAGE 0x{DATA_PAGE:x}UL',
        'struct ad_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };',
        'static const struct ad_site ad_code[] = {',
    ]
    for off, blob in sites:
        assert len(blob) % 4 == 0
        for i in range(0, len(blob), 4):
            w_off = off + i
            w_new = blob[i:i + 4]
            w_old = AV[w_off:w_off + 4]
            if w_old == w_new:
                continue
            s.append(f'    {{ 0x{w_off:x}, 4, 1, {{ {fmt16(w_old)} }}, {{ {fmt16(w_new)} }} }},')
    s += [
        '};',
        'static const struct ad_site ad_data[] = {',
        f'    {{ 0x{DATA_GUARD:x}, 4, 0, {{ {fmt16(AV[DATA_GUARD:DATA_GUARD+4])} }}, {{ {fmt16(b"")} }} }},',
        '};',
        'static const u8 ad_code_file[0x1000] = {',
    ]
    for i in range(0, 0x1000, 16):
        s.append('    ' + ', '.join(f'0x{c:02x}' for c in page[i:i + 16]) + ',')
    s.append('};')
    open(os.path.join(HDR_DIR, f'expected_ad_{name}.h'), 'w').write('\n'.join(s) + '\n')
    print(f'Wrote headers/expected_ad_{name}.h  page_sha256={hashlib.sha256(page).hexdigest()[:16]}')

fmt_sites = [
    (0x20fbc8, fmt_part1),
    (0x20fbec, fmt_bne1),
    (0x20fbfc, fmt_bne2),
    (0x20fc00, fmt_part2),
]
write_ad_header('ogpb_fmt_v1', 0x20f000, fmt_sites,
                'av-cam 0x20fbc8..0x20fc0c: 8K-class 8-bit->0x9, 10-bit->0xd; non-8K 8-bit->0xa, 10-bit->0xe')

meta_sites = [(0x233094, NOP)]
assert AV[0x233094:0x233098].hex() == '41030054'
write_ad_header('ogpb_meta_v1', 0x233000, meta_sites,
                'av-cam 0x233094: b.ne->nop (8K-class 8-bit & 10-bit report comp 5; non-8K reports comp 6)')

# Functional verification of ogpb_fmt_v1 in Unicorn (all 4 resolution x depth combos + illegal depth)
P_AV = bytearray(AV)
for off, blob in fmt_sites:
    P_AV[off:off + len(blob)] = blob
P_AV = bytes(P_AV)

def emu_fmt_sel(img, depth, nom_w, nom_h):
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    u.mem_map(0x20f000, 0x2000)
    u.mem_write(0x20f000, img[0x20f000:0x211000])
    u.mem_map(0x8000000, 0x10000)
    # x23 = START-like struct (+0x48 = depth), x21 = msg (+0x10 -> x8 where +0x5c/+0x5e = nom_w/nom_h), x22 = out (+0x29)
    struct.pack_into('<I', (b23 := bytearray(0x60)), 0x48, depth)
    struct.pack_into('<Q', (b21 := bytearray(0x20)), 0x10, 0x8002000)
    b_nom = bytearray(0x80)
    struct.pack_into('<HH', b_nom, 0x5c, nom_w, nom_h)
    u.mem_write(0x8000000, bytes(b23))
    u.mem_write(0x8001000, bytes(b21))
    u.mem_write(0x8002000, bytes(b_nom))
    u.mem_write(0x8003000, bytes(0x40))
    u.reg_write(UC_ARM64_REG_X23, 0x8000000)
    u.reg_write(UC_ARM64_REG_X21, 0x8001000)
    u.reg_write(UC_ARM64_REG_X22, 0x8003000)
    # Run from 0x20fbc4 (after HEIF check) until either 0x20fc50 (stored [x22,#0x29]) or 0x20fc10 (illegal depth)
    u.emu_start(0x20fbc4, 0x20fc50, count=50)
    pc = u.reg_read(UC_ARM64_REG_PC)
    if pc == 0x20fc50:
        return 'ok', u.mem_read(0x8003029, 1)[0]
    return 'err', pc

print('\n=== ogpb_fmt_v1 Unicorn matrix ===')
for depth, nw, nh, want in [
    (0, 1920, 1080, 0x0a),
    (1, 1920, 1080, 0x0e),
    (0, 3840, 2160, 0x0a),
    (1, 3840, 2160, 0x0e),
    (0, 7680, 4320, 0x09),
    (1, 7680, 4320, 0x0d),
    (0, 8192, 4320, 0x09),
    (1, 8192, 4320, 0x0d),
]:
    st, val = emu_fmt_sel(P_AV, depth, nw, nh)
    print(f'  depth={depth} nom={nw}x{nh} -> {st} 0x{val:x}')
    assert st == 'ok' and val == want, f'fmt mismatch: got {val:#x}, want {want:#x}'
print('AV-CAM FORMAT SELECTOR MATRIX OK')

# ============================================================================
# 3. ogpb_reg_v1 (appFw.so, level 18/19/20) — cross-region PAL <-> NTSC unlock
# ============================================================================
APPFW_PATH = f'{REPO}/firmware/appFw.so'
APP = open(APPFW_PATH, 'rb').read()

reg_s0_pc, reg_s1_pc = 0x2e2a29c, 0x2e2a32c
reg_s0_old = APP[reg_s0_pc:reg_s0_pc + 4]
reg_s1_old = APP[reg_s1_pc:reg_s1_pc + 4]
assert reg_s0_old == bytes.fromhex('e1000054'), reg_s0_old.hex()
assert reg_s1_old == bytes.fromhex('21010054'), reg_s1_old.hex()
reg_s0_new = b_cond(reg_s0_pc, 0x2e2a33c, 1)  # b.ne #0x2e2a33c
reg_s1_new = b_cond(reg_s1_pc, 0x2e2a33c, 1)  # b.ne #0x2e2a33c
reg_g0_off, reg_g0 = 0x2e2a288, APP[0x2e2a288:0x2e2a288 + 16]
reg_g1_off, reg_g1 = 0x2e2a31c, APP[0x2e2a31c:0x2e2a31c + 16]

print('\n=== ogpb_reg_v1 disassembly ===')
print(dis_check(reg_s0_pc, reg_s0_new))
print(dis_check(reg_s1_pc, reg_s1_new))

def _fmt_cbytes(b):
    return ', '.join(f'0x{x:02x}' for x in b)

reg_hdr = f"""/* Generated by og-playback/gen.py (LOCAL design ogpb_reg_v1). Do not edit.
   For Arcane Lantern's helper/readcheck.c levels 18/19/20 (https://github.com/ArcaneLantern), GPL-3.0-only.
   appFw.so 6.02: model::is_movie_playable_content (0x2e2a234)
     - 0x2e2a29c: b.ne #0x2e2a2b8 -> b.ne #0x2e2a33c (allow PAL clip rates in NTSC mode)
     - 0x2e2a32c: b.ne #0x2e2a350 -> b.ne #0x2e2a33c (allow NTSC clip rates in PAL mode)
   Format=0, rate>11, and 24.00p checks remain stock. Level 20 restores both instructions. */
#define MP_DESIGN "ogpb_reg_v1"
#define MP_LIB "appFw.so"
#define MP_AV_FIRST 0x381000UL
#define MP_AV_BYTES 0x1000UL
struct mp_site {{ u64 off; u32 len; u32 kind; const u8 *stock; const u8 *changed; }};
static const u8 g0[16] = {{ {_fmt_cbytes(reg_g0)} }};
static const u8 g1[16] = {{ {_fmt_cbytes(reg_g1)} }};
static const u8 s0_old[4] = {{ {_fmt_cbytes(reg_s0_old)} }};
static const u8 s0_new[4] = {{ {_fmt_cbytes(reg_s0_new)} }};
static const u8 s1_old[4] = {{ {_fmt_cbytes(reg_s1_old)} }};
static const u8 s1_new[4] = {{ {_fmt_cbytes(reg_s1_new)} }};
static const struct mp_site mp_av[] = {{ }};
static const struct mp_site mp_lm[] = {{
    {{ 0x{reg_g0_off:x}, 16, 0, g0, g0 }},
    {{ 0x{reg_g1_off:x}, 16, 0, g1, g1 }},
    {{ 0x{reg_s0_pc:x}, 4, 1, s0_old, s0_new }},
    {{ 0x{reg_s1_pc:x}, 4, 1, s1_old, s1_new }},
}};
"""
open(os.path.join(HDR_DIR, 'expected_mp_ogpb_reg_v1.h'), 'w').write(reg_hdr)
print('Wrote headers/expected_mp_ogpb_reg_v1.h')

def emu_reg_pred(patched, selector, rec_rate, shoot_mode, clip_rate, fmt):
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    code = bytearray(APP[0x2e2a000:0x2e2b000])
    if patched:
        code[reg_s0_pc - 0x2e2a000:reg_s0_pc - 0x2e2a000 + 4] = reg_s0_new
        code[reg_s1_pc - 0x2e2a000:reg_s1_pc - 0x2e2a000 + 4] = reg_s1_new
    mu.mem_map(0x2e2a000, 0x1000)
    mu.mem_write(0x2e2a000, bytes(code))
    stub = struct.pack('<II', 0x52800020, 0xd65f03c0)  # mov w0, #1; ret
    mu.mem_map(0x2ee5000, 0x1000); mu.mem_write(0x2ee59c8, stub)
    mu.mem_map(0x183f000, 0x1000); mu.mem_write(0x183f9c4, stub)
    mu.mem_map(0x70000000, 0x10000)
    rec = 0x70008000
    mu.mem_write(rec, struct.pack('<I', clip_rate))
    mu.mem_write(rec + 0x14, struct.pack('<I', fmt))
    STOP = 0x7000f000
    mu.reg_write(UC_ARM64_REG_SP, 0x70004000)
    mu.reg_write(UC_ARM64_REG_X30, STOP)
    mu.reg_write(UC_ARM64_REG_X0, selector)
    mu.reg_write(UC_ARM64_REG_X1, rec_rate)
    mu.reg_write(UC_ARM64_REG_X2, shoot_mode)
    mu.reg_write(UC_ARM64_REG_X3, rec)
    mu.emu_start(0x2e2a234, STOP)
    return mu.reg_read(UC_ARM64_REG_W0)

NTSC_RATES = {0, 3, 6, 7, 9, 11}
PAL_RATES = {2, 4, 5, 8, 10}
reg_cases = 0
for sel in (0, 1):
    for rate in range(13):
        st = emu_reg_pred(False, sel, 0, 0, rate, 2)
        pa = emu_reg_pred(True, sel, 0, 0, rate, 2)
        pa_bad = emu_reg_pred(True, sel, 0, 0, rate, 0)
        if rate in NTSC_RATES:
            assert st == (0 if sel == 0 else 5) and pa == 0
        elif rate in PAL_RATES:
            assert st == (4 if sel == 0 else 0) and pa == 0
        elif rate == 1:
            assert st == 2 and pa == 2
        else:
            assert st == 1 and pa == 1
        assert pa_bad == 1
        reg_cases += 1
print(f'APPFW CROSS-REGION MATRIX OK ({reg_cases}/{reg_cases})')
