"""HD100 2x2 home test: readout (stock / 12-bit type) x encoding (4:2:0 8-bit / 4:2:2 10-bit).

Each clip: lens cap on for ~3 s, cap off, then a static scene, camera untouched.
The script finds the dark part and the scene part itself, labels the clip from the
file itself (pix_fmt + RTMD readout time), and reports:
  dark:  black level, temporal noise, fixed-pattern noise (row / column / pixel)
  scene: temporal noise vs output signal (a photon-transfer curve, binned in 10-bit codes),
         SNR at fixed signal levels, how many shadow codes are never used
All values are 10-bit limited-range codes (8-bit codes x4).

    python analyze.py C0901.MP4 C0902.MP4 ...        -> one JSON line per clip, then the 2x2 table
"""
import collections
import json
import subprocess as sp
import sys
from pathlib import Path

import numpy as np

W, H = 1920, 1080
READOUT = {6503: 'stock', 8925: 'hq12'}
PRESET = {('stock', 'yuv420p'): 'A', ('stock', 'yuv422p10le'): 'B',
          ('hq12', 'yuv420p'): 'C', ('hq12', 'yuv422p10le'): 'D'}
NAME = {'A': 'stock readout + 8-bit', 'B': 'stock readout + 10-bit',
        'C': 'HQ readout + 8-bit', 'D': 'HQ readout + 10-bit'}
LEVELS = (96, 160, 256, 400, 600, 800)        # 10-bit Y where SNR is read off the curve
GUARD = ('8108', '8109', '810a', '810b', '810c')  # exposure-related RTMD tags: must match across clips


def probe(clip, *args):
    return json.loads(sp.check_output(['ffprobe', '-v', 'error', *args, '-of', 'json', clip]))


def rtmd(clip):
    streams = probe(clip, '-show_streams')['streams']
    meta = next((s for s in streams if s.get('codec_tag_string') == 'rtmd'), None)
    if meta is None:
        return {}, {}
    sizes = [int(p['size']) for p in probe(clip, '-select_streams', str(meta['index']),
                                           '-show_entries', 'packet=size')['packets']]
    readout, guard = collections.Counter(), {t: collections.Counter() for t in GUARD}
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-i', clip, '-map', '0:%d' % meta['index'], '-c', 'copy', '-f', 'data', '-']
    with sp.Popen(cmd, stdout=sp.PIPE) as p:
        for n in sizes:
            d = p.stdout.read(n)
            k = d.find(bytes.fromhex('e5180004'))
            readout[int.from_bytes(d[k + 4:k + 8], 'big') if k >= 0 else None] += 1
            for t in GUARD:
                k = d.find(bytes.fromhex(t))
                while k >= 0 and k + 4 <= len(d):
                    ln = int.from_bytes(d[k + 2:k + 4], 'big')
                    if 0 < ln <= 8 and k + 4 + ln <= len(d):
                        guard[t][d[k + 4:k + 4 + ln].hex()] += 1
                        break
                    k = d.find(bytes.fromhex(t), k + 1)
        p.stdout.read()
    return dict(readout), {t: dict(c) for t, c in guard.items() if c}


