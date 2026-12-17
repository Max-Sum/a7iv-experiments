import hashlib, shutil
K = r"C:\a7iv\a7iv-open-gate-test\windows\tools\camera_tests\CT6_memory_read_check"
p = K + r"\ct6_level1_run.py"
s = open(p, encoding="utf8", newline="").read()
nl = "\r\n" if "\r\n" in s else "\n"
if 'DESIGN_LIBS["ntscpal_v1"]' in s:
    raise SystemExit("already registered")
anchor = '8: ("libJit_level8_ae0c8pal_v1.so", "8065ae9858a3ae602e498a54ed27ad8b79fce5abc860a2468f39838fab60bef6")}'
assert s.count(anchor) == 1
h = {L: hashlib.sha256(open("libJit_level%d_ntscpal_v1.so" % L, "rb").read()).hexdigest() for L in (18, 19, 20)}
add = (nl + "# ntscpal_v1 (LOCAL, 2026-12-12; not an Arcane Lantern design): appFw.so NTSC/PAL getter 0x290a420 made to return the read-only" + nl +
       "# word 0x3e80548 (= 1): every appFw reader sees PAL, the setting at 0x8003548 stays NTSC. One 4-byte site (adrp) + two guards." + nl +
       "# Unchanged helper/readcheck.c (FX2 kit) with -DMP_H=expected_mp_ntscpal_v1.h -DAVCAM_PHYS=0x401000000; zig, the kit's flags." + nl +
       'DESIGN_LIBS["ntscpal_v1"] = {18: ("libJit_level18_ntscpal_v1.so", "%s"),' % h[18] + nl +
       '                             19: ("libJit_level19_ntscpal_v1.so", "%s"),' % h[19] + nl +
       '                             20: ("libJit_level20_ntscpal_v1.so", "%s")}' % h[20])
s = s.replace(anchor, anchor + add)
open(p, "w", encoding="utf8", newline="").write(s)
for L in (18, 19, 20):
    shutil.copy("libJit_level%d_ntscpal_v1.so" % L, K + r"\helper")
print("ok", h)
