"""Metal materials: galvanized steel, painted steel, coated sheet, rust, stacked edges."""
import numpy as np
from noise import *
from mat_common import *


def _rust_layer(h, w, ppm, rng, amount, up=None, base_mask=None, scale=0.08):
    """Returns (rust colour (h,w,3), rust mask (h,w), pitting height)."""
    n1 = fbm(h, w, scale * ppm, rng, 6) * 0.5 + 0.5
    n2 = fbm(h, w, 0.012 * ppm, rng, 4) * 0.5 + 0.5
    v = n1 * 0.8 + n2 * 0.2
    if amount <= 0:
        m = np.zeros_like(v)
    else:
        thr = np.quantile(v, 1 - min(amount, 0.999))
        m = smoothstep(thr - 0.02, thr + 0.06, v)
    if base_mask is not None:
        m = np.maximum(m, base_mask)
    # rust colour: orange -> dark brown, with flaky variation
    t = fbm(h, w, 0.02 * ppm, rng, 5) * 0.5 + 0.5
    c1 = col(138, 76, 40)
    c2 = col(96, 56, 34)
    c3 = col(58, 40, 30)
    rc = c1[None, None] + (c2 - c1)[None, None] * t[..., None]
    rc = mix_col(rc, c3, smoothstep(0.6, 0.9, n2) * 0.7)
    pit = -0.00025 * smoothstep(0.55, 0.9, n2) * m + 0.00015 * fbm(h, w, 2.0, rng, 2) * m
    return rc, m, pit


def galvanized(h, w, ppm, rng, p):
    """Hot-dip galvanized steel; age 0..1 ; rust 0..1"""
    age = p.get('age', 0.5)
    base = col(*p.get('base', (168, 173, 176)))
    # spangle (zinc crystals)
    f1, f2, cid = voronoi(h, w, max(0.012 * ppm, 3), rng)
    sp = (cid - 0.5) * 0.16 * (1 - 0.5 * age)
    edge = smoothstep(1.5, 0.0, f2 - f1) * 0.03
    mott = fbm(h, w, 0.4 * ppm, rng, 6)
    c = base[None, None] * (1 + sp + 0.05 * mott - edge)[..., None]
    # age: darker dull grey patina + white rust
    pat = smoothstep(0.3, 0.8, fbm(h, w, 0.25 * ppm, rng, 6) * 0.5 + 0.5) * age
    c = mix_col(c, col(118, 122, 122), pat * 0.7)
    wr = smoothstep(0.62, 0.8, fbm(h, w, 0.05 * ppm, rng, 5) * 0.5 + 0.5) * age
    c = mix_col(c, col(196, 198, 192), wr * 0.65)
    rough = 0.38 + 0.25 * age + 0.3 * wr + 0.1 * pat + 0.05 * mott
    metal = 1 - 0.6 * wr - 0.3 * pat
    hgt = 0.00002 * mott
    # scratches
    sc = scratches(h, w, ppm, rng, p.get('scratch', 30), (0.02, 0.25), 0.8)
    c = mix_col(c, col(200, 204, 206), sc * 0.35)
    # red rust
    ra = p.get('rust', 0.15)
    if ra > 0:
        rc, rm, pit = _rust_layer(h, w, ppm, rng, ra, scale=0.035)
        up = p.get('up')
        if up is not None:
            dm = drip_mask(h, w, up, ppm, rng, 0.18, 0.6, 0.02) * smoothstep(0.0, 0.25, ra)
            dm = dm * smoothstep(0.35, 0.7, fbm(h, w, 0.2 * ppm, rng, 3) * 0.5 + 0.5)
            rm2 = np.clip(rm + dm * 0.5, 0, 1)
        else:
            rm2 = rm
        c = mix_col(c, rc, rm2 * 0.85)
        rough = rough + (0.92 - rough) * rm2
        metal = metal * (1 - rm2)
        hgt = hgt + pit
    # dirt
    d = grime(h, w, ppm, rng, 0.3, p.get('dirt', 0.3), 0.6)
    c = mix_col(c, col(96, 92, 84), d * 0.3)
    rough = rough + 0.15 * d
    metal = metal * (1 - 0.4 * d)
    return out(c, hgt, rough, metal)


