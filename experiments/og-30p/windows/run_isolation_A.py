import open_gate_apply as a
import sys,json
c,R,osn=a.one_session_modules()
S='og57n880ntsc_v1'
E='ogfile2560_hs_s_30_v1'
pins=json.loads((a.HERE/'og30pins.json').read_text())
pins[S]=json.loads((a.HERE/'og57pins.json').read_text())[S]
for name,levels in pins.items():
    R.DESIGN_LIBS[name]={int(k):tuple(v) for k,v in levels.items()}
steps=[a.BASE[0],(5,S,R.DESIGN_LIBS[S][5][1],'level56','NTSC 30p full height'),a.OUT_2560,(19,E,R.DESIGN_LIBS[E][19][1],'level1920','3840x2560 30p'),a.LCD_32,a.CYCLE_V7]
expected=[[13,"dmmwb4688_v1","938f9baf7d9d77a4163cc3568341614e1023dea1a4c4210bc85975ae437a6009"],[5,"og57n880ntsc_v1","efc5d49415e62a54ecd029e0e8d6cb14af09d2a9caaa09b751d9d9fb1009835b"],[16,"outsz2560_v1","af755e0b5dc17586565947f49cc4be839d1cdef6dfd2db739b9123db53ab59d7"],[19,"ogfile2560_hs_s_30_v1","b49ebe63eb04e93f74d6271449ad5d43ab0df7f3a265d37b8de8dd02644e0a97"],[16,"lcdfill_v2","1393e38434ac21b2f1050cde5534fb06feed459bd9c837e0d5d69a0a0bd2f22c"],[19,"lcdcycle_v7","306b255606bd39454785e40e9244ab004db6646d362f524eb6c45008fbe748ae"]]
if [list(t[:3]) for t in steps]!=expected: raise SystemExit('Plan mismatch')
a.check_libraries(steps)
ad=osn.DesignAdapter(R,c)
libs=osn.libraries(steps,ad)
good,bad=osn.selftest(steps,libs,ad)
print('Plan A: 5760x3840 -> 3840x2560. Offline checks:',len(good),bad)
if bad: raise SystemExit(1)
if sys.argv[1]=='apply':
    a.one_session_apply(steps,'6.02','NTSC',a.last_result_sha())
elif sys.argv[1] in ('read','encoder'):
    level,S=(18,E) if sys.argv[1]=='encoder' else (8,S)
    R.DESIGN_LIBS[S]={int(k):tuple(v) for k,v in pins[S].items()}
    sys.argv=['ct6_level1_run.py','--level',str(level),'--design',S,'--go','--firmware-shown','6.02','--library-sha256',pins[S][str(level)][1]]
    clear=a.last_result_sha()
    if clear: sys.argv.extend(['--clear-result',clear])
    R.main()

