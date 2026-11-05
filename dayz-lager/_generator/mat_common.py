import numpy as np
from noise import *


def out(colr, hgt, rough, metal=None):
    h, w = hgt.shape
    if metal is None:
        metal = np.zeros((h, w), F)
    return dict(col=np.clip(colr, 0, 1).astype(F), hgt=hgt.astype(F),
                rough=np.clip(rough, 0.02, 1).astype(F), metal=np.clip(metal, 0, 1).astype(F))


def up_t(h, w, up):
    """0 at the world-bottom edge, 1 at the world-top edge of the rect."""
    if up == 'N':
        return np.repeat(np.linspace(1, 0, h, dtype=F)[:, None], w, 1)
    if up == 'S':
        return np.repeat(np.linspace(0, 1, h, dtype=F)[:, None], w, 1)
    if up == 'E':
        return np.repeat(np.linspace(0, 1, w, dtype=F)[None, :], h, 0)
    if up == 'W':
        return np.repeat(np.linspace(1, 0, w, dtype=F)[None, :], h, 0)
    return None


def world_z(h, w, p):
    t = up_t(h, w, p.get('up'))
    z0, z1 = p.get('z0', 0.0), p.get('z1', 0.0)
    if t is None:
        return np.full((h, w), (z0 + z1) * 0.5, F)
    return (z0 + t * (z1 - z0)).astype(F)


def aniso(h, w, cy, cx, rng, octaves=3, gain=0.55):
    o = np.zeros((h, w), F)
    a, tot = 1.0, 0.0
    for i in range(octaves):
        o += a * vnoise(h, w, max(cy, 0.75), max(cx, 0.75), rng)
        tot += a * a
        a *= gain
        cy /= 2
        cx /= 2
    return o / np.sqrt(tot)


def streak_noise(h, w, up, ppm, rng, length_m=0.6, width_m=0.012, octaves=3):
    """Noise elongated along the world-vertical axis (for drips/run-off)."""
    L, Wd = length_m * ppm, width_m * ppm
    if up in ('N', 'S'):
        return aniso(h, w, L, Wd, rng, octaves)
    if up in ('E', 'W'):
        return aniso(h, w, Wd, L, rng, octaves)
    return fbm(h, w, Wd * 4, rng, octaves)


def drip_mask(h, w, up, ppm, rng, density=0.5, length_m=0.5, width_m=0.01, start=None):
    """Run-off streaks that start at `start` mask (or top edge) and fade downwards."""
    s = streak_noise(h, w, up, ppm, rng, length_m, width_m)
    s = smoothstep(1.0 - density, 1.0 + 0.6 * (1 - density), s * 0.5 + 0.5)
    t = up_t(h, w, up)
    if t is not None:
        s *= (0.35 + 0.65 * t)  # stronger near the top where water starts
    return s


def speckle(h, w, ppm, rng, size_m=0.002, density=0.05):
    """Small dots (aggregate, dirt specks)."""
    n = vnoise(h, w, max(size_m * ppm, 0.8), max(size_m * ppm, 0.8), rng)
    thr = np.quantile(n, 1 - density)
    return smoothstep(thr, thr + 0.35, n)


def grime(h, w, ppm, rng, feat_m=0.25, cover=0.4, sharp=0.25):
    """Soft dirt mask: large soft gradients modulated by fine breakup."""
    n = fbm(h, w, feat_m * ppm, rng, 7, gain=0.6) * 0.5 + 0.5
    fine = fbm(h, w, feat_m * 0.08 * ppm, rng, 3) * 0.5 + 0.5
    n = n * 0.85 + fine * 0.15
    soft = max(sharp, 0.45)
    return smoothstep(1 - cover - soft * 0.5, 1 - cover + soft * 0.5, n) * 0.8


def scratches(h, w, ppm, rng, count_per_m2=40, len_m=(0.02, 0.15), width_px=1.0, angle=None, spread=0.6):
    area = (h / ppm) * (w / ppm)
    n = max(1, int(rng.poisson(count_per_m2 * area)))
    n = min(n, 4000)
    segs = []
    base_a = rng.uniform(0, np.pi) if angle is None else angle
    for _ in range(n):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        L = rng.uniform(*len_m) * ppm
        a = base_a + rng.normal(0, spread)
        k = rng.normal(0, 0.15)
        pts = []
        for t in np.linspace(0, 1, 5):
            aa = a + k * t
            pts.append((x + np.cos(aa) * L * t, y + np.sin(aa) * L * t))
        segs.append(pts)
    return lines_mask(h, w, segs, width_px, blur_px=0.4)


def tint(rgb, amt):
    """amt (h,w) brightness multiplier around 1."""
    return rgb * amt[..., None]


def lum(c):
    return c[..., 0] * 0.3 + c[..., 1] * 0.59 + c[..., 2] * 0.11


def saturate(c, s):
    l = lum(c)[..., None]
    return l + (c - l) * s
