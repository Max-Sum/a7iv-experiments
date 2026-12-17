"""expected_sites_<name>.h for the A7 IV helper (readcheck.c levels 5/6), in the format of Arcane Lantern's gen_expected.py
(as reproduced by helper_fx2/gen_fx2_write.py). Sites from an A7 IV design JSON (S/R), stored record from emu/emu2.py."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import json,hashlib,sys
CP=open(f'{REPO}/firmware/CPAPP-B.BIN','rb').read(); BASE=0x108000
hx=lambda b: ", ".join("0x%02x" % x for x in b)
def write(path, name, patches, r_stock, r_new, mode_id, head):
    sites=sorted((int(p['addr'],16),bytes.fromhex(p['old']),bytes.fromhex(p['new'])) for p in patches)
    out=[head,"/* %d sites, %d bytes. Stock bytes were compared with cpapp-b.bin %s. */"%(len(sites),sum(len(o) for _,o,_ in sites),hashlib.sha256(CP).hexdigest()[:16])]
    rows=[]
    for k,(a,old,new) in enumerate(sites):
        assert len(old)==len(new) and old!=new and CP[a-BASE:a-BASE+len(old)]==old
        assert ((a+len(old)+63)&~63)-(a&~63)<=4096
        for tag,data in (("old",old),("new",new)): out.append("static const u8 site%d_%s[%d] = { %s };"%(k,tag,len(data),hx(data)))
        rows.append("    { 0x%x, %d, site%d_old, site%d_new, 0, 0 },"%(a,len(old),k,k))
    offs=[k for k in range(len(r_stock)) if r_stock[k]!=r_new[k]]
    out+=["static const unsigned short rec_offs[%d] = { %s };"%(len(offs),", ".join("0x%x"%k for k in offs)),
          "static const u8 rec_stock[%d] = { %s };"%(len(offs),hx(bytes(r_stock[k] for k in offs))),
          "static const u8 rec_new[%d] = { %s };"%(len(offs),hx(bytes(r_new[k] for k in offs))),
          "#define REC_BYTES %d"%len(offs),'#define SITES_TEXT "%d"'%len(sites),'#define ALL_TEXT "%d"'%(len(sites)+1),
          "#define MODE_ID %sU"%mode_id,'#define MODE_TEXT "%s"'%mode_id,
          "/* offs: null for a site whose `length` bytes all change; else the offsets, inside `length` bytes, of the noffs bytes that change. */",
          "struct cp_site { u64 address; u32 length; const u8 *stock; const u8 *changed; const unsigned short *offs; u32 noffs; };",
          "static const struct cp_site cp_sites[] = {"]+rows+["};"]
    open(path,'w',newline='\n').write("\n".join(out)+"\n")
    return len(sites),offs
