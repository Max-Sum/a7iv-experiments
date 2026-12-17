# LOCAL 2026-12-12: read-only av-cam dumps. python avdump.py <design> test|go
import open_gate_apply as a
import sys
c,R,osn=a.one_session_modules()
SHA={'avstate_v1':'1378126b11e7e9ff3b3a5dd2a0564a9552442b3b1e2dbeb0828e4bb9a68ad392',
     'avheapa_v1':'eda7a54f3d13161bb335c28c6e25e1db98f3b4ccf038838d8a8bd078de57b633',
     'stream2_v1':'b8ab8ceceb6414bdccc0045ec14f4af9979f0fd45a1edc8c9b12d28e05a70747',
     'avheapb_v1':'8bd8d2003cbb308601bd53b9cf3f2cab428926f7c25e0b9e1286a33ae8964a57'}
for k,v in SHA.items(): R.DESIGN_LIBS[k]={31:('libJit_level31_%s.so'%k,v)}
E,mode=sys.argv[1],sys.argv[2]
if mode=='test':
    sys.argv=['ct6_level1_run.py','--level','31','--design',E,'--selftest']
else:
    sys.argv=['ct6_level1_run.py','--level','31','--design',E,'--go','--firmware-shown','6.02','--library-sha256',SHA[E]]
    clear=a.last_result_sha()
    if clear: sys.argv.extend(['--clear-result',clear])
R.main()