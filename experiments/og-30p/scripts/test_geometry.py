"""Cross-check against held-out A7 IV designs. Never writes a design or a device."""
from gen4992 import *
for i in range(4,len(samples)):
    expected,p=samples[i]
    training=samples[:i]+samples[i+1:]
    predicted=list(map(bytearray,training[0][0]))
    for side,o,a,vals in fit(training,p):
        if o in (0x328,0x32a,0x3b8) or 0x948<=o<=0x952:continue
        val=next(iter(vals)) if len(vals)==1 else special(side,o,p)
        struct.pack_into('<H',predicted['LR'.index(side)],o,val)
    assert predicted==expected,spec[i]
    print(spec[i][0],'both 3000-byte records matched')
