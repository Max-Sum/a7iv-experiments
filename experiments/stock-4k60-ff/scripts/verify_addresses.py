"""Deterministic offline verification of ILCE-7M4 6.02 stock addresses for stock-4k60-ff.

Reads firmware/appFw.so and firmware/CPAPP-B.BIN only. Touches no camera and writes no files.
Verifies every PRM getter, UI inhibit wrapper, setter/toggle handler, AP->CP crop/size command
sender, HAITA UE_PRM rule, CP GetInfo.cpp:1891 fatal path, and stock IMX510 sensor mode table
entry cited in experiments/stock-4k60-ff/README.md.
"""
from pathlib import Path
import re
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_ARCH_ARM64, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

REPO = next(p for p in Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
CP_BASE = 0x108000
PRM_DISPATCH_TABLE = 0x54B43E0
PRM_ENTRY_STRIDE = 0x30
UE_PRM_NAME_TABLE = 0x575DFE0
OPTION_PRED_TABLE = 0x510D408
IMX510_MODE_TABLE = 0x00C98330
IMX510_MODE_COUNT = 30


class AppImage:
    def __init__(self, path: Path):
        self.data = path.read_bytes()
        with path.open("rb") as fh:
            elf = ELFFile(fh)
            self.segs = [
                (s["p_vaddr"], s["p_vaddr"] + s["p_filesz"], s["p_offset"])
                for s in elf.iter_segments()
                if s["p_type"] == "PT_LOAD"
            ]
        self.md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)

    def va_to_off(self, va: int) -> int:
        for lo, hi, off in self.segs:
            if lo <= va < hi:
                return off + (va - lo)
        raise KeyError(f"VA {va:#x} is not mapped in appFw.so")

    def u32(self, va: int) -> int:
        return struct.unpack_from("<I", self.data, self.va_to_off(va))[0]

    def u64(self, va: int) -> int:
        return struct.unpack_from("<Q", self.data, self.va_to_off(va))[0]

    def cstr(self, va: int, maxlen: int = 320) -> str:
        off = self.va_to_off(va)
        end = self.data.find(b"\x00", off, off + maxlen)
        if end == -1:
            end = off + maxlen
        return self.data[off:end].decode("ascii")

    def disasm(self, va: int, count: int):
        off = self.va_to_off(va)
        insns = list(self.md.disasm(self.data[off : off + count * 4], va))
        assert len(insns) == count, f"expected {count} insns at {va:#x}, got {len(insns)}"
        return insns


class CpImage:
    def __init__(self, path: Path):
        self.data = path.read_bytes()
        self.md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def va_to_off(self, va: int) -> int:
        off = va - CP_BASE
        assert 0 <= off < len(self.data), f"CP VA {va:#x} out of range"
        return off

    def u32(self, va: int) -> int:
        return struct.unpack_from("<I", self.data, self.va_to_off(va))[0]

    def cstr(self, va: int, maxlen: int = 160) -> str:
        off = self.va_to_off(va)
        end = self.data.find(b"\x00", off, off + maxlen)
        if end == -1:
            end = off + maxlen
        return self.data[off:end].decode("ascii")

    def disasm_range(self, va_start: int, va_end: int):
        off0 = self.va_to_off(va_start)
        off1 = self.va_to_off(va_end)
        return {ins.address: ins for ins in self.md.disasm(self.data[off0:off1], va_start)}


def _imm_hex(op_str: str) -> int:
    m = re.search(r"#(0x[0-9a-fA-F]+|\d+)", op_str)
    assert m, f"no immediate in {op_str!r}"
    return int(m.group(1), 0)


