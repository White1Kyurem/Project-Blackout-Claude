"""Wood materials: sawn boards, edges, end grain, weathered timber, pallet wood."""
import numpy as np
from noise import *
from mat_common import *

TONES = {
    'fresh':  dict(ew=(230, 206, 164), lw=(204, 163, 110), knot=(132, 78, 40)),
    'aged':   dict(ew=(214, 186, 140), lw=(178, 136, 90), knot=(118, 72, 38)),
    'pine':   dict(ew=(226, 192, 140), lw=(188, 130, 76), knot=(128, 68, 32)),
    'grey':   dict(ew=(158, 151, 140), lw=(118, 110, 100), knot=(78, 66, 56)),
    'pallet': dict(ew=(214, 190, 150), lw=(182, 146, 102), knot=(120, 78, 44)),
    'dark':   dict(ew=(150, 120, 86), lw=(112, 84, 56), knot=(70, 44, 26)),
}


def _rings(h, w, ppm, rng, ring_m, yc, depth, taper, knots, ss=2, quarter=False):
    H, W = h * ss, w * ss
    pm = ppm * ss
    Y = ((np.arange(H, dtype=F) + 0.5) / pm)[:, None]
    X = ((np.arange(W, dtype=F) + 0.5) / pm)[None, :]
    Y = np.repeat(Y, W, 1)
    X = np.repeat(X, H, 0)
    # wavy grain: large scale warp
    wx = vnoise(H, W, 0.25 * pm, 0.9 * pm, rng) * 0.004 + vnoise(H, W, 0.05 * pm, 0.2 * pm, rng) * 0.0012
    if quarter:
        r = Y * 0.92 + depth + taper * X + wx
    else:
        r = np.sqrt((Y - yc) ** 2 + depth ** 2) + taper * X + wx
    kmask = np.zeros((H, W), F)
    kring = np.zeros((H, W), F)
    for (kx, ky, krx, kry, strength) in knots:
        dn = np.sqrt(((X - kx) / krx) ** 2 + ((Y - ky) / kry) ** 2)
        # grain flows around the knot
        r += strength * 0.012 * np.exp(-(dn / 2.6) ** 2)
        kmask = np.maximum(kmask, smoothstep(1.05, 0.85, dn))
        kring = np.maximum(kring, (0.5 + 0.5 * np.cos(dn * krx / 0.0012 * 2 * np.pi)) * smoothstep(1.0, 0.6, dn))
    irregular = vnoise(H, W, 0.3 * pm, 1.5 * pm, rng) * 0.35
    phase = r / ring_m + irregular
    f = phase - np.floor(phase)
    lw = smoothstep(0.5, 0.82, f) * (1 - smoothstep(0.93, 1.0, f))
    # anti-aliasing: fade ring contrast where rings get finer than ~3px
    gy, gx = np.gradient(phase)
    g = np.sqrt(gx * gx + gy * gy)
    fade = np.clip(1.0 - (g - 0.25) / 0.3, 0, 1)
    lw = lw * fade + 0.33 * (1 - fade)
    def down(a):
        return a.reshape(h, ss, w, ss).mean(axis=(1, 3))
    return down(lw), down(kmask), down(kring)


def _knots(h, w, ppm, rng, rate=0.6, quarter=False):
    L = w / ppm
    Wd = h / ppm
    n = rng.poisson(rate * L * max(Wd, 0.05) / 0.2)
    ks = []
    for _ in range(n):
        kr = rng.uniform(0.005, 0.017)
        asp = rng.uniform(1.2, 2.6) if not quarter else rng.uniform(2.5, 5)
        ks.append((rng.uniform(0, L), rng.uniform(-0.01, Wd + 0.01), kr * asp, kr, rng.uniform(0.6, 1.4)))
    return ks


