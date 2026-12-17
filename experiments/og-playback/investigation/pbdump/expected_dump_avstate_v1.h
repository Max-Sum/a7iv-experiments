/* LOCAL dump design avstate_v1 (2026-12-12): av-cam.bin data/bss after a failed 5.7K Play, read-only. phys = 0x401000000 + image offset. */
#define DUMP_DESIGN "avstate_v1"
struct dump_span { u64 phys; u32 len; u32 block; const char *what; };
static const struct dump_span dump_spans[] = {
    { 0x401ac5000UL, 0x40000, 0, "avcam data/bss A va+0xac5000" },
    { 0x401b05000UL, 0x40000, 1, "avcam data/bss A va+0xb05000" },
    { 0x401b45000UL, 0x39000, 2, "avcam data/bss A va+0xb45000" },
    { 0x401b89000UL, 0x40000, 3, "avcam data B va+0xb89000" },
    { 0x401c20000UL, 0x4000, 4, "avcam data C va+0xc20000" },
};
