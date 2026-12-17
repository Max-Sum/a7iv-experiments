"""Replace just the 5.7K encoder and output settings, retaining common stages."""
import json,sys
import open_gate_apply as a
if 'apply' in sys.argv[1:]:
    raise SystemExit('5088x3392 disabled after image corruption and CAM_VD_SEQUENCE fault. No settings sent.')
c,R,osn=a.one_session_modules()
for f in ('og57pins.json','og51pins.json'):
 for name,levels in json.loads((a.HERE/f).read_text()).items():
  R.DESIGN_LIBS[name]={int(k):tuple(v) for k,v in levels.items()}
def step(level,name,action):
 return (level,name,R.DESIGN_LIBS[name][level][1],'level1617' if level in (16,17) else 'level1920',action)
steps=[step(20,'ogfile57r300m1_30_v1','restore 5.7K encoder to stock'),
       step(17,'og57cp_v3','restore 5.7K output to stock'),
       step(16,'og51cp_v1','set 5088x3392 output'),
       step(19,'ogfile51_30_v1','set matching 5088x3392 recording')]
a.check_libraries(steps)
ad=osn.DesignAdapter(R,c)
libs=osn.libraries(steps,ad)
good,bad=osn.selftest(steps,libs,ad)
print(len(good),'session checks passed',bad)
if bad: raise SystemExit(1)
if sys.argv[1:] == ['apply'] and a.usb_state()=='drive':
 a.one_session_apply(steps,'6.02','NTSC',a.last_result_sha())
