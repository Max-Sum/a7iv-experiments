import sys, struct, collections
for n in ("0771", "0772"):
    d = open(r"C:\a7iv\tests\analysis\rtmd_%s.bin" % n, "rb").read()
    per = len(d) // (768 if n == "0771" else 864)
    print(n, "bytes", len(d), "per frame", per)
    fr = d[:per]
    # walk local-set items after the 16-byte key + BER length; collect 2-byte tag, 2-byte length items
    tags = collections.OrderedDict()
    i = 0
    while i < len(fr) - 4:
        t, l = struct.unpack_from(">HH", fr, i)
        if 0 < l <= 64 and t >= 0x8000:
            tags.setdefault(hex(t), fr[i+4:i+4+l].hex())
        i += 1
    for t in ("0xe40e", "0xe40b", "0xe40c", "0xe40d", "0xe40f", "0xe410", "0x8100", "0x8101", "0x8102", "0x8103", "0x8104", "0x8105", "0x8106"):
        if t in tags: print("  ", t, tags[t])
    pos = fr.find(b"\xe4\x0e")
    print("   e40e at", pos, fr[pos:pos+12].hex() if pos >= 0 else "")
    vals = collections.Counter()
    for k in range(len(d) // per):
        f = d[k*per:(k+1)*per]; p = f.find(b"\xe4\x0e")
        if p >= 0: vals[f[p+4:p+4+struct.unpack_from(">H", f, p+2)[0]].hex()] += 1
    print("   e40e values over all frames:", dict(vals))
