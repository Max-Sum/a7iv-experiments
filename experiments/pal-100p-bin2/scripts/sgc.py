"""Build a single-stripe HD image record (3000 bytes, the family of 0xbfa518) for a 2x2-binned front end.

Samples: stock 0xbfa518 (0xae0, 2334x1314 -> 1920x1080), 0xbfbc88 (0xb20, -> 2160x1214), 0xbfb0d0 (0xae1, 1558x878 -> 1920x1080)
and the custom firmware's full-width 1:1 record at 0x1113b4 (3504x2336, Erlla/sony-a7m4-custom-firmware v0.1.5, read from
firmware/CPAPP-B.cfw015.BIN). Each word that differs among them is fitted as s*P + a*colpad + b*rowpad + c*sy + d*sx + k, with P
one geometry parameter, and predicted for the target. The simplest form wins. Words no form fits, and ties, have hand rules in
RULES, each checked against the samples and the stock 2x2 records 0xc01a48 (0x5002) and 0xc02600 (0x5004) where they apply.
The scaler anchors follow the FX2 planner (third_party/fx2 width_model.py) reduced to one stripe; check() verifies them on the
three stock samples. Approach after Arcane Lantern's gen_width_records.py (https://github.com/ArcaneLantern), GPL-3.0-only.
"""
import collections
import itertools
import struct
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
BASE = 0x108000
CP = (REPO / 'firmware/CPAPP-B.BIN').read_bytes()
CFW = REPO / 'firmware/CPAPP-B.cfw015.BIN'
WORDS = 1500


def words(blob, va):
    return list(struct.unpack_from('<%dH' % WORDS, blob, va - BASE))


def samples():
    cfw = CFW.read_bytes()
    return {'hd': words(CP, 0xBFA518), 'b20': words(CP, 0xBFBC88), 'ae1': words(CP, 0xBFB0D0), 'cfw': words(cfw, 0x1113B4)}


