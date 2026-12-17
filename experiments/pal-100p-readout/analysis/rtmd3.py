import struct
A = r"C:\a7iv\tests\analysis"
out = open(A + r"\rtmd_report3.txt", "w")
for n, nf in (("0771", 768), ("0772", 864)):
    d = open(A + r"\rtmd_%s.bin" % n, "rb").read()
    per = len(d) // nf
    f = d[100 * per:101 * per]
    print("==", n, "per frame", per, file=out)
    i = 0
    while i < len(f) and i < 4000:
        if f[i:i + 4] == b"\x06\x0e\x2b\x34":
            k = f[i:i + 16]
            b = f[i + 16]
            if b < 0x80:
                L, s = b, i + 17
            else:
                nb = b & 0x7f; L = int.from_bytes(f[i + 17:i + 17 + nb], "big"); s = i + 17 + nb
            print("key @%d %s len %d" % (i, k.hex(), L), file=out)
            # parse local set
            j = s
            while j + 4 <= s + L:
                t, l = struct.unpack_from(">HH", f, j)
                v = f[j + 4:j + 4 + l]
                if t == 0x060e and l == 0x2b34:   # nested key
                    break
                print("   %04x len %4d %s" % (t, l, v[:40].hex()), file=out)
                j += 4 + l
                if l > 2000: break
            i = s if L > 200 else s + L
        else:
            i += 1
out.close()
