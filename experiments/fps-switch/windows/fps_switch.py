"""Run from Arcane Lantern's CT6_memory_read_check folder. ILCE-7M4 6.02 only."""
import argparse
import hashlib
from pathlib import Path
import sys

NAME = 'fpsswitch_v1'
LIBS = {
    18: ('libJit_level18_fpsswitch_v1.so', 'e042385abaebef5d4b1a64d832a469b81e6ef5467a476e270c00f89cfeba8483'),
    19: ('libJit_level19_fpsswitch_v1.so', '1030eee5a80f638b39c049c045671169f86376d7bf471738d5492116930717e0'),
    20: ('libJit_level20_fpsswitch_v1.so', '614235773cf32b8408064a59f1b3f87d0eda1e2c87869636e83a1581fb83a331'),
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('action', choices=['test', 'read', 'apply', 'undo'])
args = parser.parse_args()
for filename, digest in LIBS.values():
    path = Path(__file__).resolve().parent / 'helper' / filename
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit(f'Missing or mismatched helper: {path}')
if args.action == 'test':
    print('Three pinned helpers verified offline.')
    raise SystemExit(0)

import open_gate_apply as kit

_, runner, _ = kit.one_session_modules()
runner.DESIGN_LIBS[NAME] = LIBS
level = {'read': 18, 'apply': 19, 'undo': 20}[args.action]
sys.argv = ['ct6_level1_run.py', '--level', str(level), '--design', NAME, '--go',
            '--firmware-shown', '6.02', '--library-sha256', LIBS[level][1]]
clear = kit.last_result_sha()
if clear:
    sys.argv.extend(['--clear-result', clear])
runner.main()
