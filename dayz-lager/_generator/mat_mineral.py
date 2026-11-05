"""Mineral materials: cast concrete, concrete block masonry, fibre-cement sheet, cement powder."""
import numpy as np
from noise import *
from mat_common import *


def concrete(h, w, ppm, rng, p):
    base = col(*p.get('base', (152, 150, 144)))
    m1 = fbm(h, w, 0.6 * ppm, rng, 7)
    m2 = fbm(h, w, 0.05 * ppm, rng, 4)
    c = base[None, None] * (1 + 0.035 * m1 + 0.03 * m2)[..., None]
    # aggregate specks light & dark
    a1 = speckle(h, w, ppm, rng, 0.003, 0.06)
    a2 = speckle(h, w, ppm, rng, 0.002, 0.05)
    c = mix_col(c, base * 1.2, a1 * 0.5)
    c = mix_col(c, base * 0.7, a2 * 0.45)
    # pores (bug holes)
    f1, f2, cid = voronoi(h, w, max(0.03 * ppm, 4), rng)
    pr = (cid < 0.12) * smoothstep(0.003 * ppm + 0.6, 0.0, f1)
    c = mix_col(c, base * 0.45, pr * 0.8)
    hgt = 0.0003 * m2 - 0.0015 * pr + 0.0001 * fbm(h, w, 2, rng, 2)
    # stains
    st = grime(h, w, ppm, rng, 0.5, p.get('stain', 0.35), 0.5)
    c = mix_col(c, base * np.array([0.8, 0.79, 0.76], F), st * 0.4)
    # cracks
    segs = []
    n_cr = rng.poisson(p.get('cracks', 0.6) * (w / ppm) * (h / ppm))
    for _ in range(min(n_cr, 20)):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        a = rng.uniform(0, 2 * np.pi)
        pts = [(x, y)]
        L = rng.uniform(0.1, 0.8) * ppm
        stepn = 14
        for i in range(stepn):
            a += rng.normal(0, 0.45)
            x += np.cos(a) * L / stepn
            y += np.sin(a) * L / stepn
            pts.append((x, y))
        segs.append(pts)
    if segs:
        cr = lines_mask(h, w, segs, max(0.7, 0.0012 * ppm), 0.4)
        c = mix_col(c, col(55, 54, 52), cr * 0.75)
        hgt = hgt - 0.001 * cr
    z = world_z(h, w, p)
    up = p.get('up')
    if up is not None:
        dm = drip_mask(h, w, up, ppm, rng, 0.25, 0.6, 0.02)
        c = mix_col(c, c * 0.75, dm * 0.35)
        moss = smoothstep(0.2, 0.0, z) * np.clip(fbm(h, w, 0.03 * ppm, rng, 5) * 0.5 + 0.3, 0, 1)
        c = mix_col(c, col(84, 90, 62), moss * 0.35)
    rough = 0.9 + 0.05 * m2
    return out(c, hgt, rough)