def eval_ptr_getter(app: AppImage, va: int) -> int:
    """Evaluate a 5-instruction AArch64 pointer getter returning a static address in x0."""
    insns = app.disasm(va, 5)
    assert insns[0].mnemonic == "adrp" and insns[4].mnemonic == "ret", (
        f"unexpected prologue/epilogue at {va:#x}: {[i.mnemonic for i in insns]}"
    )
    val = _imm_hex(insns[0].op_str)
    x1 = None
    for ins in insns[1:4]:
        if ins.mnemonic == "mov" and ins.op_str.startswith("x1, #"):
            x1 = _imm_hex(ins.op_str)
        elif ins.mnemonic == "add" and "x0, x0, #" in ins.op_str:
            imm = _imm_hex(ins.op_str)
            if "lsl #12" in ins.op_str:
                imm <<= 12
            val += imm
        elif ins.mnemonic == "add" and ins.op_str == "x0, x0, x1":
            assert x1 is not None
            val += x1
        else:
            raise AssertionError(f"unexpected insn at {ins.address:#x}: {ins.mnemonic} {ins.op_str}")
    return val


def eval_u32_loader(app: AppImage, va: int) -> int:
    """Evaluate a 3-instruction AArch64 adrp + ldr w0,[x0,#off] + ret getter."""
    insns = app.disasm(va, 3)
    assert [i.mnemonic for i in insns] == ["adrp", "ldr", "ret"], (
        f"unexpected u32 loader at {va:#x}: {[(i.mnemonic, i.op_str) for i in insns]}"
    )
    page = _imm_hex(insns[0].op_str)
    off = _imm_hex(insns[1].op_str)
    return page + off


def bl_target(ins) -> int:
    assert ins.mnemonic in ("bl", "b"), f"expected branch at {ins.address:#x}, got {ins.mnemonic}"
    return _imm_hex(ins.op_str)


def verify_prm_getters_and_enums(app: AppImage) -> None:
    # PRM 0x5aa (setting_super_35mm)
    assert eval_ptr_getter(app, 0x28F5290) == 0x7FEC918
    assert eval_ptr_getter(app, 0x28F52A4) == 0x7FEC920
    e_5aa = PRM_DISPATCH_TABLE + 0x5AA * PRM_ENTRY_STRIDE
    assert e_5aa == 0x54C53C0
    assert app.u64(e_5aa + 0x20) == 0x27EF8D8 and eval_u32_loader(app, 0x27EF8D8) == 0x7FEC920
    assert app.u64(e_5aa + 0x28) == 0x27EF8C0 and eval_u32_loader(app, 0x27EF8C0) == 0x7FEC918
    assert [app.cstr(app.u64(0x5784830 + i * 8)) for i in range(3)] == [
        "VAL_setting_super_35mm_SUPER_35MM_ON",
        "VAL_setting_super_35mm_SUPER_35MM_AUTO",
        "VAL_setting_super_35mm_SUPER_35MM_OFF",
    ]

    # PRM 0xe4 (imager_frame_size)
    assert eval_ptr_getter(app, 0x28EB458) == 0x7FD7D80
    assert eval_ptr_getter(app, 0x28EB46C) == 0x7FD7D88
    e_e4 = PRM_DISPATCH_TABLE + 0xE4 * PRM_ENTRY_STRIDE
    assert e_e4 == 0x54B6EA0
    assert app.u64(e_e4 + 0x20) == 0x27E1FD8 and eval_u32_loader(app, 0x27E1FD8) == 0x7FD7D88
    assert [app.cstr(app.u64(0x5773548 + i * 8)) for i in range(2)] == [
        "VAL_imager_frame_size_IMAGER_FRAME_SIZE_FULL",
        "VAL_imager_frame_size_IMAGER_FRAME_SIZE_APSC",
    ]

    # PRM 0x31e (lens_size): 0=APSC, 1=FULL
    e_31e = PRM_DISPATCH_TABLE + 0x31E * PRM_ENTRY_STRIDE
    assert e_31e == 0x54BD980
    assert app.u64(e_31e + 0x20) == 0x27E7CDC and eval_u32_loader(app, 0x27E7CDC) == 0x7FE5838
    assert [app.cstr(app.u64(0x5768350 + i * 8)) for i in range(2)] == [
        "VAL_lens_size_LENS_SIZE_APSC",
        "VAL_lens_size_LENS_SIZE_FULL",
    ]

    # Supporting PRM getters for want_ff predicate
    assert eval_ptr_getter(app, 0x28F3EE0) == 0x7FEAED0  # PRM 0x52c setting_file_format
    assert eval_ptr_getter(app, 0x28F3F58) == 0x7FEAF48  # PRM 0x52f xavc_hs_4k frame rate
    assert eval_ptr_getter(app, 0x28F3F80) == 0x7FEAF70  # PRM 0x530 xavc_s_4k frame rate
    assert eval_ptr_getter(app, 0x28F5218) == 0x7FEC8B0  # PRM 0x5a7 proxy recording
    assert eval_ptr_getter(app, 0x2909CC8) == 0x8002E68  # exposure_mode

    assert app.cstr(app.u64(0x5768B48 + 6 * 8)) == "VAL_setting_file_format_FILE_FOMRAT_XAVC_HS_4K"
    assert app.cstr(app.u64(0x5768B48 + 7 * 8)) == "VAL_setting_file_format_FILE_FOMRAT_XAVC_S_4K"
    assert app.cstr(app.u64(0x5768B48 + 9 * 8)) == "VAL_setting_file_format_FILE_FOMRAT_XAVC_SI_4K"
    assert [app.cstr(app.u64(0x5768F70 + i * 8)) for i in range(5)] == [
        "VAL_setting_movie_rec_frame_rate_xavc_s_4k_REC_FRAME_RATE_60P",
        "VAL_setting_movie_rec_frame_rate_xavc_s_4k_REC_FRAME_RATE_50P",
        "VAL_setting_movie_rec_frame_rate_xavc_s_4k_REC_FRAME_RATE_30P",
        "VAL_setting_movie_rec_frame_rate_xavc_s_4k_REC_FRAME_RATE_25P",
        "VAL_setting_movie_rec_frame_rate_xavc_s_4k_REC_FRAME_RATE_24P",
    ]
    assert [app.cstr(app.u64(0x5768F38 + i * 8)) for i in range(3)] == [
        "VAL_setting_movie_rec_frame_rate_xavc_hs_4k_REC_FRAME_RATE_60P",
        "VAL_setting_movie_rec_frame_rate_xavc_hs_4k_REC_FRAME_RATE_50P",
        "VAL_setting_movie_rec_frame_rate_xavc_hs_4k_REC_FRAME_RATE_24P",
    ]
    print("ok  appFw.so PRM 0x5aa / 0xe4 / 0x31e / 0x52c / 0x52f / 0x530 / 0x5a7 / exposure_mode")