def wood(h, w, ppm, rng, p):
    """Board surface, grain along x. p: tone, weather(0-1), kind ('face'|'edge'), sawn (rough sawn marks)."""
    tone = TONES[p.get('tone', 'aged')]
    weather = p.get('weather', 0.2)
    kind = p.get('kind', 'face')
    quarter = kind == 'edge'
    ring_m = p.get('ring_m', rng.uniform(0.0045, 0.009))
    Wd = h / ppm
    yc = rng.uniform(0.1 * Wd, 0.9 * Wd) if rng.random() < 0.7 else rng.uniform(-0.2, Wd + 0.2)
    depth = rng.uniform(0.01, 0.09)
    taper = rng.uniform(-0.012, 0.012)
    knots = _knots(h, w, ppm, rng, p.get('knots', 0.7), quarter)
    lw, km, kr = _rings(h, w, ppm, rng, ring_m, yc, depth, taper, knots, quarter=quarter)

    ew = col(*tone['ew'])
    lwc = col(*tone['lw'])
    # per-board colour shift
    shift = 1.0 + rng.normal(0, 0.05)
    hue = rng.normal(0, 0.03)
    ew = ew * shift * np.array([1 + hue, 1, 1 - hue], F)
    lwc = lwc * shift * np.array([1 + hue, 1, 1 - hue], F)

    fib = aniso(h, w, max(0.0007 * ppm, 0.75), 0.06 * ppm, rng, 3)
    blotch = fbm(h, w, 0.18 * ppm, rng, 5, aniso=3.0)
    c = ew[None, None, :] + (lwc - ew)[None, None, :] * lw[..., None]
    gl = aniso(h, w, max(0.0012 * ppm, 0.75), 0.25 * ppm, rng, 2)
    c = tint(c, 1 + 0.045 * fib + 0.04 * blotch - 0.05 * smoothstep(0.6, 1.4, gl))
    # knots
    kc = col(*tone['knot'])
    c = mix_col(c, kc * (0.85 + 0.25 * kr[..., None]), km * 0.92)
    # dark knot rim
    rim = np.clip(km * (1 - km) * 4, 0, 1)
    c = mix_col(c, kc * 0.55, rim * 0.6)

    hgt = 0.00012 * fib + 0.00025 * lw
    if p.get('sawn', True):
        # circular-saw arcs
        Rm = rng.uniform(0.25, 0.4)
        sp = rng.uniform(0.004, 0.009)
        yy = (np.arange(h, dtype=F) / ppm)[:, None]
        xx = (np.arange(w, dtype=F) / ppm)[None, :]
        yc2 = rng.uniform(-0.1, Wd + 0.1)
        arc = xx + (yy - yc2) ** 2 / (2 * Rm)
        saw = np.sin(arc / sp * 2 * np.pi)
        amp = 0.5 + 0.5 * vnoise(h, w, 0.05 * ppm, 0.3 * ppm, rng)
        amp = np.clip(amp, 0, 1) ** 2
        hgt = hgt + 0.00008 * saw * amp
        c = tint(c, 1 + 0.01 * saw * amp)
        fuzz = fbm(h, w, 3, rng, 2)
        hgt = hgt + 0.00008 * fuzz
    # blue sap stain (fresh lumber)
    if p.get('stain', 0.0) > 0:
        st = smoothstep(0.55, 0.85, fbm(h, w, 0.12 * ppm, rng, 5, aniso=4) * 0.5 + 0.5) * p['stain']
        c = mix_col(c, col(120, 125, 125), st * 0.45)
    # weathering: greying, raised latewood, checks
    if weather > 0:
        grey = lum(c)[..., None] * np.array([0.98, 0.97, 0.95], F) * 0.82
        wmask = np.clip(weather * (0.75 + 0.35 * fbm(h, w, 0.3 * ppm, rng, 4, aniso=2)), 0, 1)
        c = c + (grey - c) * wmask[..., None]
        hgt = hgt + 0.0006 * weather * lw - 0.00025 * weather * (1 - lw)
        # checks (cracks along grain)
        n_ck = rng.poisson(weather * 3 * (w / ppm) * max(Wd, 0.05) / 0.15)
        segs = []
        for _ in range(min(n_ck, 40)):
            x0 = rng.uniform(-0.1, w / ppm) * ppm
            L = rng.uniform(0.05, 0.6) * ppm
            y0 = rng.uniform(0, h)
            pts = []
            for t in np.linspace(0, 1, 8):
                pts.append((x0 + L * t, y0 + rng.normal(0, 0.6) + np.sin(t * 3) * 1.2))
            segs.append(pts)
        if segs:
            ck = lines_mask(h, w, segs, max(0.7, 0.0012 * ppm), blur_px=0.5)
            c = mix_col(c, col(40, 34, 28), ck * 0.85)
            hgt = hgt - 0.0015 * ck
    # dirt
    dn = fbm(h, w, 0.12 * ppm, rng, 6, aniso=4.0) * 0.5 + 0.5
    d = smoothstep(1 - p.get('dirt', 0.25), 1.25 - p.get('dirt', 0.25), dn)
    c = mix_col(c, c * np.array([0.78, 0.75, 0.7], F), d * 0.45)
    # moisture / splash zone near ground
    z = world_z(h, w, p)
    if p.get('up') is not None:
        wet = smoothstep(0.45, 0.02, z) * (0.6 + 0.4 * fbm(h, w, 0.05 * ppm, rng, 4))
        c = mix_col(c, c * np.array([0.55, 0.53, 0.48], F), np.clip(wet, 0, 1) * 0.7)
        # run-off streaks on vertical faces
        if weather > 0.3:
            dm = drip_mask(h, w, p['up'], ppm, rng, 0.3 * weather, 0.6, 0.015)
            c = mix_col(c, c * 0.8, dm * 0.35 * weather)
    # pencil/crayon mark on a few boards
    if p.get('marks', False) and rng.random() < 0.35 and w > 80:
        x0 = rng.uniform(0.1, 0.9) * w
        y0 = rng.uniform(0.25, 0.75) * h
        s = min(h * 0.35, 0.05 * ppm)
        segs = [[(x0 - s, y0 - s), (x0 + s, y0 + s)], [(x0 - s, y0 + s), (x0 + s, y0 - s)]]
        cm = lines_mask(h, w, segs, max(1.0, 0.004 * ppm), 0.5) * (0.7 + 0.3 * fbm(h, w, 3, rng, 2))
        cc = col(30, 60, 150) if rng.random() < 0.5 else col(170, 40, 30)
        c = mix_col(c, cc, np.clip(cm, 0, 1) * 0.7)

    rough = 0.78 + 0.08 * fib - 0.12 * km + 0.1 * weather + 0.05 * d
    return out(c, hgt, rough)


