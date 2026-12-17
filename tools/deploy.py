"""Copy a runner and the helper libraries it names into a kit's CT6_memory_read_check folder.

	python tools/deploy.py <runner.py> [<pins.json> ...] --kit <a7iv-open-gate-test checkout>

The runner and pins files name each library as ('libJit_level<L>_<design>.so', '<sha256>'). For each one this
script finds a library with that SHA-256 in this repository or already in the kit's helper/ folder, and copies
it to helper/ under the pinned name. It copies the runner and the pins files next to the kit's
ct6_level1_run.py. It stops before copying anything if a pinned library is missing. It never talks to a camera.
"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
CT6 = 'windows/tools/camera_tests/CT6_memory_read_check'
PAIR = re.compile(r"(libJit_level\d+_[\w.]+?\.so)['\"]\s*,\s*['\"]([0-9a-f]{64})")


def sha256(path):
	return hashlib.sha256(path.read_bytes()).hexdigest()


def pinned(files):
	"""Every (library name, sha256) pair in the runner and pins files."""
	pairs = set()
	for f in files:
		text = f.read_text(encoding='utf-8')
		pairs |= set(PAIR.findall(text))
		if f.suffix == '.json':
			pairs |= set(PAIR.findall(json.dumps(json.loads(text))))
	return sorted(pairs)


def main():
	p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	p.add_argument('runner', type=Path)
	p.add_argument('pins', type=Path, nargs='*')
	p.add_argument('--kit', type=Path, required=True)
	args = p.parse_args()
	ct6 = args.kit / CT6
	helper = ct6 / 'helper'
	if not (ct6 / 'ct6_level1_run.py').is_file():
		raise SystemExit(f'{ct6} has no ct6_level1_run.py. Pass the root of an a7iv-open-gate-test checkout.')
	by_sha = {}
	for lib in [*REPO.glob('experiments/**/*.so'), *helper.glob('*.so')]:
		by_sha.setdefault(sha256(lib), lib)
	wanted = pinned([args.runner, *args.pins])
	missing = [name for name, digest in wanted if digest not in by_sha]
	if missing:
		raise SystemExit('no library with the pinned SHA-256 for: ' + ', '.join(missing) + '. Run .venv/bin/python tools/materialize.py --build first.')
	for name, digest in wanted:
		target = helper / name
		if target.exists() and sha256(target) == digest:
			continue
		shutil.copyfile(by_sha[digest], target)
		print('helper/' + name)
	for f in [args.runner, *args.pins]:
		shutil.copyfile(f, ct6 / f.name)
		print(f.name)
	print(f'{len(wanted)} libraries checked. Run the runner from {ct6}.')


if __name__ == '__main__':
	main()
