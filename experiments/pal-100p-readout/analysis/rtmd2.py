import struct, collections, sys
A = r"C:\a7iv\tests\analysis"
KEY = bytes.fromhex("060e2b34025301010c02010101")

def ber(d, i):
    b = d[i]
    if b < 0x80:
        return b, i + 1
    n = b & 0x7f
    return int.from_bytes(d[i + 1:i + 1 + n], "big"), i + 1 + n

def items(blob):
    out, i = [], 0
    while i + 4 <= len(blob):
        t, l = struct.unpack_from(">HH", blob, i)
        out.append((t, blob[i + 4:i + 4 + l]))
        i += 4 + l
    return out

def frames(d):
    res, i = [], 0
    while True:
        p = d.find(KEY, i)
        if p < 0:
            break
        L, s = ber(d, p + 16)
        res.append(d[s:s + L])
        i = s + L
    return res

out = open(A + r"\rtmd_report.txt", "w")
per = {}
for n in ("0771", "0772"):
    d = open(A + r"\rtmd_%s.bin" % n, "rb").read()
    fs = frames(d)
    print(n, "packets", len(fs), "first len", len(fs[0]) if fs else 0, file=out)
    per[n] = [dict(items(f)) for f in fs]
    for t, v in items(fs[0]):
        print("  %04x len %3d %s" % (t, len(v), v[:48].hex()), file=out)
print("\n== tags whose value differs between the two clips (frame 100)", file=out)
a, b = per["0771"][100], per["0772"][100]
for t in sorted(set(a) | set(b)):
    if a.get(t) != b.get(t):
        print("  %04x\n    0771 %s\n    0772 %s" % (t, (a.get(t) or b"").hex()[:120], (b.get(t) or b"").hex()[:120]), file=out)
print("\n== tags constant within each clip but different between clips", file=out)
for t in sorted(set(a) | set(b)):
    va = set(f.get(t, b"") for f in per["0771"]); vb = set(f.get(t, b"") for f in per["0772"])
    if len(va) == 1 and len(vb) == 1 and va != vb:
        print("  %04x 0771 %s | 0772 %s" % (t, next(iter(va)).hex()[:80], next(iter(vb)).hex()[:80]), file=out)
out.close()