def endgrain(h, w, ppm, rng, p):
    tone = TONES[p.get('tone', 'aged')]
    ss = 2
    H, W = h * ss, w * ss
    pm = ppm * ss
    Y = ((np.arange(H, dtype=F) + 0.5) / pm)[:, None]
    X = ((np.arange(W, dtype=F) + 0.5) / pm)[None, :]
    Wm, Hm = w / ppm, h / ppm
    ang = rng.uniform(0, 2 * np.pi)
    dist = rng.uniform(0.0, 0.25) if not p.get('centered') else 0.0
    px = Wm / 2 + np.cos(ang) * (dist + Wm / 2 * (0 if p.get('centered') else 1))
    py = Hm / 2 + np.sin(ang) * (dist + Hm / 2 * (0 if p.get('centered') else 1))
    r = np.sqrt((X - px) ** 2 + (Y - py) ** 2)
    r = r + vnoise(H, W, 0.03 * pm, 0.03 * pm, rng) * 0.0012
    ring_m = rng.uniform(0.0045, 0.008)
    ph = r / ring_m
    f = ph - np.floor(ph)
    lw = smoothstep(0.55, 0.85, f) * (1 - smoothstep(0.93, 1.0, f))
    gy, gx = np.gradient(ph)
    g = np.sqrt(gx * gx + gy * gy)
    fade = np.clip(1.0 - (g - 0.25) / 0.3, 0, 1)
    lw = lw * fade + 0.33 * (1 - fade)
    lw = lw.reshape(h, ss, w, ss).mean(axis=(1, 3))
    ew = col(*tone['ew']) * 0.86
    lwc = col(*tone['lw']) * 0.78
    c = ew[None, None, :] + (lwc - ew)[None, None, :] * lw[..., None]
    n = fbm(h, w, 0.02 * ppm, rng, 4)
    c = tint(c, 1 + 0.06 * n)
    # radial checks
    segs = []
    cx, cy = px * ppm, py * ppm
    for _ in range(rng.integers(1, 4)):
        a = rng.uniform(0, 2 * np.pi)
        r0 = rng.uniform(0.0, 0.03) * ppm
        r1 = r0 + rng.uniform(0.02, 0.12) * ppm
        segs.append([(cx + np.cos(a) * r0, cy + np.sin(a) * r0), (cx + np.cos(a) * r1, cy + np.sin(a) * r1)])
    ck = lines_mask(h, w, segs, max(0.8, 0.0015 * ppm), 0.5)
    c = mix_col(c, col(35, 28, 22), ck * 0.8)
    # saw marks
    sp = rng.uniform(0.003, 0.007)
    a = rng.uniform(0, np.pi)
    yy, xx = np.mgrid[0:h, 0:w].astype(F) / ppm
    saw = np.sin((xx * np.cos(a) + yy * np.sin(a)) / sp * 2 * np.pi)
    c = tint(c, 1 + 0.04 * saw)
    d = grime(h, w, ppm, rng, 0.05, 0.25 + 0.3 * p.get('weather', 0.2), 0.5)
    c = mix_col(c, c * 0.75, d * 0.4)
    if p.get('weather', 0) > 0.4:
        c = c + (lum(c)[..., None] * 0.85 - c) * 0.6
    hgt = 0.0003 * saw + 0.0002 * n - 0.002 * ck + 0.0002 * lw
    rough = 0.88 + 0.05 * n
    return out(c, hgt, rough)