def painted(h, w, ppm, rng, p):
    """Painted steel with chipping, scratches, rust run-off."""
    paint = col(*p.get('paint', (42, 74, 116)))
    primer = col(*p.get('primer', (128, 64, 46)))
    wear = p.get('wear', 0.4)
    fadev = fbm(h, w, 0.5 * ppm, rng, 6)
    chalk = smoothstep(0.2, 0.9, fadev * 0.5 + 0.5) * p.get('fade', 0.35)
    pm = p.get('_paint_map')
    base_c = pm if pm is not None else paint[None, None]
    c = base_c * (1 + 0.04 * fbm(h, w, 0.08 * ppm, rng, 4))[..., None]
    c = mix_col(c, saturate(c, 0.6) * 1.15 + 0.03, chalk)
    hgt = 0.000015 * fbm(h, w, 0.004 * ppm, rng, 3)  # orange peel
    rough = 0.5 + 0.2 * chalk
    metal = np.zeros((h, w), F)
    # chips
    chipn = fbm(h, w, 0.03 * ppm, rng, 6) * 0.17 + 0.5
    chipn += 0.06 * fbm(h, w, 0.004 * ppm, rng, 3)
    edge_bias = 0.0
    if p.get('edge_wear', True):
        pad = p.get('_pad', 0)
        yy = np.minimum(np.arange(h) - pad, np.arange(h)[::-1] - pad)[:, None].astype(F)
        xx = np.minimum(np.arange(w) - pad, np.arange(w)[::-1] - pad)[None, :].astype(F)
        de = np.maximum(np.minimum(yy, xx), 0) / (0.008 * ppm + 1)
        edge_bias = np.exp(-de) * 0.6
        if p.get('_edges_v'):
            vm = (h - 1 - pad - np.arange(h, dtype=F)) / ppm
            dv = np.min(np.abs(vm[:, None] - np.array(p['_edges_v'], F)[None, :]), 1)
            edge_bias = np.maximum(edge_bias, (np.exp(-dv / 0.003) * 0.75)[:, None] * np.ones((1, w), F))
    cv = chipn + edge_bias
    t1 = np.quantile(cv, 1 - 0.06 * wear)
    t2 = np.quantile(cv, 1 - 0.095 * wear)
    chip = smoothstep(t1, t1 + 0.01, cv)
    prim = smoothstep(t2, t2 + 0.006, cv) * (1 - chip)
    c = mix_col(c, primer, prim * 0.85)
    rc, _, pit = _rust_layer(h, w, ppm, rng, 0.0)
    steel = col(110, 108, 104)
    inner = mix_col(np.broadcast_to(steel, c.shape).copy(), rc, smoothstep(0.3, 0.7, fbm(h, w, 0.01 * ppm, rng, 3) * 0.5 + 0.5) * 0.9)
    c = mix_col(c, inner, chip)
    hgt = hgt - 0.00012 * (chip + 0.5 * prim) + pit * chip
    rough = rough * (1 - chip) + 0.85 * chip
    # scratches through paint
    sc = scratches(h, w, ppm, rng, 60 * wear, (0.01, 0.12), 0.9)
    c = mix_col(c, col(150, 145, 140), sc * 0.5)
    # rust run-off streaks below chips / from top
    up = p.get('up')
    if up is not None:
        dm = drip_mask(h, w, up, ppm, rng, 0.12 + 0.2 * wear, 0.5, 0.02)
        dm = dm * smoothstep(0.3, 0.7, fbm(h, w, 0.15 * ppm, rng, 3) * 0.5 + 0.5)
        c = mix_col(c, col(110, 64, 38), dm * (0.2 + 0.3 * wear))
        rough = rough + 0.15 * dm
    d = grime(h, w, ppm, rng, 0.25, p.get('dirt', 0.35), 0.4)
    c = mix_col(c, col(70, 66, 58), d * 0.4)
    z = world_z(h, w, p)
    if up is not None:
        splash = smoothstep(0.35, 0.0, z) * (0.6 + 0.4 * fbm(h, w, 0.03 * ppm, rng, 4))
        c = mix_col(c, col(92, 82, 66), np.clip(splash, 0, 1) * 0.55)
    return out(c, hgt, rough, metal)


