REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
# LOCAL 2026-12-12: offline check of pb57disp_v1 levels 29/30 on emu_helper, extended for MAP_FIXED and munmap of a reservation.
import sys
import emu_helper as EH
AV=open(f'{REPO}/firmware/av-cam.image.bin','rb').read()
class Run29(EH.Run):
    def on_svc(self, uc, intno, _):
        nr=self.x(8); a=[self.x(i) for i in range(6)]
        if nr==222 and a[3]&0x10:          # MAP_FIXED over the reservation
            va,ln,fd,off=a[0],a[1],a[4],a[5]
            f=self.fds.get(fd)
            if not f or f[0]!='/dev/mem' or not (EH.AVCAM_PHYS<=off and off+ln<=EH.AVCAM_PHYS+len(self.av)):
                self.bad='fixed mmap %#x'%off; self.ret(-1); return
            uc.mem_write(va,bytes(self.av[off-EH.AVCAM_PHYS:off-EH.AVCAM_PHYS+ln])); self.maps[va]=(off,ln,'av'); self.ret(va); return
        if nr==215:                        # munmap: flush every av map inside the range
            lo,hi=a[0],a[0]+a[1]
            for va in [v for v,(p,l,k) in self.maps.items() if k=='av' and lo<=v<hi]:
                p,l,k=self.maps.pop(va); self.av[p-EH.AVCAM_PHYS:p-EH.AVCAM_PHYS+l]=uc.mem_read(va,l)
            self.maps.pop(a[0],None); self.ret(0); return
        return super().on_svc(uc,intno,_)
res=[]
def ok(c,m): res.append(c); print(('PASS ' if c else 'FAIL ')+m)
def run(lv,av):
    r=Run29('libJit_level%d_pb57disp_v1.so'%lv,lv,av=av,files={'/proc/cpuinfo':b'processor : 0\n'}).go()
    return r,bytes(r.av)
want=bytearray(AV); want[0x1108a8:0x1108ac]=bytes.fromhex('e8031c32'); want=bytes(want)
r,a=run(29,AV); t=r.text(); print(t)
ok(not r.bad and 'DONE: every site' in t and a==want,'L29 on stock: DONE, exactly one word changed (%d bytes)'%sum(x!=y for x,y in zip(a,AV)))
r2,a2=run(29,a); ok(a2==want and 'NOTHING TO DO' in r2.text(),'L29 again: nothing to do')
r3,a3=run(30,a); ok(a3==AV and 'DONE' in r3.text(),'L30: stock byte for byte')
bad=bytearray(AV); bad[0xbaceec]^=1; r4,a4=run(29,bytes(bad)); ok(a4==bytes(bad) and 'nothing is written' in r4.text(),'L29 with capability row changed: refused, nothing written')
bad=bytearray(AV); bad[0x110010]^=1; r5,a5=run(29,bytes(bad)); ok(a5==bytes(bad) and 'nothing is written' in r5.text(),'L29 with another code-page byte changed: refused')
bad=bytearray(AV); bad[0x1108a8:0x1108ac]=b'\0'*4; r6,a6=run(29,bytes(bad)); ok(a6==bytes(bad) and 'neither' in r6.text(),'L29 with the site holding other bytes: refused')
print('ALL PASS' if all(res) else 'SOME FAILED',sum(res),'/',len(res))
