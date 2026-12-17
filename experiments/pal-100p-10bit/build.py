# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Local modification: PAL HD 100p AVC encoder experiment, based on Arcane Lantern's kit.
REPO = next(p for p in __import__("pathlib").Path(__file__).resolve().parents if (p / "AGENTS.md").is_file())
import sys
sys.path[:0] = [f'{REPO}/tools/{d}' for d in ('firmware', 'helper', 'emu')]
import hashlib, json, subprocess, sys
from pathlib import Path
here = Path(__file__).resolve().parent
og = here.parent / 'og-30p'
import mkheader, emu_helper as em
from mp_tables import AV, LM
from desc import desc
from build import build as build_helper
import struct
version = sys.argv[1] if len(sys.argv)>1 else 'v1'
if version not in ('v1','v2'): raise SystemExit('choose v1 or v2')
name = 'hd100pal422_' + version
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(AV) == '1ed32ad6637a437e166673cad0918ec5ca17bfb21add7c3ff00c43b1fb90c14a'
if version == 'v1':
    d, w = desc(66)
    p = 0x39fdcc
    assert w[:11] == (4,0,9,0,21,0,0,0,0,1,104301)
else:
    # C0807 SPS. The other match (#95) uses input rate 240, not normal movie.
    d, w = desc(11)
    p = 0x39c6cc
    assert w[:11] == (4,0,8,0,26,0,0,0,0,1,51)
    assert AV[p+0xa7] == 51 and struct.unpack_from('<HI',AV,p+0xd2)==(1200,240000)
    assert struct.unpack_from('<4I',AV,p+0xb8)==(7,12206,5,203124)
    assert struct.unpack_from('<HH',AV,d+0x7e)==(1920,1080)
assert int.from_bytes(AV[p+32:p+36], 'little') == w[10]
# Leave lookup tuples intact. Only replace the payload fields shared by the
# HD 50p and UHD 50p AVC pairs. Keep prediction mode, level, GOP and timing.
sites = []
expected = bytearray(AV)
def change(base, rel, old, new, pairs):
    at = base + rel
    a, b = bytes.fromhex(old), bytes.fromhex(new)
    assert len(a)==len(b) and AV[at:at+len(a)]==a
    for src,dst in pairs:
        assert AV[src+rel:src+rel+len(a)]==a and AV[dst+rel:dst+rel+len(b)]==b
    sites.append((at,len(a),1,a,b))
    expected[at:at+len(a)] = b
dp = [(desc(i)[0],desc(j)[0]) for i,j in [(15,63),(81,39)]]
pp = [(0x39cacc,0x39facc),(0x3a0ccc,0x39e2cc)]
for base, start, pairs in [(d,0x82,dp),(p,0x92,pp)]:
    change(base,start,'0001','0102',pairs)
    change(base,start+4,'0105','0004',pairs)
change(p,0xa6,'64','7a',pp)
change(p,0xa8,'0100','0201',pp)
for base,rel,size in [(d,0,12),(d,16,12),(d,40,4),(d,120,10),(p,0,16),
                      (p,20,16),(p,0x8e,4),(p,0x9c,4),(p,0xa7,1),(p,0xd2,6)]:
    at=base+rel
    sites.append((at,size,0,AV[at:at+size],b''))
if version == 'v2':
    for offset in [p+0xb8,desc(66)[0]+0x82,0x39fdcc+0xa6]:
        sites.append((offset,16,0,AV[offset:offset+16],b''))
hdr=here/'headers'/f'expected_mp_{name}.h'
mkheader.write(str(hdr),name,sites,[(0x222be0,4,0,LM[0x222be0:0x222be4],b'')],
               'Local PAL HD 100p variant based on Arcane Lantern https://github.com/ArcaneLantern GPL-3.0-only')
build_helper(hdr,out=here/'libs',name_format='{name}_L{level}.so')
lm=LM.ljust(em.pg(len(LM)),b'\0')
def lib(level): return here/'libs'/f'{name}_L{level}.so'
def run(level, before, after, verdict):
    r=em.Run(str(lib(level)),level,av=bytes(before),lm=lm).go()
    assert not r.bad and bytes(r.av)==after and r.lm_now()==lm and verdict in r.text(), r.text()[-900:]
    print(level, r.text().strip().splitlines()[-1])
run(18,AV,AV,'verdict: READY')
run(19,AV,expected,'DONE')
run(18,expected,expected,'verdict: APPLIED')
run(19,expected,expected,'NOTHING TO DO')
run(20,expected,AV,'DONE')
for off in [d+40,p+0xa6]:
    bad=bytearray(AV)
    bad[off]^=1
    run(19,bad,bad,'!!')
pins={level:[f'libJit_level{level}_{name}.so',sha(lib(level).read_bytes())] for level in (18,19,20)}
(here/'windows'/('pins.json' if version=='v1' else 'hd100pins_v2.json')).write_text(json.dumps({name:pins},indent=2))
