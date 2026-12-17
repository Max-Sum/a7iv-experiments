"""Gray-chart measurements on HD100 clips (C0812 A, C0813 B, C0814 D, C0815 C).

Strips are located once in the reference clip (pixel boxes below), every other clip is
aligned to it by phase correlation of the temporal-mean frames. Per step:
  mean   temporal mean, 10-bit codes (8-bit x4)
  tn     per-pixel temporal noise from frame differences
  d'     |mean step - neighbour| / tn  (can one frame, one pixel tell the two steps apart?)
  d'8    same, for an 8x8-pixel average (what you see at normal viewing size)
"""
import json
import sys
import numpy as np

STRIPS = {  # name: (x_first_edge, step_width, n_steps, y0, y1, labels)
    'wedge': (662.0, 29.86, 21, 195, 245, [f'{5*i}%' for i in range(21)]),
    'shadow': (1005.0, 26.2, 11, 400, 438, [f'{90+i}%' for i in range(11)]),
    'high': (666.0, 30.1, 10, 395, 432, [f'{1+i}%' for i in range(10)]),
}
MARGIN = 6


def shift(ref, img):
    a, b = ref - ref.mean(), img - img.mean()
    r = np.fft.ifft2(np.fft.fft2(a) * np.conj(np.fft.fft2(b)))
    dy, dx = np.unravel_index(np.argmax(np.abs(r)), r.shape)
    h, w = ref.shape
    return (dy - h if dy > h // 2 else dy), (dx - w if dx > w // 2 else dx)


def measure(z, off):
    dy, dx = off
    m, dv, fr = z['mean'], z['dvar'], z['frames'].astype(float)
    out = {}
    for name, (x0, w, n, y0, y1, lab) in STRIPS.items():
        steps = []
        for k in range(n):
            xa, xb = int(round(x0 + k * w)) + MARGIN - dx, int(round(x0 + (k + 1) * w)) - MARGIN - dx
            ya, yb = y0 - dy, y1 - dy
            mean = m[ya:yb, xa:xb].mean()
            tn = np.sqrt(dv[ya:yb, xa:xb].mean())
            # temporal noise of 8x8 block averages, from frame differences of the first frames
            blk = [f[ya:yb, xa:xb][: (yb - ya) // 8 * 8, : (xb - xa) // 8 * 8] for f in fr]
            blk = [b.reshape(b.shape[0] // 8, 8, b.shape[1] // 8, 8).mean(axis=(1, 3)) for b in blk]
            tn8 = np.sqrt(np.mean([np.mean((blk[i + 1] - blk[i]) ** 2) / 2 for i in range(len(blk) - 1)]))
            steps.append(dict(label=lab[k], mean=round(float(mean), 2), tn=round(float(tn), 3), tn8=round(float(tn8), 3)))
        for k in range(n - 1):
            d = abs(steps[k + 1]['mean'] - steps[k]['mean'])
            steps[k]['delta_next'] = round(d, 2)
            steps[k]['dprime'] = round(d / max(steps[k]['tn'], steps[k + 1]['tn']), 2)
            steps[k]['dprime8'] = round(d / max(steps[k]['tn8'], steps[k + 1]['tn8']), 2)
        out[name] = steps
    return out


if __name__ == '__main__':
    files = sys.argv[1:]
    ref = np.load(files[0])
    res = {}
    for f in files:
        z = np.load(f)
        off = shift(ref['mean'], z['mean'])
        res[f] = dict(fmt=str(z['fmt']), frames=int(z['n']), offset=[int(v) for v in off], strips=measure(z, off))
        print(f, res[f]['fmt'], 'offset', off, file=sys.stderr)
    json.dump(res, open('chart_results.json', 'w'), indent=1)
