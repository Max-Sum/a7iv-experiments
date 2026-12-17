"""ntscmix_v2: appFw.so 6.02 RAM design (readcheck.c levels 18/19/20, MP_LM_ORDERED).
- cave at 0x50bba60 (end of the text mapping, zero padding): a PAL-aware NTSC/PAL getter + `return 1`.
- getter 0x290a420: first instruction -> b cave_getter.
- frame-rate menu visibility (vis table 0x58f9db0, indices 0x1f..0x3c): b is_ntsc / b is_pal thunks -> b ret_true;
  composite predicates 0x1c36034 (ntsc && X) and 0x1c35fc4 (pal && X): the system test removed.
The cave getter returns &1 (0x3e80548, read-only) when the active movie format's frame-rate setting is 50p/25p/100p
(values 1/3/6), else the real setting's address. It changes no register but x0 and keeps NZCV."""
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import struct, json
from capstone import *
from elftools.elf.elffile import ELFFile
P=f'{REPO}/firmware/appFw.so'; raw=open(P,'rb').read(); e=ELFFile(open(P,'rb'))
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
def w32(a): return struct.unpack_from('<I',raw,a)[0]
def b_to(pc,t):
    off=(t-pc)>>2; assert -(1<<25)<=off<(1<<25); return 0x14000000|(off&0x3ffffff)
def adrp(pc,page,rd):
    imm=((page-(pc&~0xfff))>>12)&((1<<21)-1); return 0x90000000|((imm&3)<<29)|((imm>>2)<<5)|rd
def addi(rd,rn,imm,sh=0): assert 0<=imm<4096; return 0x91000000|(sh<<22)|(imm<<10)|(rn<<5)|rd
GETTER,CONST,CAVE=0x290a420,0x3e80548,0x50bba60
IS_PAL,IS_NTSC=0x1c24e50,0x1c24e90
NOP=0xd503201f
assert w32(CONST)==1 and raw[0x50bba57:0x50bc000].strip(b'\0')==b''
# ---- cave code
code=[]; labels={'cave_getter':CAVE}; fix=[]
def emit(x): code.append(x)
def pc(): return CAVE+4*len(code)
def L(n): labels[n]=pc()
def bcond(cond,n): fix.append((len(code),'bc',cond,n)); emit(0)
def bl_(n): fix.append((len(code),'b',None,n)); emit(0)
emit(0xd10083ff)                     # sub sp, sp, #32
emit(0xa9000be1)                     # stp x1, x2, [sp]
emit(0xd53b4202)                     # mrs x2, nzcv
emit(0xf9000be2)                     # str x2, [sp, #16]
emit(adrp(pc(),0x7fcd000,1)); emit(addi(1,1,0xd20)); emit(addi(1,1,0x1d,1))   # x1 = PRM block + 0x1d000
emit(0xb941b022)                     # ldr w2, [x1, #0x1b0]   file format
emit(0x51001842)                     # sub w2, w2, #6
emit(0x7100105f)                     # cmp w2, #4
bcond(8,'real')                      # b.hi real
emit(0x52800500)                     # mov w0, #0x28
emit(0x1b007c42)                     # mul w2, w2, w0
emit(0x9108a042)                     # add x2, x2, #0x228
emit(0xb8626822)                     # ldr w2, [x1, x2]       that format's frame rate
for v in (1,3,6):
    emit(0x7100005f|(v<<10))         # cmp w2, #v
    bcond(0,'pal')                   # b.eq pal
L('real')
emit(adrp(pc(),0x7fcd000,0)); emit(addi(0,0,0xd20)); emit(addi(0,0,0x35,1)); emit(addi(0,0,0x828))
bl_('out')
L('pal')
emit(adrp(pc(),CONST&~0xfff,0)); emit(addi(0,0,CONST&0xfff))
L('out')
emit(0xf9400be2)                     # ldr x2, [sp, #16]
emit(0xd51b4202)                     # msr nzcv, x2
emit(0xa9400be1)                     # ldp x1, x2, [sp]
emit(0x910083ff)                     # add sp, sp, #32
emit(0xd65f03c0)                     # ret
while len(code)%4: emit(NOP)
L('ret_true')
emit(0x52800020); emit(0xd65f03c0); emit(NOP); emit(NOP)   # mov w0,#1; ret
# v2: disabled-flag filter. Called (bl) in place of `ldrb w20, [x0, #0x15+v]` with x0 = the format's flag block.
# w20 <- flag, except 0 when the option is of the other family than the current one (cross-family greying).
for v in range(7):
    L('dis_%d'%v); emit(0x52800014|(v<<5)); bl_('dis_common')       # mov w20, #v ; b dis_common