def ru(x, m):
    return -(-x // m) * m


def scaler(cw, ch, margin, read_h, dw, dh):
    """One-stripe planner: steps, phases and pads for a crop of cw x ch scaled to dw x dh."""
    hs, vs = round(4096 * cw / dw), round(4096 * ch / dh)
    s0 = ((cw - 1) * 4096 - (dw - 1) * hs) // 2
    c = 0
    while s0 + margin * 4096 - (c + 2) * hs >= 0:
        c += 2
    r = 0
    while ((read_h - 1) * 4096 - (dh + 2 * (r + 2) - 1) * vs) // 2 >= 0:
        r += 2
    nout = dh + 2 * r
    return dict(hstep=hs, vstep=vs, phase=s0 + margin * 4096 - c * hs, colpad=c, rowpad=r, out=dw + 2 * c, Nout=nout,
                vphase=((read_h - 1) * 4096 - (nout - 1) * vs) // 2)


def params(w):
    g = lambda o: w[o // 2]
    return dict(lineW=g(4), lineH=g(6), sx=g(8), sy=g(0xa), readW=g(0xc), readH=g(0xe), padH=g(0x10) - g(8), cropW=g(0x14),
                cropH=g(0x16), dstW=g(0x1a4), dstH=g(0x1a6), srcw=g(0x77e), Nout=g(0x780), out=g(0x782), vstep=g(0x784),
                hstep=g(0x786), phase=g(0x788), vphase=g(0x78c), colpad=g(0x184), rowpad=g(0x186), rdw=g(0x12c))


def check(P):
    for k in ('hd', 'b20', 'ae1'):
        p = P[k]
        m = scaler(p['cropW'], p['cropH'], p['padH'], p['readH'], p['dstW'], p['dstH'])
        assert all(m[x] == p[x] for x in m), (k, m)
        assert p['srcw'] == p['readW'] + 2 and p['rdw'] == ru(p['srcw'], 64) and p['lineW'] == p['sx'] + p['rdw'], k
        assert p['lineH'] == p['readH'] + p['sy'], k


def target(crop_h, pdaf_rows, v_offset):
    """Full-width 2x2 front end (receiver as 0x5002: 6 + 3504 + 6, V lead-in 10 + 4), crop_h rows, scaled to 1920x1080."""
    t = dict(cropW=3504, cropH=crop_h, readW=3516, readH=crop_h + 8, padH=6, dstW=1920, dstH=1080, sx=80, sy=14)
    t.update(scaler(3504, crop_h, 6, crop_h + 8, 1920, 1080))
    t.update(srcw=t['readW'] + 2, rdw=ru(t['readW'] + 2, 64))
    t.update(lineW=t['sx'] + t['rdw'], lineH=t['readH'] + t['sy'], pdaf=pdaf_rows, voff=v_offset)
    return t


EXTRA = ('colpad', 'rowpad', 'sy', 'sx')


def pvals(p):
    out = {'1': 1}
    for k, v in p.items():
        out[k], out[k + '//2'], out[k + '//4'] = v, v // 2, v // 4
    return out


def forms_index(names, P, T):
    PV, TV = {n: pvals(P[n]) for n in names}, pvals(T)
    idx = collections.defaultdict(dict)
    for k in TV:
        if k not in PV[names[0]]:
            continue
        for s in (1, -1):
            for co in itertools.product((-1, 0, 1), repeat=len(EXTRA)):
                if k in EXTRA and any(co):
                    continue
                f = lambda pv: s * pv[k] + sum(c * pv[e] for c, e in zip(co, EXTRA))
                vs = [f(PV[n]) for n in names]
                key = tuple(v - vs[0] for v in vs[1:])
                cost = (k != '1') + sum(map(abs, co))
                d, off = idx[key], f(TV) - vs[0]
                if off not in d or d[off][0] > cost:
                    d[off] = (cost, k, s, co)
    return idx


def rules(T):
    """Hand rules: offset -> (value, reason). X = 0x2b6 = PDAF rows + 69 in 2x2 modes (0x5002 97 -> 166, 0x5004 65 -> 134;
    3x3: + 63)."""
    X = T['pdaf'] + 69
    R = {}
    for o in (0x186, 0x79C, 0x7A4, 0x7B4, 0x836, 0x850, 0x858, 0x868, 0x8EA):
        R[o] = (T['rowpad'], 'rowpad (hd/b20 2, ae1/cfw 4)')
    for o in (0x590, 0x594):
        R[o] = (T['cropH'] // 4 + 2, 'cropH/4 + 2')
    for o in (0x1E, 0x42, 0x7E, 0xA2):
        R[o] = (4, '2x2 front end: cfw and 0x5004 4, 3x3 30')
    R[0x142] = (32, '2x2: cfw and 0x5004 32, 3x3 8')
    for o in (0x1AC, 0x1C4):
        R[o] = (ru(T['dstW'] // 4, 16), 'ru(dstW/4, 16)')
    for o in (0x1DE,):
        R[o] = (T['pdaf'] + 4, 'PDAF rows + 4 (table 0x38 f13)')
    for o in (0x1E6, 0x1EE, 0x208, 0x210, 0x218):
        R[o] = (T['pdaf'], 'PDAF rows (table 0x38 f13)')
    for o in (0x1DC, 0x1E4, 0x1EC, 0x206, 0x20E, 0x216):
        R[o] = (None, 'keep: 3528/3520/3516 in every full-width mode')
    for o in (0x232, 0x238, 0x23A, 0x23E, 0x240):
        R[o] = (0, 'cfw clears this rect')
    for o in (0x274, 0x278, 0x27A, 0x302, 0x30E, 0x316, 0x31E):
        R[o] = (None, 'keep: same in hd, b20 and cfw')
    R[0x2B6], R[0x318] = (X, 'X'), (X, 'X')
    R[0x290] = (X - 28 - T['sy'], 'X - 28 - sy')
    R[0x310], R[0x320] = (X - T['sy'], 'X - sy'), (X - T['sy'], 'X - sy')
    R[0x314] = (X - 1, 'X - 1')
    R[0x2A0] = (T['readH'] + X + 1, 'readH + X + 1')
    R[0x300] = (T['readH'] + X, 'readH + X')
    for o in (0x30C, 0x31C, 0x32E):
        R[o] = (T['readH'] + X - 1, 'readH + X - 1')
    R[0x328], R[0x3B8] = (None, 'keep: tracks HMAX (ae0 357 -> 980)'), (None, 'keep: tracks HMAX')
    for o in (0x33C, 0x34A, 0x354, 0x362):
        R[o] = (14, 'receiver start: table 0x18 f3 + f4 = 8 + 6')
    for o in (0x33E, 0x356):
        R[o] = (14 + T['readW'] - 1, 'receiver start + readW - 1')
    R[0x460] = (880, 'cfw: wide lines use the 3-partition line memory (cfw 880, 0x880 L 881); ceil(srcw/8) holds only for 2 partitions')
    R[0x59C] = (T['rdw'] * 7 // 2, 'rdw * 3.5')
    R[0x5A4] = (41472, 'cfw (full-width 2x2)')
    R[0x5AC] = (4096, '4096 in every 3-partition record (cfw, 0x880 L/R, 0x821 L/R)')
    for base in (0x698, 0xA48, 0xAE8, 0xB88):
        R[base] = (1176, 'cfw (rdw 3520)')
        for o in (base + 8, base + 12, base + 16):
            R[o] = (880, 'cfw (rdw / 4)')
    for o in (0x7EE, 0x8A2):
        R[o] = (T['dstW'] // 2 + 9 + T['colpad'] // 2, 'dstW/2 + 9 + colpad/2')
    for o, v in ((0x948, 25452), (0x94A, 193), (0x94C, 25748), (0x950, 26044), (0x958, 74), (0x99C, 10)):
        R[o] = (v, '2x2: 0x5002, 0x5004 and cfw')
    R[0x95E] = (T['voff'], 'sensor V offset (table 0x14 f3): ae0 120, ae1 338, 0x5004 388')
    return R


def build(T, names=('hd', 'b20', 'ae1', 'cfw'), base='hd', S=None):
    S = S or samples()
    P = {n: params(S[n]) for n in S}
    check(P)
    idx = forms_index(list(names), P, T)
    R = rules(T)
    out, log = list(S[base]), []
    for i in range(WORDS):
        o = 2 * i
        vals = [S[n][i] for n in names]
        if o in R:
            v, why = R[o]
            out[i] = S[base][i] if v is None else v
            log.append((o, vals, out[i], 'rule: ' + why))
            continue
        if len(set(vals)) == 1:
            continue
        key = tuple(v - vals[0] for v in vals[1:])
        cand = {vals[0] + off: f for off, f in idx.get(key, {}).items() if 0 <= vals[0] + off <= 0xFFFF}
        if not cand:
            raise SystemExit('no model for +0x%x %s' % (o, vals))
        best = min(f[0] for f in cand.values())
        top = {v: f for v, f in cand.items() if f[0] == best}
        if len(top) > 1:
            raise SystemExit('tie at +0x%x %s: %s' % (o, vals, top))
        (v, f), = top.items()
        out[i] = v
        log.append((o, vals, v, 'fit: %s%s%s' % ('-' if f[2] < 0 else '', f[1], ''.join(
            ' %+d*%s' % (c, e) for c, e in zip(f[3], EXTRA) if c))))
    return struct.pack('<%dH' % WORDS, *out), log


if __name__ == '__main__':
    T = target(1746, 73, 294)
    rec, log = build(T)
    print({k: T[k] for k in ('hstep', 'vstep', 'phase', 'colpad', 'rowpad', 'out', 'Nout', 'vphase', 'srcw', 'rdw', 'lineW', 'lineH')})
    stock = struct.pack('<%dH' % WORDS, *samples()['hd'])
    print(sum(a != b for a, b in zip(struct.unpack('<1500H', rec), struct.unpack('<1500H', stock))), 'words differ from stock 0xbfa518')
