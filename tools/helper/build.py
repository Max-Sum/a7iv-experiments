"""Compile Arcane Lantern's CT6 helper (readcheck.c) for one design header.

	python tools/helper/build.py <header> [--levels 18 19 20] [--out DIR]

The header's file name selects the helper macro and the design name:

	expected_mp_<name>.h      MP_H, libmpr and appFw.so code sites, levels 18 19 20
	expected_ad_<name>.h      AD_H, av-cam sites, levels 29 30
	expected_sites_<name>.h   SITES_H, sensor drive-parameter sites, levels 5 6 8
	words_<name>.h            WORDS_H, scaler and output words, levels 16 17
	expected_dmm_<name>.h     DMM_SITES_H, DMM buffer words, levels 13 14
	expected_dump_<name>.h    DUMP_H, read-only memory dump, level 31

Writes libJit_level<L>_<name>.so, the name the CT6 runner expects, into DIR (default: the header's folder) and prints each SHA-256.
Levels that link libsencore.so link Sony's firmware/libsencore.so by default, or with --stub the stub built from
stub_libsencore.c. The two can give different bytes. --sencore links it for every kind. A linked library changes the
output bytes, so match what the pinned build did. Needs the `ziglang` 0.13 package.
readcheck.c is Arcane Lantern's, unchanged, GPL-3.0-only (https://github.com/ArcaneLantern).
"""
import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = next(p for p in HERE.parents if (p / 'AGENTS.md').is_file())
FLAGS = ['-target', 'aarch64-linux-gnu', '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-fPIC', '-shared', '-nostdlib',
	'-ffreestanding', '-fno-stack-protector', '-fno-builtin', '-fno-asynchronous-unwind-tables', '-Wl,-soname,libJit.so',
	'-Wl,--no-undefined', '-Wl,-z,now', '-g0', '-s', '-Wl,-z,max-page-size=4096']
AVCAM_PHYS = '-DAVCAM_PHYS=0x401000000UL'
# prefix: (macro, default levels, passes DESIGN_LABEL, links libsencore)
KINDS = {
	'expected_mp_': ('MP_H', (18, 19, 20), False, False),
	'expected_ad_': ('AD_H', (29, 30), False, False),
	'expected_sites_': ('SITES_H', (5, 6, 8), True, True),
	'words_': ('WORDS_H', (16, 17), True, True),
	'expected_dmm_': ('DMM_SITES_H', (13, 14), True, True),
	'expected_dump_': ('DUMP_H', (31,), False, False),
}


def zig(*args):
	subprocess.run([sys.executable, '-m', 'ziglang', 'cc', *args], check=True)


def kind_of(header):
	for prefix, kind in KINDS.items():
		if header.name.startswith(prefix):
			return header.name[len(prefix):-2], kind
	raise SystemExit(f'{header.name}: unknown header kind, expected one of {", ".join(KINDS)}')


def build(header, levels=None, out=None, stub=False, name_format='libJit_level{level}_{name}.so', sencore=None):
	"""Return {level: path} for the libraries built from header. sencore=True links libsencore for any kind."""
	header = header.resolve()
	name, (macro, default_levels, labelled, links) = kind_of(header)
	sencore = links if sencore is None else sencore
	out = (out or header.parent).resolve()
	built = {}
	with tempfile.TemporaryDirectory() as tmp:
		extra = []
		if sencore and not stub:
			extra = [str(REPO / 'firmware/libsencore.so')]
		elif sencore:
			stub = Path(tmp) / 'libsencore.so'
			zig('-target', 'aarch64-linux-gnu', '-shared', '-nostdlib', '-fPIC', '-Wl,-soname,libsencore.so',
				'-Wl,--allow-shlib-undefined', '-Wl,-z,undefs', str(HERE / 'stub_libsencore.c'), '-o', str(stub))
			extra = [str(stub)]
		for level in levels or default_levels:
			path = out / name_format.format(level=level, name=name)
			defines = [f'-DLEVEL={level}', f'-D{macro}="{header}"', AVCAM_PHYS]
			if labelled:
				defines.append(f'-DDESIGN_LABEL="{name}"')
			zig(*FLAGS, *defines, str(HERE / 'readcheck.c'), *extra, '-o', str(path))
			path.chmod(0o644)
			built[level] = path
	return built


def main():
	p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	p.add_argument('header', type=Path)
	p.add_argument('--levels', type=int, nargs='+')
	p.add_argument('--out', type=Path)
	p.add_argument('--stub', action='store_true', help='link the libsencore stub instead of firmware/libsencore.so')
	p.add_argument('--sencore', action='store_true', help='also link libsencore for MP and AD headers, as the ntsc-50p builds did')
	args = p.parse_args()
	for level, path in build(args.header, args.levels, args.out, args.stub, sencore=args.sencore or None).items():
		print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name)


if __name__ == '__main__':
	main()
