import sys
hx=lambda b: ", ".join("0x%02x" % x for x in b)
h16=lambda b: hx(b.ljust(16,b"\0"))
def write(path, name, av, lm, comment):
    first=min(e[0] for e in av)&~0xFFF; last=max(e[0]+e[1] for e in av); span=((last-first)+0xFFF)&~0xFFF
    out=["/* "+comment+" */",
         "/* kind 1: a site of the design; kind 0: a guard, bytes that must be as in the file. */",
         '#define MP_DESIGN "%s"' % name,
         "#define MP_AV_FIRST 0x%xUL                 /* file offset of the first page read of av-cam.bin */" % first,
         "#define MP_AV_BYTES 0x%xUL                  /* whole pages: every entry of mp_av lies inside */" % span,
         "struct mp_site { u32 off; u8 len; u8 kind; u8 stock[16]; u8 changed[16]; };"]
    longest=max(len(av),len(lm))
    if longest>96: out.insert(-1,"#define MP_MAX %d                          /* room for the entries of the longer table (levels 19 and 20) */" % ((longest+31)&~31))
    for var,binary,t in (("mp_av","av-cam.bin",av),("mp_lm","libmpr.so",lm)):
        t=sorted(t)
        for a,b in zip(t,t[1:]): assert a[0]+a[1]<=b[0], ("overlap",hex(a[0]),hex(b[0]))
        out.append("static const struct mp_site %s[] = {      /* %s: file offsets */" % (var,binary))
        out+=["    { 0x%x, %d, %d, { %s }, { %s } }," % (o,l,k,h16(s),h16(n)) for o,l,k,s,n in t]
        out.append("};")
    open(path,'w',newline='\n').write("\n".join(out)+"\n")
    return first,span
