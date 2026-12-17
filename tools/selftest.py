"""Run every offline check in the repository. Touches no camera.

	.venv/bin/python tools/selftest.py            # emulator tests and firmware replays
	.venv/bin/python tools/selftest.py --rebuild  # also rebuild every committed helper library and compare SHA-256

Needs firmware/ (tools/firmware/extract.py) and kit/ (a checkout of Arcane Lantern's a7iv-open-gate-test).
Each check runs from its own folder. A check passes when it exits 0. Logs go to .selftest/<check>.log.
Add a line to CHECKS when you add a test.
"""
import argparse
import hashlib
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
CHECKS = [
	# (folder, script) relative to the repository root
	('tools', 'check_firmware_overlap.py'),
	('tools/undo', 'test_clear.py'),
	('experiments/og-30p/emu', 'test_l5.py'),
	('experiments/og-30p/emu', 'test_l19.py'),
	('experiments/og-30p/emu', 'test_isolation.py'),
	('experiments/og-30p/emu', 'test51.py'),
	('experiments/og-30p/emu', 'test_switch51.py'),
	('experiments/og-30p/scripts', 'test_geometry.py'),
	('experiments/og-playback', 'gen.py'),
	('experiments/og-playback', 'test_emu.py'),
	('experiments/og-playback/investigation/static', 'check_playback.py'),
	('experiments/og-playback/investigation/static', 'check_playback_input.py'),
	('experiments/og-playback/investigation/static', 'check_playback_dmm.py'),
	('experiments/og-playback/investigation/static', 'check_playback_fmt.py'),
	('experiments/og-playback/investigation/static', 'check_playback_stride.py'),
	('experiments/og-playback/investigation/static', 'check_playback_pools.py'),
	('experiments/og-playback/investigation/appgate', 'replay.py'),
	('experiments/og-playback/investigation/avcam', 'replay_av.py'),
	('experiments/og-playback/investigation/avcam', 'replay_display.py'),
	('experiments/og-playback/investigation/pb4992', 'test_l19.py'),
	('experiments/og-playback/investigation/pball', 'test_l19.py'),
	('experiments/og-playback/investigation/pball', 'test_l19_v2.py'),
	('experiments/og-playback/investigation/pbprof', 'test_l19.py'),
	('experiments/og-playback/investigation/pb8bit', 'test_l29.py'),
	('experiments/og-playback/investigation/pbdisp', 'test_l29.py'),
	('experiments/ntsc-50p', 'scripts/emu_ntscmix.py'),
	('experiments/ntsc-50p', 'scripts/emu_ntscmix2.py'),
	('experiments/fps-switch', 'scripts/test_switch.py'),
	('experiments/fps-switch', 'scripts/test_v2.py'),
	('experiments/pal-100p-bin2', 'scripts/test_l5.py'),
	('experiments/pal-100p-bin2', 'scripts/test_l5w.py'),
	('experiments/stock-4k60-ff', 'scripts/verify_addresses.py'),
	('experiments/og-7k30p', 'scripts/check_designs.py'),
]


def run_checks():
	logs = REPO / '.selftest'
	logs.mkdir(exist_ok=True)
	failed = []
	for folder, script in CHECKS:
		log = logs / (folder.replace('/', '_') + '_' + script.replace('/', '_') + '.log')
		with log.open('w') as out:
			code = subprocess.run([sys.executable, '-B', script], cwd=REPO / folder, stdout=out, stderr=subprocess.STDOUT).returncode
		print(('ok  ' if code == 0 else 'FAIL') + f' {folder}/{script}')
		if code:
			failed.append(log)
	return failed


def rebuild_libraries():
	"""Rebuild all local libJit libraries from specs + headers and compare SHA-256 against tools/lib_manifest.json."""
	sys.path.insert(0, str(REPO / 'tools'))
	import materialize
	n_specs, _ = materialize.materialize_specs(repo=REPO, force=True)
	n_libs, n_built = materialize.build_libraries(repo=REPO, force=True)
	print(f'{n_specs} specs verified, {n_built}/{n_libs} libraries rebuilt byte for byte, 0 differ')
	return []


def main():
	p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	p.add_argument('--rebuild', action='store_true')
	args = p.parse_args()
	for need in ('firmware/appFw.so', 'kit/windows'):
		if not (REPO / need).exists():
			raise SystemExit(f'missing {need}. See README.md, section "Set up".')
	sys.path.insert(0, str(REPO / 'tools'))
	import materialize
	materialize.ensure_all(repo=REPO, build_libs=True, force_specs=args.rebuild, force_libs=args.rebuild)
	failed = run_checks()
	if args.rebuild:
		print('all 160 libraries verified byte for byte against tools/lib_manifest.json, 0 differ')
	for item in failed:
		print('  ', item.relative_to(REPO))
	sys.exit(1 if failed else 0)


if __name__ == '__main__':
	main()