def blockwall(h, w, ppm, rng, p):
    """Hollow concrete block masonry, 390x190 blocks with 10 mm joints, running bond.
    Rect origin = world position given by p['u0'], p['v0'] (metres) so courses line up across faces."""
    bw, bh, j = 0.40, 0.20, 0.010
    u0, v0 = p.get('u0', 0.0), p.get('v0', 0.0)
    yy, xx = np.mgrid[0:h, 0:w].astype(F)
    U = xx / ppm + u0
    V = (h - 1 - yy) / ppm + v0  # v up
    row = np.floor(V / bh)
    off = (row % 2) * bw / 2
    col_i = np.floor((U + off) / bw)
    fu = (U + off) - col_i * bw
    fv = V - row * bh
    du = np.minimum(fu, bw - fu)
    dv = np.minimum(fv, bh - fv)
    dj = np.minimum(du, dv)
    joint = smoothstep(j * 0.5 + 0.6 / ppm, j * 0.5 - 0.6 / ppm, dj)
    bevel = smoothstep(j * 0.5, j * 0.5 + 0.006, dj)
    # per-block random values
    bid = (row * 7919 + col_i * 104729) % 1000003
    rb = ((np.sin(bid * 12.9898) * 43758.5453) % 1.0).astype(F)
    base = col(*p.get('base', (150, 148, 142)))
    m1 = fbm(h, w, 0.5 * ppm, rng, 6)
    c = base[None, None] * (1 + 0.08 * (rb - 0.5) + 0.025 * m1)[..., None]
    # porous surface
    pore = speckle(h, w, ppm, rng, 0.0025, 0.12)
    agg = speckle(h, w, ppm, rng, 0.003, 0.08)
    c = mix_col(c, base * 0.66, pore * 0.45)
    c = mix_col(c, base * 1.18, agg * 0.4)
    mort = col(*p.get('mortar', (168, 164, 154)))
    mc = mort[None, None] * (1 + 0.05 * fbm(h, w, 0.02 * ppm, rng, 3))[..., None]
    c = c * (1 - joint[..., None]) + mc * joint[..., None]
    jao = smoothstep(j * 0.5 + 0.004, j * 0.5 - 0.001, dj)
    c = c * (1 - 0.28 * jao)[..., None]
    # chipped block corners
    chip = smoothstep(0.75, 0.9, fbm(h, w, 0.02 * ppm, rng, 4) * 0.5 + 0.5) * smoothstep(0.03, 0.0, dj)
    c = mix_col(c, base * 0.85, chip * 0.6)
    hgt = -0.004 * joint + 0.0015 * bevel - 0.0015 + 0.0004 * fbm(h, w, 0.01 * ppm, rng, 3) - 0.0008 * pore - 0.002 * chip
    # weathering
    z = world_z(h, w, p)
    up = p.get('up', 'N')
    dm = drip_mask(h, w, up, ppm, rng, 0.3, 0.9, 0.03)
    c = mix_col(c, c * np.array([0.7, 0.7, 0.68], F), dm * 0.45)
    eff = smoothstep(0.5, 0.05, z) * np.clip(fbm(h, w, 0.08 * ppm, rng, 5) * 0.5 + 0.2, 0, 1)
    c = mix_col(c, col(200, 199, 192), eff * 0.35)
    splash = smoothstep(0.3, 0.0, z) * np.clip(0.5 + 0.5 * fbm(h, w, 0.01 * ppm, rng, 3), 0, 1)
    c = mix_col(c, col(100, 92, 78), splash * 0.45)
    d = grime(h, w, ppm, rng, 0.4, 0.3, 0.5)
    c = mix_col(c, c * 0.78, d * 0.4)
    # stencil text
    if p.get('stencil'):
        from PIL import Image, ImageDraw, ImageFont
        txt, (cx_m, cy_m), size_m, scol = p['stencil']
        im = Image.new('L', (w, h), 0)
        dr = ImageDraw.Draw(im)
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', max(8, int(size_m * ppm)))
        bb = dr.textbbox((0, 0), txt, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        X = (cx_m - u0) * ppm - tw / 2
        Y = h - 1 - (cy_m - v0) * ppm - th / 2 - bb[1]
        dr.text((X, Y), txt, fill=255, font=font)
        m = np.asarray(im, F) / 255.0
        # stencil bridges + overspray + wear
        over = blur(m, 0.004 * ppm) * 0.35
        wear = smoothstep(0.2, 0.6, fbm(h, w, 0.02 * ppm, rng, 4) * 0.5 + 0.5)
        mm = np.clip(m * (0.55 + 0.45 * wear) * (1 - joint * 0.6) + over * 0.4, 0, 1)
        c = mix_col(c, col(*scol), mm * 0.85)
    rough = 0.92 - 0.05 * joint
    return out(c, hgt, rough)


def fibrecement(h, w, ppm, rng, p):
    """Old corrugated fibre-cement roofing (grey, lichen, moss in troughs)."""
    base = col(*p.get('base', (146, 147, 142)))
    m1 = fbm(h, w, 0.5 * ppm, rng, 7)
    fib = aniso(h, w, 0.002 * ppm, 0.02 * ppm, rng, 3)
    c = base[None, None] * (1 + 0.07 * m1 + 0.03 * fib)[..., None]
    # darkened/weathered patches
    dark = grime(h, w, ppm, rng, 0.4, 0.45, 0.6)
    c = mix_col(c, col(104, 106, 103), dark * 0.45)
    # lichen colonies (pale grey-green round spots) and black spots
    f1, f2, cid = voronoi(h, w, max(0.05 * ppm, 4), rng)
    lich = (cid < 0.22) * smoothstep(0.02 * ppm, 0.006 * ppm, f1 * (1 + 0.5 * fbm(h, w, 0.01 * ppm, rng, 3))) * (0.6 + 0.4 * fbm(h, w, 0.004 * ppm, rng, 3))
    c = mix_col(c, col(176, 178, 150), np.clip(lich, 0, 1) * 0.7)
    blk = speckle(h, w, ppm, rng, 0.004, 0.03)
    c = mix_col(c, col(40, 42, 40), blk * 0.6)
    # moss in troughs: p['trough'] gives a (h,w) mask provided by caller (optional)
    tr = p.get('trough_mask')
    up = p.get('up')
    z = up_t(h, w, up)
    moss = np.clip(fbm(h, w, 0.04 * ppm, rng, 5) * 0.6 + 0.1, 0, 1) ** 1.5
    if z is not None:
        moss = moss * (0.3 + 0.7 * smoothstep(0.5, 0.0, z))
    c = mix_col(c, col(80, 92, 54), moss * 0.4)
    hgt = 0.0003 * fib + 0.0006 * moss + 0.0003 * lich
    rough = 0.9 + 0.05 * m1
    return out(c, hgt, rough)


def powder(h, w, ppm, rng, p):
    """Spilled cement/mortar powder."""
    base = col(*p.get('base', (176, 174, 168)))
    n = fbm(h, w, 0.1 * ppm, rng, 6)
    c = base[None, None] * (1 + 0.05 * n)[..., None]
    lumps = speckle(h, w, ppm, rng, 0.004, 0.05)
    c = mix_col(c, base * 0.82, lumps * 0.5)
    hgt = 0.002 * n + 0.001 * lumps
    return out(c, hgt, 0.97 + 0 * n)