def verify_apsc_ui_and_setters(app: AppImage) -> None:
    # Option predicate dispatcher 0x1c9f054 -> table 0x510d408
    disp = app.disasm(0x1C9F054, 8)
    assert disp[4].mnemonic == "adrp" and _imm_hex(disp[4].op_str) == 0x510D000
    assert disp[5].mnemonic == "add" and _imm_hex(disp[5].op_str) == 0x408
    assert disp[6].mnemonic == "ldr" and disp[6].op_str == "x0, [x1, x0, lsl #3]"

    # Four UI inhibit wrappers 0x1c7b214..0x1c7b2f0 reading [0x7fec920 + 0x14..+0x17]
    wrappers = [
        (0x1C7B214, 0x14, 0x5916030, "leaf"),
        (0x1C7B24C, 0x17, OPTION_PRED_TABLE + 0x23D * 8, "OFF (val=2)"),
        (0x1C7B284, 0x16, OPTION_PRED_TABLE + 0x23C * 8, "AUTO (val=1)"),
        (0x1C7B2BC, 0x15, OPTION_PRED_TABLE + 0x23B * 8, "ON (val=0)"),
    ]
    for fn, byte_off, slot_va, label in wrappers:
        assert app.u64(slot_va) == fn, f"{label} slot {slot_va:#x} != {fn:#x}"
        insns = app.disasm(fn, 14)
        assert bl_target(insns[5]) == 0x2EE71E8
        assert bl_target(insns[6]) == 0x28F52A4
        assert insns[7].mnemonic == "ldrb" and insns[7].op_str == f"w20, [x0, #{byte_off:#x}]"
        assert bl_target(insns[9]) == 0x2EE6EC4
        assert insns[13].mnemonic == "ret" and insns[13].address == fn + 0x34

    # toggle_super_35mm @ 0x2598470
    tog = app.disasm(0x2598470, 24)
    assert bl_target(tog[7]) == 0x2EE71E8
    assert bl_target(tog[8]) == 0x28F5290
    assert tog[9].mnemonic == "ldr" and tog[9].op_str == "w21, [x0]"
    assert tog[12].mnemonic == "cmp" and tog[12].op_str == "w21, #1"
    assert bl_target(tog[15]) == 0x2598368
    assert tog[16].mnemonic == "mov" and tog[16].op_str == "w0, #0x5aa"
    assert bl_target(tog[17]) == 0x256C714
    assert bl_target(tog[22]) == 0x25983EC
    assert app.disasm(0x2598368, 2)[0].op_str == "w0, #0x41da"
    assert app.disasm(0x25983EC, 2)[0].op_str == "w0, #0x41db"

    # set_super_35mm @ 0x25c9f90
    setter = app.disasm(0x25C9F90, 40)
    assert bl_target(setter[11]) == 0x28F5290
    assert bl_target(setter[13]) == 0x28F52A4
    assert setter[15].mnemonic == "mov" and setter[15].op_str == "w1, #0x5aa"
    assert bl_target(setter[37]) == 0x1CA21A8
    print("ok  appFw.so PRM 0x5aa UI wrappers (0x1c7b214..0x1c7b2f0), toggle (0x2598470), setter (0x25c9f90)")


