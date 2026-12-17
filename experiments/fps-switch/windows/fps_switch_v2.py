"""Run from Arcane Lantern's CT6_memory_read_check folder. ILCE-7M4 6.02 only."""
import argparse
import hashlib
from pathlib import Path
import sys

NAME = 'fpsswitch_v2'
LIBS = {
    18: ('libJit_level18_fpsswitch_v2.so', '4be5e57969260ff7b3f58b72369fbce42bc90450d966598adeead13150b67a84'),
    19: ('libJit_level19_fpsswitch_v2.so', 'ae7e1fb474085dd05c8bd64242f33c89099812ee5e3490b0a1f563af46534440'),
    20: ('libJit_level20_fpsswitch_v2.so', 'd9a4b7e28a09a284e27beb6e67feca600c066256109d92ed2cc4e3f80cac4a19'),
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