def coated_sheet(h, w, ppm, rng, p):
    """Factory-coated steel sheet (trapezoid profile), e.g. RAL 8012 or 9006."""
    q = dict(p)
    q.setdefault('wear', 0.12)
    q.setdefault('fade', 0.25)
    q['edge_wear'] = p.get('edge_wear', False)
    r = painted(h, w, ppm, rng, q)
    if p.get('metallic_paint'):
        r['metal'] = np.maximum(r['metal'], 0.6 * (1 - r['rough']))
        r['rough'] = r['rough'] * 0.85
    return r


def rusty(h, w, ppm, rng, p):
    """Heavily corroded sheet with leftover paint/zinc."""
    left = col(*p.get('left', (130, 134, 132)))
    rc, rm, pit = _rust_layer(h, w, ppm, rng, 1.0)
    keep = smoothstep(0.55, 0.62, fbm(h, w, 0.06 * ppm, rng, 6) * 0.5 + 0.5) * p.get('leftover', 0.5)
    c = mix_col(rc, left * (1 + 0.05 * fbm(h, w, 0.05 * ppm, rng, 3))[..., None], keep)
    flake = smoothstep(0.7, 0.75, fbm(h, w, 0.006 * ppm, rng, 3) * 0.5 + 0.5) * (1 - keep)
    c = mix_col(c, col(48, 30, 20), flake * 0.6)
    hgt = pit + 0.0002 * keep - 0.0002 * flake
    rough = 0.9 - 0.3 * keep
    metal = keep * 0.6
    d = grime(h, w, ppm, rng, 0.2, 0.3, 0.4)
    c = mix_col(c, col(60, 50, 40), d * 0.3)
    return out(c, hgt, rough, metal)


def sheet_stack_edge(h, w, ppm, rng, p):
    """Side view of a stack of thin sheets: horizontal layering (stack height along y)."""
    base = col(*p.get('base', (150, 154, 156)))
    t_m = p.get('thick_m', 0.0012)
    ss = 3
    H = h * ss
    y = (np.arange(H, dtype=F) + 0.5) / (ppm * ss)
    jitter = np.cumsum(rng.normal(1.0, 0.25, int(H / (t_m * ppm * ss)) + 4)) * t_m
    idx = np.searchsorted(jitter, y)
    frac = (y - np.take(jitter, np.clip(idx - 1, 0, len(jitter) - 1))) / t_m
    gap = smoothstep(0.75, 1.0, np.clip(frac, 0, 1))
    shade = rng.normal(0, 0.06, len(jitter) + 2)[np.clip(idx, 0, len(jitter))]
    prof = (1 + shade - 0.45 * gap).astype(F)
    prof = prof.reshape(h, ss).mean(1)
    # slight waviness of layers along x
    c = base[None, None] * prof[:, None, None] * np.ones((1, w, 1), F)
    wav = vnoise(h, w, 0.5 * ppm, 0.3 * ppm, rng)
    c = tint(c, 1 + 0.04 * wav)
    if p.get('rust', 0) > 0:
        rc, rm, pit = _rust_layer(h, w, ppm, rng, p['rust'])
        c = mix_col(c, rc, rm * 0.8)
    hgt = (prof[:, None] * np.ones((1, w), F) - 1) * 0.0004
    rough = np.full((h, w), 0.5, F)
    metal = np.full((h, w), 0.8, F)
    if p.get('paint') is not None:
        c = mix_col(c, col(*p['paint']), np.full((h, w), 0.6, F))
        metal = metal * 0.4
    return out(c, hgt, rough, metal)


def hazard(h, w, ppm, rng, p):
    """Yellow/black diagonal warning stripes on painted steel."""
    yy, xx = np.mgrid[0:h, 0:w].astype(F)
    per = 0.09 * ppm
    st = (((xx + yy) / per) % 1.0 < 0.5).astype(F)
    st = blur(st, 0.6)
    yel = col(214, 172, 30)
    blk = col(28, 28, 30)
    q = dict(p)
    q['_paint_map'] = yel[None, None] * (1 - st[..., None]) + blk[None, None] * st[..., None]
    q.setdefault('wear', 0.5)
    q.setdefault('fade', 0.12)
    return painted(h, w, ppm, rng, q)