L('dis_common')
emit(0xd10043ff)                     # sub sp, sp, #16
emit(0xf90003fe)                     # str x30, [sp]
emit(0x91005410)                     # add x16, x0, #0x15
emit(0x38744a11)                     # ldrb w17, [x16, w20, uxtw]
fix.append((len(code),'cbz17',None,'dis_zero')); emit(0)          # cbz w17, dis_zero
fix.append((len(code),'bl',None,'cave_getter')); emit(0)          # bl cave_getter (x0 <- &family)
emit(0xb9400010)                     # ldr w16, [x0]          current family (1 = PAL)
emit(0x52800940)                     # mov w0, #0x4a          PAL values 1,3,6
emit(0x1ad42400)                     # lsr w0, w0, w20
emit(0x12000000)                     # and w0, w0, #1         option family
emit(0x6b10001f)                     # cmp w0, w16
bcond(1,'dis_zero')                  # b.ne dis_zero
emit(0x2a1103f4)                     # mov w20, w17
bl_('dis_out')
L('dis_zero')
emit(0x52800014)                     # mov w20, #0
L('dis_out')
emit(0xf94003fe)                     # ldr x30, [sp]
emit(0x910043ff)                     # add sp, sp, #16
emit(0xd65f03c0)                     # ret
while len(code)%4: emit(NOP)
for i,kind,cond,n in fix:
    a=CAVE+4*i; off=(labels[n]-a)>>2
    if kind=='bc': code[i]=0x54000000|((off&0x7ffff)<<5)|cond
    elif kind=='cbz17': code[i]=0x34000000|((off&0x7ffff)<<5)|17
    elif kind=='bl': code[i]=0x94000000|(off&0x3ffffff)
    else: code[i]=b_to(a,labels[n])
cave=b''.join(struct.pack('<I',x) for x in code)
dis='\n'.join('  %x  %s %s'%(i.address,i.mnemonic,i.op_str) for i in md.disasm(cave,CAVE))
# ---- menu thunks
d=e.get_section_by_name('.rela.dyn').data(); rel={}
for i in range(0,len(d),24):
    off,info,add=struct.unpack_from('<QQq',d,i)
    if (info&0xffffffff)==1027: rel.setdefault(off,add)
refs={}
for i in range(0,len(d),24):
    off,info,add=struct.unpack_from('<QQq',d,i)
    if (info&0xffffffff)==1027: refs[add]=refs.get(add,0)+1
VIS=0x58f9db0; thunks=[]
for idx in range(0x1f,0x3d):
    f=rel[VIS+idx*8]; w=w32(f)
    if (w&0xfc000000)==0x14000000:
        off=w&0x3ffffff
        if off&0x2000000: off-=0x4000000
        t=f+off*4
        if t in (IS_PAL,IS_NTSC):
            assert refs.get(f)==1, (hex(idx),hex(f),refs.get(f))
            thunks.append((idx,f,w,'is_pal' if t==IS_PAL else 'is_ntsc'))
