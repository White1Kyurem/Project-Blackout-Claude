"""Fast procedural noise primitives (numpy, separable cubic interpolation)."""
import numpy as np
from scipy import ndimage as ndi

F = np.float32


def _interp_matrix(n, cell, gn, offset):
    """Dense (n x gn) Catmull-Rom interpolation matrix mapping grid -> pixels."""
    t = np.arange(n, dtype=np.float64) / cell + offset
    i0 = np.floor(t).astype(int)
    f = t - i0
    f2, f3 = f * f, f * f * f
    w = [(-f3 + 2 * f2 - f) * 0.5,
         (3 * f3 - 5 * f2 + 2) * 0.5,
         (-3 * f3 + 4 * f2 + f) * 0.5,
         (f3 - f2) * 0.5]
    M = np.zeros((n, gn), dtype=np.float32)
    rows = np.arange(n)
    for k in range(4):
        idx = np.clip(i0 - 1 + k, 0, gn - 1)
        np.add.at(M, (rows, idx), w[k])
    return M


def vnoise(h, w, cy, cx, rng):
    """Smooth value noise, features of cy x cx pixels, approx zero-mean unit-std."""
    cy = max(cy, 0.75)
    cx = max(cx, 0.75)
    gh = int(np.ceil(h / cy)) + 5
    gw = int(np.ceil(w / cx)) + 5
    g = rng.standard_normal((gh, gw)).astype(F)
    My = _interp_matrix(h, cy, gh, 1.5 + rng.random())
    Mx = _interp_matrix(w, cx, gw, 1.5 + rng.random())
    out = My @ g @ Mx.T
    return (out / 0.62).astype(F)


def fbm(h, w, feat, rng, octaves=5, gain=0.5, lac=2.0, aniso=1.0, min_feat=0.8):
    """Fractal noise. feat = largest feature size in px. aniso>1 stretches along x."""
    out = np.zeros((h, w), F)
    amp, tot = 1.0, 0.0
    f = float(feat)
    for _ in range(octaves):
        if f < min_feat:
            break
        out += amp * vnoise(h, w, f, f * aniso, rng)
        tot += amp * amp
        amp *= gain
        f /= lac
    return out / np.sqrt(max(tot, 1e-6))


def ridged(h, w, feat, rng, octaves=4, aniso=1.0):
    n = fbm(h, w, feat, rng, octaves, aniso=aniso)
    return 1.0 - np.abs(n)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def blur(a, s):
    if s <= 0:
        return a
    if a.ndim == 3:
        return np.stack([ndi.gaussian_filter(a[..., i], s) for i in range(a.shape[2])], -1)
    return ndi.gaussian_filter(a, s)


def voronoi(h, w, cell, rng, jitter=1.0):
    """Returns (F1 distance, F2 distance, cell id random value [0,1)) in px units."""
    gh = int(np.ceil(h / cell)) + 2
    gw = int(np.ceil(w / cell)) + 2
    px = rng.random((gh, gw)).astype(F) * jitter + (1 - jitter) * 0.5
    py = rng.random((gh, gw)).astype(F) * jitter + (1 - jitter) * 0.5
    cid = rng.random((gh, gw)).astype(F)
    yy, xx = np.mgrid[0:h, 0:w].astype(F)
    gx = xx / cell
    gy = yy / cell
    ix = np.floor(gx).astype(int)
    iy = np.floor(gy).astype(int)
    f1 = np.full((h, w), 1e9, F)
    f2 = np.full((h, w), 1e9, F)
    idv = np.zeros((h, w), F)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx_ = np.clip(ix + dx, 0, gw - 1)
            cy_ = np.clip(iy + dy, 0, gh - 1)
            fx = (ix + dx) + px[cy_, cx_]
            fy = (iy + dy) + py[cy_, cx_]
            d = np.sqrt((gx - fx) ** 2 + (gy - fy) ** 2) * cell
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            idv = np.where(closer, cid[cy_, cx_], idv)
            f1 = np.where(closer, d, f1)
    return f1, f2, idv


def norm01(a):
    lo, hi = np.percentile(a, 1), np.percentile(a, 99)
    return np.clip((a - lo) / max(hi - lo, 1e-6), 0, 1)


def warp(img, dx, dy):
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(F)
    coords = [np.clip(yy + dy, 0, h - 1), np.clip(xx + dx, 0, w - 1)]
    if img.ndim == 2:
        return ndi.map_coordinates(img, coords, order=1, mode='nearest')
    return np.stack([ndi.map_coordinates(img[..., c], coords, order=1, mode='nearest')
                     for c in range(img.shape[2])], -1)


def col(*rgb):
    """sRGB 0-255 -> float array"""
    return np.array(rgb, F) / 255.0


def mix_col(base, c, t):
    """blend color c (3,) or (h,w,3) into base (h,w,3) with mask t (h,w)"""
    return base + (np.asarray(c, F) - base) * t[..., None]


def lines_mask(h, w, segs, width_px, blur_px=0.6, supersample=2):
    """Rasterize polylines (list of list of (x,y)) into mask using PIL."""
    from PIL import Image, ImageDraw
    s = supersample
    im = Image.new('L', (w * s, h * s), 0)
    dr = ImageDraw.Draw(im)
    for seg in segs:
        pts = [(x * s, y * s) for x, y in seg]
        if isinstance(width_px, (list, tuple)):
            # variable width per segment piece
            for i in range(len(pts) - 1):
                dr.line([pts[i], pts[i + 1]], fill=255, width=max(1, int(width_px[i] * s)))
        else:
            dr.line(pts, fill=255, width=max(1, int(round(width_px * s))), joint='curve')
    im = im.resize((w, h), Image.LANCZOS)
    m = np.asarray(im, F) / 255.0
    return blur(m, blur_px) if blur_px > 0 else m
