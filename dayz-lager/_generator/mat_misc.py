"""Paper sacks with print, tarp, big bag (FIBC), plastics."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from noise import *
from mat_common import *

FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FR = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
FC = '/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf'

SACKS = {
    'concrete': dict(paper=(222, 219, 210), band=(178, 34, 38), ink=(30, 30, 32),
                     title='CONCRETE MIX', sub='БЕТОННАЯ СМЕСЬ  M300', brand='ЧЕРНОГОРСК-ЦЕМ', w='25 kg'),
    'mortar': dict(paper=(186, 150, 104), band=(36, 104, 62), ink=(28, 30, 28),
                   title='MORTAR', sub='КЛАДОЧНЫЙ РАСТВОР  M150', brand='ЧЕРНОГОРСК-ЦЕМ', w='25 kg'),
}


def _font(path, px):
    import os
    if not os.path.exists(path):
        path = FB
    return ImageFont.truetype(path, max(6, int(px)))


def _print_layer(h, w, ppm, rng, spec, face, pad):
    """RGBA print rendered with PIL at 2x then downsampled. Returns (rgb, alpha)."""
    s = 2
    W, H = w * s, h * s
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    P = pad * s
    iw, ih = W - 2 * P, H - 2 * P   # inner face area
    band = tuple(spec['band']) + (255,)
    ink = tuple(spec['ink']) + (255,)
    white = (240, 238, 232, 255)
    if face == 'top':
        bh = int(ih * 0.24)
        dr.rectangle([0, P, W, P + bh], fill=band)
        f = _font(FB, bh * 0.5)
        dr.text((P + iw * 0.05, P + bh * 0.2), spec['brand'], font=f, fill=white)
        ft = _font(FC, ih * 0.2)
        dr.text((P + iw * 0.05, P + bh + ih * 0.06), spec['title'], font=ft, fill=ink)
        fs = _font(FB, ih * 0.075)
        dr.text((P + iw * 0.05, P + bh + ih * 0.3), spec['sub'], font=fs, fill=ink)
        # weight roundel
        r = ih * 0.17
        cx, cy = P + iw * 0.84, P + ih * 0.72
        dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=band)
        fw = _font(FB, r * 0.62)
        bb = dr.textbbox((0, 0), spec['w'], font=fw)
        dr.text((cx - (bb[2] - bb[0]) / 2, cy - (bb[3] - bb[1]) / 2 - bb[1]), spec['w'], font=fw, fill=white)
        # fake small print lines
        y = P + ih * 0.5
        for i in range(5):
            x = P + iw * 0.05
            while x < P + iw * 0.62:
                L = rng.uniform(0.01, 0.05) * iw
                dr.rectangle([x, y, x + L, y + ih * 0.018], fill=(80, 80, 80, 210))
                x += L + ih * 0.015
            y += ih * 0.045
        # pictograms (trowel, bucket, hand)
        for k in range(3):
            x0 = P + iw * (0.05 + 0.08 * k)
            y0 = P + ih * 0.78
            sz = ih * 0.1
            dr.rectangle([x0, y0, x0 + sz, y0 + sz], outline=ink, width=max(1, int(sz * 0.07)))
            if k == 0:
                dr.polygon([(x0 + sz * 0.2, y0 + sz * 0.8), (x0 + sz * 0.8, y0 + sz * 0.5), (x0 + sz * 0.3, y0 + sz * 0.3)], fill=ink)
            elif k == 1:
                dr.rectangle([x0 + sz * 0.3, y0 + sz * 0.35, x0 + sz * 0.7, y0 + sz * 0.8], fill=ink)
            else:
                dr.ellipse([x0 + sz * 0.25, y0 + sz * 0.25, x0 + sz * 0.75, y0 + sz * 0.75], fill=ink)
        # barcode
        x = P + iw * 0.6
        y0, y1 = P + ih * 0.86, P + ih * 0.97
        while x < P + iw * 0.74:
            bw = rng.choice([1, 1, 2, 3]) * max(1, ih * 0.004)
            dr.rectangle([x, y0, x + bw, y1], fill=ink)
            x += bw + rng.choice([1, 2]) * max(1, ih * 0.004)
    elif face == 'side':
        bh = int(ih * 0.45)
        dr.rectangle([0, P + (ih - bh) / 2, W, P + (ih + bh) / 2], fill=band)
        f = _font(FB, bh * 0.75)
        txt = spec['title'] + '   ' + spec['w'] + '   ' + spec['title']
        dr.text((P + iw * 0.04, P + (ih - bh) / 2 + bh * 0.08), txt, font=f, fill=white)
    else:  # end: small batch stamp
        f = _font(FR, ih * 0.22)
        dr.text((P + iw * 0.1, P + ih * 0.35), '%02d.%02d.  L%03d' % (rng.integers(1, 28), rng.integers(1, 12), rng.integers(1, 999)),
                font=f, fill=(40, 40, 40, 200))
    im = im.resize((w, h), Image.LANCZOS)
    a = np.asarray(im, F) / 255.0
    return a[..., :3], a[..., 3]


def sack(h, w, ppm, rng, p):
    spec = SACKS[p.get('kind', 'concrete')]
    face = p.get('face', 'top')
    pad = p.get('_pad', 0)
    paper = col(*spec['paper'])
    fib = fbm(h, w, 0.004 * ppm, rng, 3)
    blot = fbm(h, w, 0.2 * ppm, rng, 5)
    c = paper[None, None] * (1 + 0.025 * fib + 0.04 * blot)[..., None]
    # wrinkles / creases
    wr = ridged(h, w, 0.08 * ppm, rng, 4, aniso=1.6)
    crease = smoothstep(0.8, 0.97, wr)
    hgt = 0.0015 * fbm(h, w, 0.1 * ppm, rng, 5) + 0.0008 * crease
    prgb, pa = _print_layer(h, w, ppm, rng, spec, face, pad)
    # print wear
    wear = smoothstep(0.62, 0.8, fbm(h, w, 0.01 * ppm, rng, 4) * 0.5 + 0.5)
    pa = pa * (1 - 0.7 * wear) * (1 - 0.4 * crease)
    c = c * (1 - pa[..., None]) + prgb * (0.92 + 0.08 * fib[..., None]) * pa[..., None]
    c = tint(c, 1 - 0.12 * crease)
    # cement dust & dirt
    dust = grime(h, w, ppm, rng, 0.12, p.get('dust', 0.4), 0.5)
    c = mix_col(c, col(178, 176, 170), dust * 0.55)
    d = grime(h, w, ppm, rng, 0.2, 0.2, 0.6)
    c = mix_col(c, c * 0.7, d * 0.4)
    # water stains (rings)
    if rng.random() < 0.35:
        n = fbm(h, w, 0.08 * ppm, rng, 5) * 0.5 + 0.5
        ring = smoothstep(0.62, 0.66, n) * smoothstep(0.72, 0.66, n)
        inner = smoothstep(0.64, 0.7, n)
        c = mix_col(c, c * 0.82, inner * 0.35)
        c = mix_col(c, c * 0.65, ring * 0.5)
    rough = 0.8 + 0.05 * fib - 0.1 * pa
    return out(c, hgt, rough)


def tarp(h, w, ppm, rng, p):
    base = col(*p.get('base', (84, 92, 58)))
    pad = p.get('_pad', 0)
    fade = fbm(h, w, 0.8 * ppm, rng, 7, gain=0.45)
    c = base[None, None] * (1 + 0.04 * fade)[..., None]
    c = mix_col(c, col(120, 124, 96), np.clip(fade * 0.25 + 0.3, 0, 1) * 0.35)
    yy, xx = np.mgrid[0:h, 0:w].astype(F)
    per = 0.003 * ppm
    weave = (np.sin(xx / max(per, 1.5) * np.pi) * np.sin(yy / max(per, 1.5) * np.pi))
    c = tint(c, 1 + 0.04 * weave)
    # hem with grommets
    de = np.minimum(np.minimum(xx - pad, w - 1 - pad - xx), np.minimum(yy - pad, h - 1 - pad - yy))
    hem = smoothstep(0.035 * ppm, 0.03 * ppm, de)
    stitch = smoothstep(1.2, 0.0, np.abs(de - 0.025 * ppm)) * (np.sin((xx + yy) / (0.004 * ppm) * np.pi) > 0)
    c = mix_col(c, c * 0.85, hem * 0.6)
    c = mix_col(c, col(150, 150, 120), stitch * 0.4)
    hgt = 0.0003 * weave + 0.001 * hem
    rough = 0.75 + 0.1 * fade
    metal = np.zeros((h, w), F)
    gstep = 0.5 * ppm
    gr = np.zeros((h, w), F)
    for gx in np.arange(pad + 0.25 * ppm, w - pad, gstep):
        for gy in (pad + 0.016 * ppm, h - 1 - pad - 0.016 * ppm):
            d = np.sqrt((xx - gx) ** 2 + (yy - gy) ** 2)
            gr = np.maximum(gr, smoothstep(0.012 * ppm, 0.009 * ppm, d) * smoothstep(0.004 * ppm, 0.006 * ppm, d))
    for gy in np.arange(pad + 0.25 * ppm, h - pad, gstep):
        for gx in (pad + 0.016 * ppm, w - 1 - pad - 0.016 * ppm):
            d = np.sqrt((xx - gx) ** 2 + (yy - gy) ** 2)
            gr = np.maximum(gr, smoothstep(0.012 * ppm, 0.009 * ppm, d) * smoothstep(0.004 * ppm, 0.006 * ppm, d))
    c = mix_col(c, col(150, 140, 110), gr)
    metal = np.maximum(metal, gr * 0.8)
    rough = rough * (1 - gr) + 0.4 * gr
    hgt = hgt + 0.001 * gr
    d = grime(h, w, ppm, rng, 0.3, 0.3, 0.6)
    c = mix_col(c, col(70, 66, 52), d * 0.3)
    return out(c, hgt, rough, metal)


def fibc(h, w, ppm, rng, p):
    base = col(222, 219, 207)
    yy, xx = np.mgrid[0:h, 0:w].astype(F)
    per = max(0.0028 * ppm, 1.6)
    weave = np.sin(xx / per * np.pi) * np.sin(yy / per * np.pi)
    n = fbm(h, w, 0.3 * ppm, rng, 6)
    c = base[None, None] * (1 + 0.035 * n + 0.03 * weave)[..., None]
    # coloured warp threads
    for k in range(2):
        y0 = rng.uniform(0.1, 0.9) * h
        c = mix_col(c, col(60, 90, 160), smoothstep(1.4, 0.4, np.abs(yy - y0)) * 0.6)
    if p.get('label'):
        pad = p.get('_pad', 0)
        im = Image.new('L', (w, h), 0)
        dr = ImageDraw.Draw(im)
        f1 = _font(FB, 0.09 * ppm)
        f2 = _font(FB, 0.055 * ppm)
        dr.text((pad + 0.08 * ppm, pad + 0.15 * ppm), 'CONCRETE MIX', font=f1, fill=255)
        dr.text((pad + 0.08 * ppm, pad + 0.27 * ppm), 'БЕТОН  1000 kg', font=f2, fill=255)
        dr.text((pad + 0.08 * ppm, pad + 0.35 * ppm), 'SWL 1000 kg  SF 5:1', font=_font(FR, 0.035 * ppm), fill=255)
        m = np.asarray(im, F) / 255.0
        wear = smoothstep(0.65, 0.85, fbm(h, w, 0.01 * ppm, rng, 3) * 0.5 + 0.5)
        c = mix_col(c, col(30, 30, 30), m * (0.9 - 0.6 * wear))
    d = grime(h, w, ppm, rng, 0.3, 0.35, 0.5)
    c = mix_col(c, col(140, 132, 116), d * 0.5)
    dust = grime(h, w, ppm, rng, 0.1, 0.3, 0.5)
    c = mix_col(c, col(185, 183, 176), dust * 0.4)
    z = up_t(h, w, p.get('up'))
    if z is not None:
        c = mix_col(c, col(110, 100, 84), smoothstep(0.25, 0.0, z) * 0.5)
    hgt = 0.0002 * weave + 0.0008 * fbm(h, w, 0.05 * ppm, rng, 4)
    return out(c, hgt, 0.85 + 0.05 * n)


def plastic(h, w, ppm, rng, p):
    """PE plastic (tubs/buckets). p: base, mortar (residue 0..1), label (bucket band)."""
    base = col(*p.get('base', (30, 30, 32)))
    n = fbm(h, w, 0.2 * ppm, rng, 5)
    c = base[None, None] * (1 + 0.05 * n)[..., None]
    sc = scratches(h, w, ppm, rng, 120, (0.01, 0.08), 0.8)
    c = mix_col(c, np.clip(base * 1.8 + 0.08, 0, 1), sc * 0.5)
    rough = 0.42 + 0.1 * n + 0.3 * sc
    hgt = -0.0001 * sc
    pad = p.get('_pad', 0)
    if p.get('label'):
        lab = p['label']
        im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        ih = h - 2 * pad
        y0 = pad + ih * 0.3
        y1 = pad + ih * 0.75
        dr.rectangle([0, y0, w, y1], fill=tuple(lab['band']) + (255,))
        f = _font(FB, (y1 - y0) * 0.36)
        fs = _font(FB, (y1 - y0) * 0.17)
        step = (w - 2 * pad) / max(1, lab.get('repeat', 2))
        for k in range(lab.get('repeat', 2)):
            x = pad + k * step + step * 0.1
            dr.text((x, y0 + (y1 - y0) * 0.08), lab['title'], font=f, fill=(250, 250, 245, 255))
            dr.text((x, y0 + (y1 - y0) * 0.58), lab['sub'], font=fs, fill=(250, 250, 245, 255))
        a = np.asarray(im, F) / 255.0
        wear = smoothstep(0.6, 0.8, fbm(h, w, 0.01 * ppm, rng, 3) * 0.5 + 0.5)
        al = a[..., 3] * (1 - 0.6 * wear)
        c = c * (1 - al[..., None]) + a[..., :3] * al[..., None]
    if p.get('mortar', 0) > 0:
        z = up_t(h, w, p.get('up'))
        m = fbm(h, w, 0.03 * ppm, rng, 5) * 0.5 + 0.5
        if z is not None:
            m = m + 0.35 * smoothstep(0.5, 1.0, z) - 0.2
        thr = np.quantile(m, 1 - p['mortar'])
        mm = smoothstep(thr, thr + 0.04, m)
        mc = col(168, 165, 156) * (1 + 0.08 * fbm(h, w, 0.01 * ppm, rng, 3))[..., None]
        c = c * (1 - mm[..., None]) + mc * mm[..., None]
        rough = rough * (1 - mm) + 0.95 * mm
        hgt = hgt + 0.0015 * mm * (0.5 + 0.5 * fbm(h, w, 0.008 * ppm, rng, 3))
    d = grime(h, w, ppm, rng, 0.2, 0.3, 0.5)
    c = mix_col(c, col(150, 146, 136) if base.mean() < 0.4 else col(110, 104, 92), d * 0.4)
    return out(c, hgt, rough)


def sign(h, w, ppm, rng, p):
    """Painted sign: text on a base material (wood board or steel plate)."""
    from mat_wood import timber
    from mat_metal import painted
    pad = p.get('_pad', 0)
    if p.get('base') == 'wood':
        r = timber(h, w, ppm, rng, dict(up=p.get('up'), z0=p.get('z0', 2), z1=p.get('z1', 2), weather=0.6, lichen=0.0))
        paint = col(*p.get('paint', (214, 210, 196)))
        n = fbm(h, w, 0.05 * ppm, rng, 6) * 0.7 + 0.3 * fbm(h, w, 0.006 * ppm, rng, 3)
        thr = np.quantile(n, 0.86)
        peel = smoothstep(thr, thr + 0.05, n)
        pm = 1 - peel
        c = r['col'] * peel[..., None] + paint * (0.9 + 0.1 * lum(r['col'])[..., None] / 0.6) * pm[..., None]
        r['hgt'] = r['hgt'] * (0.4 + 0.6 * peel) + 0.0002 * pm
        r['rough'] = r['rough'] * peel + 0.7 * pm
    else:
        r = painted(h, w, ppm, rng, dict(paint=p.get('paint', (222, 220, 210)), up=p.get('up'), wear=0.35,
                                          z0=p.get('z0', 2), z1=p.get('z1', 2), fade=0.15))
        c = r['col']
    im = Image.new('L', (w, h), 0)
    dr = ImageDraw.Draw(im)
    lines = p['text'].split('\n')
    iw, ih = w - 2 * pad, h - 2 * pad
    fs = ih * 0.62 / len(lines)
    f = _font(FB, fs)
    widest = max(dr.textbbox((0, 0), t, font=f)[2] for t in lines)
    if widest > iw * 0.88:
        fs *= iw * 0.88 / widest
        f = _font(FB, fs)
    y = pad + (ih - fs * 1.15 * len(lines)) / 2
    for t in lines:
        bb = dr.textbbox((0, 0), t, font=f)
        dr.text((pad + (iw - (bb[2] - bb[0])) / 2 - bb[0], y - bb[1] + fs * 0.08), t, font=f, fill=255)
        y += fs * 1.15
    if p.get('border', True):
        b = max(2, int(0.012 * ppm))
        dr.rectangle([pad + b, pad + b, w - pad - b, h - pad - b], outline=255, width=b)
    m = np.asarray(im, F) / 255.0
    wn = fbm(h, w, 0.03 * ppm, rng, 5)
    wt = np.quantile(wn, 0.85)
    wear = smoothstep(wt, wt + 0.1, wn)
    m = m * (1 - 0.6 * wear) * (0.88 + 0.12 * fbm(h, w, 0.004 * ppm, rng, 3))
    c = mix_col(c, col(*p.get('ink', (30, 34, 40))), np.clip(m, 0, 1) * 0.94)
    r['col'] = c
    return r