def verify_ap_cp_senders(app: AppImage) -> None:
    # 0x35e5474: infra_wrapper_imaging::detail::set_apsc_mode_i
    enc = app.disasm(0x35E5474, 24)
    assert enc[0].mnemonic == "cmp" and enc[0].op_str == "w0, #1"
    assert enc[2].mnemonic == "cbz" and enc[2].op_str == "w0, #0x35e54bc"
    assert enc[3].mnemonic == "cmp" and enc[3].op_str == "w0, #2"
    assert enc[5].mnemonic == "strb" and enc[5].op_str == "wzr, [x2]"
    assert enc[18].mnemonic == "mov" and enc[18].op_str == "w0, #2"
    assert enc[19].mnemonic == "strb" and enc[19].op_str == "w0, [x2]"
    assert "set_apsc_mode_i(" in app.cstr(0x4C13848)
    assert app.cstr(0x4C0EFB4) == "infra_wrapper_imaging_ipsx_ls_branch.cpp"

    # Batch CMD 0x40a2 setup @ 0x35edd8c and encode call @ 0x35ee7c8
    assert app.disasm(0x35EDD8C, 1)[0].op_str == "w3, #0x40a2"
    assert bl_target(app.disasm(0x35EE7C8, 1)[0]) == 0x35E5474

    # Single CMD 0x40a2 wrapper 0x359f74c -> 0x35f86c0 -> 0x35e5474
    assert bl_target(app.disasm(0x359F774, 1)[0]) == 0x35F86C0
    assert app.disasm(0x35F86E0, 1)[0].op_str == "w2, #0x40a2"
    assert bl_target(app.disasm(0x35F8708, 1)[0]) == 0x35E5474

    # Single CMD 0x40a3 (set_imager_frame_size) wrapper 0x35a1d8c -> 0x35f2dbc
    assert bl_target(app.disasm(0x35A1DB4, 1)[0]) == 0x35F2DBC
    assert app.disasm(0x35F2DDC, 1)[0].op_str == "w2, #0x40a3"
    assert "set_imager_frame_size(" in app.cstr(0x4C0FF58)

    # set_setting_load dispatch @ 0x35a19f4
    assert bl_target(app.disasm(0x35A19F4, 1)[0]) == 0x35F3E14
    print("ok  appFw.so AP->CP senders (0x35e5474, 0x35ee7c8, 0x359f74c, 0x35a1d8c, 0x35a19f4)")


