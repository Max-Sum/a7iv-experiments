import open_gate_apply as a
import sys
c,R,osn=a.one_session_modules()
sys.argv=['ct6_level1_run.py','--level','9','--go','--firmware-shown','6.02','--library-sha256',R.LIBS[9][1]]
clear=a.last_result_sha()
if clear: sys.argv.extend(['--clear-result',clear])
R.main()