def timber(h, w, ppm, rng, p):
    """Weathered structural timber (posts, beams, cladding)."""
    q = dict(p)
    q.setdefault('tone', 'grey')
    q.setdefault('weather', 0.75)
    q.setdefault('knots', 0.5)
    q.setdefault('dirt', 0.35)
    q['sawn'] = p.get('sawn', True)
    r = wood(h, w, ppm, rng, q)
    # lichen / algae spots
    if p.get('lichen', 0.3) > 0:
        z = world_z(h, w, p)
        sp = speckle(h, w, ppm, rng, 0.006, 0.02 * p.get('lichen', 0.3))
        c = r['col']
        c = mix_col(c, col(170, 172, 140), sp * 0.6)
        if p.get('up') is not None:
            alg = smoothstep(0.35, 0.0, z) * np.clip(aniso(h, w, 0.01 * ppm, 0.08 * ppm, rng, 4) * 0.4 + 0.3, 0, 1)
            c = mix_col(c, col(92, 98, 66), alg * 0.3)
        r['col'] = c
    # nail heads with rust bleeding
    if p.get('nails') and p.get('up') is not None:
        c = r['col']
        hgt = r['hgt']
        for (nx, ny) in p['nails']:
            X, Y = nx * ppm, ny * ppm
            yy, xx = np.mgrid[0:h, 0:w].astype(F)
            dd = np.sqrt((xx - X) ** 2 + (yy - Y) ** 2)
            head = smoothstep(0.006 * ppm, 0.004 * ppm, dd)
            halo = smoothstep(0.02 * ppm, 0.004 * ppm, dd)
            c = mix_col(c, col(60, 40, 30), halo * 0.45)
            c = mix_col(c, col(70, 52, 40), head)
            hgt = hgt + 0.0006 * head
        r['col'], r['hgt'] = c, hgt
    return r


def pallet(h, w, ppm, rng, p):
    q = dict(p)
    q.setdefault('tone', 'pallet')
    q.setdefault('weather', rng.uniform(0.15, 0.55))
    q.setdefault('knots', 0.9)
    q.setdefault('dirt', 0.4)
    q['sawn'] = True
    r = wood(h, w, ppm, rng, q)
    c, hgt = r['col'], r['hgt']
    # nails (pairs/triples across the board at block positions)
    if p.get('nails', True) and w > h:
        yy, xx = np.mgrid[0:h, 0:w].astype(F)
        L = w / ppm
        for xs in p.get('nail_x', [0.05, L / 2, L - 0.05]):
            for k in range(3):
                ny = (k + 1) / 4 * h
                nx = xs * ppm + rng.normal(0, 0.004 * ppm)
                dd = np.sqrt((xx - nx) ** 2 + (yy - ny) ** 2)
                head = smoothstep(0.0055 * ppm, 0.0035 * ppm, dd)
                halo = smoothstep(0.014 * ppm, 0.004 * ppm, dd)
                c = mix_col(c, col(70, 50, 36), halo * 0.35)
                c = mix_col(c, col(88, 84, 80), head)
                hgt = hgt + 0.0004 * head
    # tyre/forklift scuffs, black marks
    sc = scratches(h, w, ppm, rng, 15, (0.03, 0.2), max(1, 0.004 * ppm), angle=0, spread=0.2)
    c = mix_col(c, col(50, 45, 40), sc * 0.35)
    r['col'], r['hgt'] = c, hgt
    return r


def sleeper(h, w, ppm, rng, p):
    """Old creosote-treated railway sleeper: dark brown-black, deep checks, tar spots."""
    q = dict(p)
    q['tone'] = 'dark'
    q.setdefault('weather', 0.9)
    q.setdefault('knots', 0.4)
    q.setdefault('dirt', 0.4)
    q['lichen'] = 0.0
    r = timber(h, w, ppm, rng, q)
    c = r['col'] * np.array([0.6, 0.53, 0.47], F)
    tn = aniso(h, w, 0.015 * ppm, 0.35 * ppm, rng, 4) * 0.6 + 0.4 * fbm(h, w, 0.12 * ppm, rng, 5, aniso=3)
    tar = np.clip(tn * 0.35 + 0.35, 0, 1) ** 1.5
    c = mix_col(c, col(30, 25, 20), tar * 0.75)
    gn = aniso(h, w, 0.03 * ppm, 0.5 * ppm, rng, 4)
    grey = np.clip(gn * 0.3 + 0.25, 0, 1)
    c = mix_col(c, col(96, 92, 86), grey * 0.3)
    r['col'] = c
    r['rough'] = np.clip(r['rough'] - 0.35 * tar, 0.3, 1)
    r['hgt'] = r['hgt'] * 1.4
    return r