def frames(clip, fmt, start=0, count=None):
    """Yield (Y, Cb, Cr) as uint16 10-bit codes."""
    eight = fmt == 'yuv420p'
    size = W * H * 3 // 2 if eight else W * H * 4
    sel = ['-vf', 'select=gte(n\\,%d)' % start] if start else []
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-i', clip, '-map', '0:v:0', *sel, '-vsync', '0',
           *(['-frames:v', str(count)] if count else []), '-pix_fmt', fmt, '-f', 'rawvideo', '-']
    with sp.Popen(cmd, stdout=sp.PIPE) as p:
        while True:
            raw = p.stdout.read(size)
            if len(raw) < size:
                break
            if eight:
                a = np.frombuffer(raw, 'u1').astype(np.uint16) * 4
                yield a[:W * H].reshape(H, W), a[W * H:W * H * 5 // 4].reshape(H // 2, W // 2), a[W * H * 5 // 4:].reshape(H // 2, W // 2)
            else:
                a = np.frombuffer(raw, '<u2')
                yield a[:W * H].reshape(H, W), a[W * H:W * H * 3 // 2].reshape(H, W // 2), a[W * H * 3 // 2:].reshape(H, W // 2)


class Acc:
    """Per-pixel temporal sums over a run of frames."""
    def __init__(self):
        self.n, self.s, self.q, self.hist, self.c = 0, np.zeros((H, W)), np.zeros((H, W)), np.zeros(1024, np.int64), []
        self.first, self.prev, self.d = None, None, np.zeros((H, W))

    def add(self, y, cb, cr):
        f = y.astype(np.float64)
        self.n += 1
        self.s += f
        self.q += f * f
        if self.prev is not None:
            self.d += np.square(f - self.prev)    # frame-to-frame: insensitive to slow light / position drift
        self.prev = f
        self.hist += np.bincount(y.ravel(), minlength=1024)[:1024]
        self.c.append((cb.mean(), cr.mean(), cb.std(), cr.std()))
        small = f.reshape(H // 8, 8, W // 8, 8).mean(axis=(1, 3))
        if self.first is None:
            self.first, self.shake_sum = small, 0.0
        else:
            self.shake_sum += np.abs(small - self.last).mean()
        self.last = small
        self.drift = np.abs(small - self.first).mean()
        self.shake = self.shake_sum / max(self.n - 1, 1)

    def mean_var(self):
        m = self.s / self.n
        return m, np.maximum(self.q / self.n - m * m, 0) * self.n / (self.n - 1)

    def diff_var(self):
        return self.d / (2 * (self.n - 1))


def segment(means):
    """Dark run at the start (cap on), scene run after the cap comes off."""
    m = np.asarray(means)
    lo, hi = np.percentile(m, 2), np.percentile(m, 98)
    if hi - lo < 20:                                    # one kind only
        return ((10, len(m) - 10), None) if lo < 90 else (None, (50, len(m) - 50))
    bright = np.flatnonzero(m > lo + 0.5 * (hi - lo))
    cut, last = int(bright[0]), int(bright[-1])
    dark = (10, cut - 30) if cut - 40 >= 30 else None
    scene = (cut + 150, last - 50) if last - 50 - (cut + 150) >= 100 else None
    return dark, scene


def analyze(clip):
    clip = str(Path(clip).resolve())
    v = next(s for s in probe(clip, '-show_streams')['streams'] if s['codec_type'] == 'video')
    fmt = v['pix_fmt']
    assert (v['width'], v['height'], v['avg_frame_rate']) == (W, H, '100/1') and fmt in ('yuv420p', 'yuv422p10le'), \
        'not HD 100p 8-bit 4:2:0 or 10-bit 4:2:2: %s' % fmt
    readout, guard = rtmd(clip)
    ro = READOUT.get(max(readout, key=readout.get)) if readout else None
    out = dict(file=Path(clip).name, pix_fmt=fmt, readout_us=readout, preset=PRESET.get((ro, fmt), '?'), rtmd_guard=guard)

    means = [y[::4, ::4].mean() for y, _, _ in frames(clip, fmt)]          # pass 1: per-frame brightness
    dk, sc = segment(means)
    out['frames'] = len(means)
    if dk:
        d0, d1 = dk
        a = Acc()
        for f in frames(clip, fmt, d0, d1 - d0):
            a.add(*f)
        m, var = a.mean_var()
        h = a.hist / a.hist.sum()
        out['dark'] = dict(frames=[d0, d1], black_mean=round(m.mean(), 4), black_median=int(np.searchsorted(h.cumsum(), .5)),
                           temporal_rms=round(float(np.sqrt(var.mean())), 4),
                           fpn_pixel=round(float(m.std()), 4),
                           fpn_row=round(float(m.mean(axis=1).std()), 4), fpn_col=round(float(m.mean(axis=0).std()), 4),
                           cb_cr_mean=[round(float(np.mean([c[0] for c in a.c])), 3), round(float(np.mean([c[1] for c in a.c])), 3)],
                           drift=round(float(a.drift), 4))
    if sc:
        a = Acc()
        for f in frames(clip, fmt, sc[0], sc[1] - sc[0]):
            a.add(*f)
        m, _ = a.mean_var()
        var = a.diff_var()
        black = out.get('dark', {}).get('black_mean', 64.0)
        edges = np.arange(64, 944, 16)
        idx = np.digitize(m.ravel(), edges)
        vv = var.ravel()
        cnt = np.bincount(idx, minlength=len(edges) + 1)
        sig = np.sqrt(np.bincount(idx, vv, minlength=len(edges) + 1) / np.maximum(cnt, 1))
        curve = [[int(edges[i - 1] + 8), round(float(sig[i]), 4), int(cnt[i])] for i in range(1, len(edges)) if cnt[i] >= 2000]
        snr = {}
        for L in LEVELS:
            pts = [(c, s) for c, s, _ in curve if abs(c - L) <= 24]
            if pts:
                s = np.interp(L, [p[0] for p in pts], [p[1] for p in pts])
                snr[L] = dict(noise=round(float(s), 4), snr=round(float((L - black) / s), 2))
        h = a.hist
        shadow = h[64:192]
        out['scene'] = dict(frames=list(sc), drift=round(float(a.drift), 4), shake=round(float(a.shake), 4),
                            y_p01_p99=[int(np.searchsorted(h.cumsum() / h.sum(), q)) for q in (.01, .99)],
                            clipped_pct=round(100 * float(h[940:].sum() / h.sum()), 3),
                            noise_curve=curve, at_level=snr,
                            unused_codes_64_191=int((shadow == 0).sum()))
        if a.shake > 1.0:      # 8x8 block means move more than noise does from one frame to the next
            out['scene']['warning'] = 'camera or scene moved: %.2f codes per frame' % a.shake
    return out


def table(rows):
    by = collections.defaultdict(list)
    for r in rows:
        if 'warning' in r.get('scene', {}):
            r = dict(r, scene={})
        by[r['preset']].append(r)
    keys = [('dark temporal RMS', lambda r: r.get('dark', {}).get('temporal_rms')),
            ('dark pixel FPN', lambda r: r.get('dark', {}).get('fpn_pixel')),
            ('dark column FPN', lambda r: r.get('dark', {}).get('fpn_col')),
            ('black mean', lambda r: r.get('dark', {}).get('black_mean'))]
    for L in LEVELS:
        keys.append(('SNR @Y%d' % L, lambda r, L=L: (r.get('scene', {}).get('at_level', {}).get(L) or {}).get('snr')))
    print('\n%-20s' % 'metric' + ''.join('%14s' % ('%s(n=%d)' % (p, len(by[p]))) for p in 'ABCD') + '%11s%11s%11s' % ('readout', 'encode', 'inter.'))
    for name, f in keys:
        cell = {}
        for p in 'ABCD':
            vals = [f(r) for r in by[p] if f(r) is not None]
            cell[p] = (np.mean(vals), (max(vals) - min(vals)) / 2 if len(vals) > 1 else None) if vals else None
        line = '%-20s' % name
        for p in 'ABCD':
            c = cell[p]
            line += '%14s' % ('-' if c is None else '%.3f' % c[0] + ('' if c[1] is None else '+-%.3f' % c[1]))
        if all(cell[p] for p in 'ABCD'):
            a, b, c, d = (cell[p][0] for p in 'ABCD')
            line += '%+11.3f%+11.3f%+11.3f' % ((c + d - a - b) / 2, (b + d - a - c) / 2, (a + d - b - c) / 2)
        print(line)
    print('\nreadout = HQ minus stock, encode = 10-bit minus 8-bit (each averaged over the other factor). '
          '+- = half the spread between repeats; a difference inside it is not a result.')
    g = {json.dumps({t: sorted(c) for t, c in r['rtmd_guard'].items()}, sort_keys=True) for r in rows}
    if len(g) > 1:
        print('WARNING: exposure RTMD tags differ between clips (ISO / shutter / iris changed?):')
        for r in rows:
            print('  ', r['file'], {t: sorted(c) for t, c in r['rtmd_guard'].items()})
    moved = [r['file'] for r in rows if 'warning' in r.get('scene', {})]
    if moved:
        print('Scene part left out of the table (camera or light moved):', ' '.join(moved))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    rows = []
    import glob
    for c in sorted(f for x in sys.argv[1:] for f in (glob.glob(x) or [x])):
        r = analyze(c)
        rows.append(r)
        print(json.dumps(r), flush=True)
    table(rows)
