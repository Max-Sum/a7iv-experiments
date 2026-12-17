"""Decode the official ILCE-7M4 6.02 update and extract the files the scripts in this repository read.

	python tools/firmware/extract.py <BODYDATA.DAT> --cfw <sony-a7m4-custom-firmware checkout>

Writes firmware/ at the repository root and checks every file against FILES. Needs `cryptography` and
`dissect.extfs`. Decoding uses Erlla's sony-a7m4-custom-firmware (`a7m4.firmware`), which this script imports
from the checkout given with --cfw. Sony owns these files. Do not commit or share them.
"""
import argparse
import hashlib
import io
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT = REPO / 'firmware'

BODYDATA_SHA256 = 'ad6df47a0a93a46336b9920a0d8891d0c766f8c96fa68ebda8685f6c21621188'
AVCAM_OFFSET = 0x1c64b400   # av-cam image inside plain.bin
AVCAM_CARVE = {'av-cam.carved.bin': 0x800000, 'av-cam.image.bin': 0xc00000}   # first 8 MiB and first 12 MiB

FILES = {
	'plain.bin': '4fd810b8d20ea239e0df01aded90687baef1ca2c8df208a7f58c4989f85799c3',
	'appFw.so': '1e1b9202eaa69198f20df03dbfdab2f103b206cc4ebcd2e7bd817e6a710018a2',
	'libmpr.so': '1a7a8007828810f948eb4fb95b9a269176355553a69977f6d8f2ae59516f5532',
	'libInfraAvbbc.so': '70b3ec43cfc2a3f69e54c296744875f220409e1588fa1598d66708187e20bea8',
	'libsencore.so': 'f58b97548062b8c5ab819f109e7cd64b57b1724e7885ca066358a0dc4849f742',
	'libSysDef.so': 'e4c1f25705e0fd4ae08dec4088a5a6957168bee6a2119b3cdf78371552174e5e',
	'CPAPP-B.BIN': '7b9b137d696e5972d20db7f9119076172ed8e0730805d7f0b4c31b87689e2c2b',
	'av-cam.carved.bin': '1ed32ad6637a437e166673cad0918ec5ca17bfb21add7c3ff00c43b1fb90c14a',
	'av-cam.image.bin': '641e343d5eecfe9cca4406bd3a781340ef3a952495ec936bfa9e052a0db4a950',
}
AP_LIBS = ['appFw.so', 'libmpr.so', 'libInfraAvbbc.so', 'libsencore.so', 'libSysDef.so']


def sha256(path):
	h = hashlib.sha256()
	with open(path, 'rb') as f:
		for block in iter(lambda: f.read(1 << 20), b''):
			h.update(block)
	return h.hexdigest()


def find_in_ext(fs, name):
	for folder in ('lib', 'usr/lib', 'lib64'):
		try:
			return fs.get(f'{folder}/{name}').open().read()
		except Exception:
			continue
	raise SystemExit(f'{name} not found in the AP file system')


def main():
	p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	p.add_argument('bodydata', type=Path)
	p.add_argument('--cfw', type=Path, required=True, help='path to a sony-a7m4-custom-firmware checkout')
	args = p.parse_args()
	sys.path.insert(0, str(args.cfw.resolve()))
	from a7m4.firmware import decode, tar_index
	from a7m4.fat import Fat
	from dissect.extfs import ExtFS

	if sha256(args.bodydata) != BODYDATA_SHA256:
		raise SystemExit('BODYDATA.DAT is not the official ILCE-7M4 6.02 update')
	OUT.mkdir(exist_ok=True)
	plain = OUT / 'plain.bin'
	if not plain.exists():
		print('decoding plain.bin (about 750 MB)')
		decode(args.bodydata, output=plain)
	index = tar_index(plain)
	with plain.open('rb') as f:
		off, size = index['0700_part_image/dev/nflasha15']
		f.seek(off)
		fs = ExtFS(io.BytesIO(f.read(size)))
		for name in AP_LIBS:
			(OUT / name).write_bytes(find_in_ext(fs, name))
		off, size = index['0700_part_image/dev/nflasha8']
		f.seek(off)
		(OUT / 'CPAPP-B.BIN').write_bytes(Fat(f.read(size)).read('CPAPP-B.BIN'))
		for name, count in AVCAM_CARVE.items():
			f.seek(AVCAM_OFFSET)
			(OUT / name).write_bytes(f.read(count))

	bad = [n for n, want in FILES.items() if sha256(OUT / n) != want]
	for n in FILES:
		print(('BAD ' if n in bad else 'ok  ') + n)
	sys.exit(1 if bad else 0)


if __name__ == '__main__':
	main()