def verify_haita_rules(app: AppImage) -> None:
    def ue_name(idx: int) -> str:
        return app.cstr(app.u64(UE_PRM_NAME_TABLE + idx * 8))

    expected = {
        0x065: "PRM_HAITA_model_diff_apsc_restriction_imager_frame_rate_in_file_format_4k",
        0x2C8: "PRM_HAITA_imager_frame_size_model_diff_apsc_restriction_imager_frame_rate_in_file_format_4k",
        0x7DD: "PRM_HAITA_hdmi_4k_outpute_apsc_restriction",
        0x827: "PRM_setting_super_35mm",
        0x828: "PRM_HAITA_setting_super_35mm_setting_movie_rec_frame_rate_xavc_hs_4k_setting_file_format_exposure_mode_still_movie_sq_for_setting_file_format_lens_size",
        0x829: "PRM_HAITA_setting_super_35mm_setting_movie_rec_frame_rate_xavc_s_4k_setting_file_format_exposure_mode_still_movie_sq_for_setting_file_format_lens_size",
        0x82A: "PRM_HAITA_setting_super_35mm_setting_movie_rec_frame_rate_xavc_s_i_4k_setting_file_format_exposure_mode_still_movie_sq_for_setting_file_format_lens_size",
        0x82B: "PRM_HAITA_setting_super_35mm_setting_sq_frame_rate_setting_file_format_current_value_exposure_mode_still_movie_sq_for_setting_file_format_lens_size",
        0x82C: "PRM_HAITA_setting_super_35mm_setting_tl_rec_frame_rate_xavc_hs_4k_setting_file_format_exposure_mode_still_movie_sq_for_setting_file_format_lens_size",
        0x82D: "PRM_HAITA_setting_super_35mm_setting_tl_rec_frame_rate_xavc_s_4k_setting_file_format_exposure_mode_still_movie_sq_for_setting_file_format_lens_size",
        0x82E: "PRM_HAITA_setting_super_35mm_setting_tl_rec_frame_rate_xavc_s_i_4k_setting_file_format_exposure_mode_still_movie_sq_for_setting_file_format_lens_size",
    }
    for idx, want in expected.items():
        got = ue_name(idx)
        assert got == want, f"UE_PRM {idx:#05x}: got {got!r}, want {want!r}"

    # Verify full 16-entry fan-out of UE_PRM 0x065 across the 0x0..0xd0c UE_PRM table
    fanout_065 = [
        idx
        for idx in range(0xD0D)
        if "model_diff_apsc_restriction_imager_frame_rate_in_file_format_4k" in ue_name(idx)
    ]
    assert fanout_065 == [
        0x065, 0x2C8, 0x3D2, 0x3D3, 0x3D6, 0x59E, 0x5A0,
        0x80D, 0x80E, 0x80F, 0x810, 0x811, 0x812, 0x813, 0x814, 0x815,
    ], f"unexpected UE_PRM 0x065 fan-out: {[hex(x) for x in fanout_065]}"

    # Verify HDMI 4K APSC restriction value references IMAGER_FRAME_RATE_OVER_60_50
    assert app.cstr(0x4E00B66) == (
        "VAL_HAITA_hdmi_4k_outpute_apsc_restriction_4K_OUTPUT_SETTING_60P50P_"
        "REC_MEDIA_DURING_HDMI_OUTPUT_OFF_EXPOSURE_MODE_MOVIE_IMAGER_FRAME_RATE_OVER_60_50"
    )
    print("ok  appFw.so HAITA UE_PRM 0x065 (16-rule fan-out), 0x2c8, 0x7dd, 0x828..0x82e")


