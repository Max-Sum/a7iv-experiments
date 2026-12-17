/* LOCAL dump design stream2_v1 (2026-12-12): the main app's /dev/stream2 window at 0x410200000 (0x68000 bytes, from level 9 maps), read-only. */
#define DUMP_DESIGN "stream2_v1"
struct dump_span { u64 phys; u32 len; u32 block; const char *what; };
static const struct dump_span dump_spans[] = {
    { 0x410200000UL, 0x40000, 0, "stream2 0x410200000" },
    { 0x410240000UL, 0x28000, 1, "stream2 0x410240000" },
};
