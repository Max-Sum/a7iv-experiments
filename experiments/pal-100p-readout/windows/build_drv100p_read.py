# Local build of drv100p_read_v1 (level 7, read-only) from Arcane Lantern's helper/readcheck.c (FX2 kit 86f78ce), one change: -DMODE_IDS.
# Based on Arcane Lantern's work (https://github.com/ArcaneLantern), GPL-3.0-only; the change is marked in the source.
import hashlib, subprocess, sys
src = open("readcheck.c", encoding="utf8", newline="").read()
old = "    static const u32 wanted[] = { MODE_ID, 0xa100 };           /* full-frame 4K 24/25p, and a full-height still mode for comparison */\n"
assert src.count(old) == 1
new = ("#ifdef MODE_IDS                            /* drv100p_read_v1 (local variant, not Arcane Lantern's build): the 1080p high-speed and 3x3 modes */\n"
       "    static const u32 wanted[] = { MODE_IDS };\n#else\n" + old + "#endif\n")
open("rc.c", "w", encoding="utf8", newline="").write(src.replace(old, new))
open("stub.c", "w", newline="\n").write(
    "unsigned long _Z8dmm_freej(unsigned a){(void)a;return 0;}\n"
    "unsigned long _Z9dmm_allocjPj(unsigned a, unsigned *b){(void)a;(void)b;return 0;}\n"
    "unsigned sen_dma_transfer(unsigned d, unsigned long s, unsigned long t, unsigned n){(void)d;(void)s;(void)t;(void)n;return 0;}\n"
    "extern char _end[], _edata[], __bss_start[];\n"
    "void *stub_refs[] = { _end, _edata, __bss_start };\n")
zig = [sys.executable, "-m", "ziglang", "cc", "-target", "aarch64-linux-gnu"]
subprocess.check_call(zig + ["-shared", "-nostdlib", "-fPIC", "-Wl,-soname,libsencore.so", "-Wl,--allow-shlib-undefined", "-Wl,-z,undefs",
                             "stub.c", "-o", "libsencore.so"])
flags = ["-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared", "-nostdlib", "-ffreestanding", "-fno-stack-protector",
         "-fno-builtin", "-fno-asynchronous-unwind-tables", "-Wl,-soname,libJit.so", "-Wl,--no-undefined", "-Wl,-z,now", "-g0", "-s",
         "-Wl,-z,max-page-size=4096"]
out = "libJit_level7_drv100p_read_v1.so"
subprocess.check_call(zig + flags + ["-DLEVEL=7", "-DMODE_IDS=0xae0U,0xae1U,0xb20U,0xb21U,0xbc0U,0xa100U", "rc.c", "libsencore.so", "-o", out])
print(hashlib.sha256(open(out, "rb").read()).hexdigest(), len(open(out, "rb").read()))