def verify_cp_hazard_and_modes(cp: CpImage) -> None:
    ins = cp.disasm_range(0xA1C7D0, 0xA1C916)
    # Function prologue & argument moves: r5 = r0 (frame_size: 0=FF,1=APSC), r4 = r1 (rate class: 3=4K60/50)
    assert ins[0xA1C7D0].mnemonic == "push" and ins[0xA1C7D0].op_str == "{r4, r5, r6, r7, lr}"
    assert ins[0xA1C7DC].mnemonic == "mov" and ins[0xA1C7DC].op_str == "r4, r1"
    assert ins[0xA1C7DE].mnemonic == "mov" and ins[0xA1C7DE].op_str == "r5, r0"

    # APS-C 4K 60p/50p path (r5==1, r4==3) -> queries mode 0x821
    assert ins[0xA1C87A].mnemonic == "movw" and ins[0xA1C87A].op_str == "r1, #0x821"
    assert ins[0xA1C882].mnemonic == "bl" and _imm_hex(ins[0xA1C882].op_str) == 0x898332

    # FF 4K 60p/50p path (r5==0, r4==3) -> queries 0x2820 (r8==2) or 0x820 (else)
    assert ins[0xA1C8C4].mnemonic == "movw" and ins[0xA1C8C4].op_str == "r6, #0x2820"
    assert ins[0xA1C8DE].mnemonic == "mov.w" and ins[0xA1C8DE].op_str == "r6, #0x820"
    assert ins[0xA1C8E6].mnemonic == "bl" and _imm_hex(ins[0xA1C8E6].op_str) == 0x898332
    assert ins[0xA1C8EA].mnemonic == "cbnz" and ins[0xA1C8EA].op_str == "r0, #0xa1c90c"

    # Fatal fallthrough @ 0xa1c8ec: FW: FATAL! GetInfo.cpp:1891 [0x3,0x0]
    assert ins[0xA1C8EC].mnemonic == "movw" and ins[0xA1C8EC].op_str == "r0, #0x6dbd"
    assert ins[0xA1C8F0].mnemonic == "movw" and ins[0xA1C8F0].op_str == "r1, #0xbfef"
    assert ins[0xA1C8F4].mnemonic == "movw" and ins[0xA1C8F4].op_str == "r2, #0x763"  # 1891
    assert ins[0xA1C8F8].mnemonic == "mov" and ins[0xA1C8F8].op_str == "r3, r4"
    assert ins[0xA1C8FA].mnemonic == "str" and ins[0xA1C8FA].op_str == "r5, [sp]"
    assert ins[0xA1C8FC].mnemonic == "movt" and ins[0xA1C8FC].op_str == "r0, #0xe4"
    assert ins[0xA1C900].mnemonic == "movt" and ins[0xA1C900].op_str == "r1, #0xe4"
    assert ins[0xA1C904].mnemonic == "bl" and _imm_hex(ins[0xA1C904].op_str) == 0xA32386

    assert cp.cstr(0x00E46DBD) == "FW: FATAL! %s:%d [0x%x,0x%x]"
    assert cp.cstr(0x00E4BFEF) == "GetInfo.cpp"

    # Stock IMX510 30-mode table @ 0x00c98330 lacks 0x820 and 0x2820
    off = cp.va_to_off(IMX510_MODE_TABLE)
    modes = struct.unpack_from(f"<{IMX510_MODE_COUNT}I", cp.data, off)
    assert 0x820 not in modes and 0x2820 not in modes
    for present in (0x821, 0x880, 0x8C0, 0xB20, 0x5002):
        assert present in modes, f"expected {present:#x} in stock IMX510 table"

    # Stock CP FF active flag at 0x00116ae0 is 0
    assert cp.u32(0x00116AE0) == 0
    print("ok  CPAPP-B.BIN 0xa1c7d0->0xa1c8ec (GetInfo.cpp:1891), 0x00116ae0==0, IMX510 lacks 0x820/0x2820")


def main() -> int:
    app_path = REPO / "firmware" / "appFw.so"
    cp_path = REPO / "firmware" / "CPAPP-B.BIN"
    for p in (app_path, cp_path):
        if not p.is_file():
            raise SystemExit(f"missing {p}. Extract ILCE-7M4 6.02 firmware first.")

    app = AppImage(app_path)
    cp = CpImage(cp_path)
    verify_prm_getters_and_enums(app)
    verify_apsc_ui_and_setters(app)
    verify_ap_cp_senders(app)
    verify_haita_rules(app)
    verify_cp_hazard_and_modes(cp)
    print("PASS: all ILCE-7M4 6.02 stock-4k60-ff addresses, tables, and strings verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