# no direct branches to the thunks
blhits=set()
for s in e.iter_segments():
    if s['p_type']=='PT_LOAD' and s['p_flags']&1:
        import array
        arr=array.array('I',raw[s['p_offset']:s['p_offset']+s['p_filesz']//4*4]); base=s['p_vaddr']
        tset={f for _,f,_,_ in thunks}
        for k,x in enumerate(arr):
            if (x&0x7c000000)==0x14000000:
                o=x&0x3ffffff
                if o&0x2000000: o-=0x4000000
                if base+4*k+o*4 in tset: blhits.add(base+4*k)
assert not blhits, blhits
COMP=[(0x1c3605c,0x35000400|0,'cbnz w0 (is NTSC?) in ntsc&&X'),(0x1c35ff0,0,'b.ne (is PAL?) in pal&&X')]
assert md.disasm(raw[0x1c3605c:0x1c36060],0x1c3605c).__next__().mnemonic=='cbnz'
assert next(md.disasm(raw[0x1c35ff0:0x1c35ff4],0x1c35ff0)).mnemonic=='b.ne'
# ---- header (apply order)
ent=[]
def b(x): return ', '.join('0x%02x'%c for c in x)
def site(addr,old,new,note,kind=1): ent.append((addr,old,new,note,kind))
site(CONST,raw[CONST:CONST+4],raw[CONST:CONST+4],'guard: the constant 1',0)
site(GETTER+4,raw[GETTER+4:GETTER+20],raw[GETTER+4:GETTER+20],'guard: getter tail',0)
for k in range(0,len(cave),16):
    a=CAVE+k; site(a,raw[a:a+16],cave[k:k+16],'cave code')
for idx,f,w,what in thunks:
    site(f,struct.pack('<I',w),struct.pack('<I',b_to(f,labels['ret_true'])),'vis 0x%x: b %s -> b ret_true'%(idx,what))
for a,_,note in COMP:
    site(a,raw[a:a+4],struct.pack('<I',NOP),'nop: '+note)
import json as _j
for p in _j.load(open('work/dis_fps.json')):
    a=p['ldrb']; assert w32(a)==(0x39400000|((0x15+p['v'])<<10)|20)
    bl=0x94000000|(((labels['dis_%d'%p['v']]-a)>>2)&0x3ffffff)
    site(a,raw[a:a+4],struct.pack('<I',bl),'dis 0x%x %s v%d: ldrb w20 -> bl dis_%d'%(p['idx'],p['fmt'],p['v'],p['v']))
site(GETTER,raw[GETTER:GETTER+4],struct.pack('<I',b_to(GETTER,CAVE)),'getter: adrp -> b cave_getter (last)')
lines=[]
for i,(a,old,new,note,kind) in enumerate(ent):
    lines.append('static const u8 s%d_a[%d] = { %s };'%(i,len(old),b(old)))
    lines.append('static const u8 s%d_b[%d] = { %s };'%(i,len(new),b(new)))
rows=',\n'.join('    { 0x%x, %d, %d, s%d_a, s%d_b }   /* %s */'%(a,len(old),kind,i,i,note) for i,(a,old,new,note,kind) in enumerate(ent))
h='''/* Generated by ntsc-50p/tools/gen_ntscmix.py (LOCAL design ntscmix_v2, 2026-12-12; not an Arcane Lantern design). Do not edit.
   For Arcane Lantern's helper/readcheck.c levels 18/19/20 (https://github.com/ArcaneLantern), GPL-3.0-only.
   appFw.so 6.02: NTSC menus offer 24/30/60/120 and 25/50/100 together; the NTSC/PAL getter answers PAL only while
   the active movie format's frame rate is 50p/25p/100p; other-family frame rates are not greyed. Cave 0x50bba60 (shared with lcdcycle_v7: not both).
cave:
%s */
#define MP_DESIGN "ntscmix_v2"
#define MP_LIB "appFw.so"
#define MP_LM_ORDERED 1
#define MP_AV_FIRST 0x381000UL
#define MP_AV_BYTES 0x1000UL
struct mp_site { u64 off; u32 len; u32 kind; const u8 *stock; const u8 *changed; };
%s
static const struct mp_site mp_av[] = { };
static const struct mp_site mp_lm[] = {
%s
};
'''%(dis,'\n'.join(lines),rows)
open('headers/expected_mp_ntscmix_v2.h','w',newline='\n').write(h)
json.dump({"design":"ntscmix_v2","patches":[{"binary":"appFw.so","va":hex(a),"old":old.hex(),"new":new.hex(),"code":True,"guard":kind==0,"note":note} for a,old,new,note,kind in ent]},open('designs/ntscmix_v2.json','w'),indent=1)
print(dis); print(len(ent),'entries;',len(thunks),'thunks:',[(hex(i),w) for i,_,_,w in thunks])
