"""
VBI Small Safe - step 4: build the PBR texture set from the baked data maps (numpy, no Blender needed).

    python 04_compose_textures.py <work_dir> <out_dir>

Everything is evaluated per texel from its 3D position (closed door state), so procedural detail is
seamless across UV islands. Outputs (2048 px):
  <out>/textures/VBI_SmallSafe_BaseColor.png   sRGB
  <out>/textures/VBI_SmallSafe_Roughness.png   linear
  <out>/textures/VBI_SmallSafe_Metallic.png    linear
  <out>/textures/VBI_SmallSafe_AO.png          linear
  <work>/height_mm.npy                          detail height (mm) for the normal-map bake (step 5)
  <work>/compose_masks.npz                      debug masks
"""
import json
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

TEX = 2048
RNG = np.random.default_rng(7016)          # deterministic (RAL 7016 anthracite)


# ------------------------------------------------------------------------------------------------
# small helpers
# ------------------------------------------------------------------------------------------------
def srgb_to_lin(c):
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    t = np.asarray(t)
    if np.ndim(a) and np.ndim(t) == 1 and np.ndim(a) == 2:
        t = t[:, None]
    elif np.ndim(t) == 1 and np.ndim(b) == 2:
        t = t[:, None]
    return a + (b - a) * t


def _hash(ix, iy, iz, seed):
    h = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791) ^ (seed * 2654435761)
    h &= 0xFFFFFFFF
    h = ((h ^ (h >> 15)) * 2246822519) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 3266489917) & 0xFFFFFFFF
    h ^= h >> 16
    return (h & 0xFFFFFF).astype(np.float64) / float(0xFFFFFF)


def vnoise(p, seed=0):
    """3D value noise in [0,1], p: (M,3)"""
    pi = np.floor(p)
    f = p - pi
    u = f * f * (3 - 2 * f)
    i = pi.astype(np.int64)
    out = np.zeros(len(p))
    for dx in (0, 1):
        wx = u[:, 0] if dx else 1 - u[:, 0]
        for dy in (0, 1):
            wy = u[:, 1] if dy else 1 - u[:, 1]
            for dz in (0, 1):
                wz = u[:, 2] if dz else 1 - u[:, 2]
                out += wx * wy * wz * _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out


def fbm(p, octaves=4, seed=0, lac=2.03, gain=0.5):
    amp, tot, out = 1.0, 0.0, np.zeros(len(p))
    q = p.copy()
    for o in range(octaves):
        out += amp * vnoise(q, seed + o * 101)
        tot += amp
        amp *= gain
        q = q * lac + 17.31
    return out / tot


def get_font(size, bold=True):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
              "DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


class Decal:
    """A high resolution image living in a plane rectangle (a0..a1, b0..b1) of world space."""

    def __init__(self, a0, a1, b0, b1, ppm=20000.0):
        self.a0, self.a1, self.b0, self.b1 = a0, a1, b0, b1
        self.w = int(round((a1 - a0) * ppm))
        self.h = int(round((b1 - b0) * ppm))
        self.ppm = ppm
        self.img = Image.new("L", (self.w, self.h), 0)
        self.draw = ImageDraw.Draw(self.img)

    def px(self, a, b):
        return (a - self.a0) * self.ppm, (self.b1 - b) * self.ppm

    def text(self, a, b, s, height_m, anchor="mm", bold=True):
        font = get_font(max(4, int(height_m * self.ppm * 1.35)), bold)
        self.draw.text(self.px(a, b), s, fill=255, font=font, anchor=anchor)

    def circle(self, a, b, r, fill=255):
        x, y = self.px(a, b)
        rr = r * self.ppm
        self.draw.ellipse([x - rr, y - rr, x + rr, y + rr], fill=fill)

    def rect(self, a0, b0, a1, b1, fill=255):
        x0, y1 = self.px(a0, b0)
        x1, y0 = self.px(a1, b1)
        self.draw.rectangle([x0, y0, x1, y1], fill=fill)

    def sample(self, a, b, blur_m=0.0):
        im = self.img
        if blur_m > 0:
            im = im.filter(ImageFilter.GaussianBlur(blur_m * self.ppm))
        arr = np.asarray(im, np.float64) / 255.0
        x = (a - self.a0) * self.ppm - 0.5
        y = (self.b1 - b) * self.ppm - 0.5
        inside = (x >= 0) & (y >= 0) & (x <= self.w - 1) & (y <= self.h - 1)
        x = np.clip(x, 0, self.w - 1.001)
        y = np.clip(y, 0, self.h - 1.001)
        x0 = np.floor(x).astype(int)
        y0 = np.floor(y).astype(int)
        fx, fy = x - x0, y - y0
        v = (arr[y0, x0] * (1 - fx) * (1 - fy) + arr[y0, x0 + 1] * fx * (1 - fy) +
             arr[y0 + 1, x0] * (1 - fx) * fy + arr[y0 + 1, x0 + 1] * fx * fy)
        return np.where(inside, v, 0.0)


def segment_lines(qa, qb, segs, texel, sel=None):
    """anti-aliased coverage of thin straight scratches. segs: list of (a0,b0,a1,b1,width,strength)"""
    out = np.zeros(len(qa))
    for a0, b0, a1, b1, w, s in segs:
        lo_a, hi_a = min(a0, a1) - 0.002, max(a0, a1) + 0.002
        lo_b, hi_b = min(b0, b1) - 0.002, max(b0, b1) + 0.002
        m = (qa > lo_a) & (qa < hi_a) & (qb > lo_b) & (qb < hi_b)
        if sel is not None:
            m &= sel
        if not m.any():
            continue
        ii = np.nonzero(m)[0]
        pa, pb = qa[ii] - a0, qb[ii] - b0
        da, db = a1 - a0, b1 - b0
        L2 = da * da + db * db
        t = np.clip((pa * da + pb * db) / L2, 0, 1)
        d = np.hypot(pa - t * da, pb - t * db)
        ww = np.maximum(w, 0.6 * texel[ii])          # at least ~1 texel wide, intensity falls off softly
        cov = np.clip(1 - d / ww, 0, 1) * (w / ww) ** 0.35
        taper = np.sin(np.pi * np.clip(t, 0, 1)) ** 0.5
        out[ii] = np.maximum(out[ii], cov * taper * s)
    return out


# ------------------------------------------------------------------------------------------------
def main():
    work = sys.argv[1]
    outdir = sys.argv[2]
    os.makedirs(os.path.join(outdir, "textures"), exist_ok=True)
    P = json.load(open(os.path.join(work, "params.json")))
    Zn = P["zones"]
    t0 = time.time()

    idm = np.load(os.path.join(work, "bake_id.npy"))
    cov = idm[..., 3] > 0.5
    ii = np.nonzero(cov.ravel())[0]
    M = len(ii)

    def flat(a):
        return a.reshape(-1, a.shape[-1])[ii] if a.ndim == 3 else a.ravel()[ii]

    zone = np.rint(flat(idm)[:, 0] * 32).astype(int)
    part = np.rint(flat(idm)[:, 1] * 8).astype(int)          # 1 body 2 door 3 handle
    pos = flat(np.load(os.path.join(work, "bake_pos.npy")))[:, :3].astype(np.float64) - 0.5
    nrm = flat(np.load(os.path.join(work, "bake_nrm.npy")))[:, :3].astype(np.float64) * 2 - 1
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
    msk = flat(np.load(os.path.join(work, "bake_mask.npy"))).astype(np.float64)
    edge, ao_s, ao_m = msk[:, 0], msk[:, 1], msk[:, 2]
    ao = flat(np.load(os.path.join(work, "bake_ao.npy")))[:, 0].astype(np.float64)
    X, Y, Zc = pos[:, 0], pos[:, 1], pos[:, 2]

    # texel size (m) from the position map (median of the neighbours in the same island)
    full_pos = np.load(os.path.join(work, "bake_pos.npy"))[..., :3].astype(np.float64)
    dxp = np.linalg.norm(np.diff(full_pos, axis=1), axis=2)
    dyp = np.linalg.norm(np.diff(full_pos, axis=0), axis=2)
    ok_x = cov[:, 1:] & cov[:, :-1] & (dxp < 0.003)
    ok_y = cov[1:, :] & cov[:-1, :] & (dyp < 0.003)
    tmap = np.full((TEX, TEX), np.nan)
    tmap[:, 1:][ok_x] = dxp[ok_x]
    tmap[1:, :][ok_y] = np.fmax(tmap[1:, :][ok_y], dyp[ok_y])
    global_ts = np.nanmedian(tmap)
    texel = np.where(np.isfinite(tmap.ravel()[ii]), tmap.ravel()[ii], global_ts)
    texel = np.clip(texel, global_ts * 0.3, global_ts * 3)
    print(f"texels={M} median texel={global_ts * 1000:.3f} mm ({1 / global_ts / 100:.1f} px/cm)")

    def Zm(*names):
        return np.isin(zone, [Zn[n] for n in names])

    paint_ext = Zm("PAINT_EXT", "DOOR_PAINT", "HINGE")
    paint_int = Zm("PAINT_INT")
    painted = paint_ext | paint_int
    front = nrm[:, 1] < -0.9
    up = nrm[:, 2] > 0.9

    hx, hz = P["handle"][0], P["handle"][2]
    kx, kz = P["keypad"][0], P["keypad"][2]
    door_front = P["door_front"]

    # ---------------- outputs -------------------------------------------------------------------
    base = np.zeros((M, 3))
    rough = np.zeros(M)
    metal = np.zeros(M)
    height = np.zeros(M)        # mm
    aof = ao.copy()

    # ---------------- shared noise fields --------------------------------------------------------
    n_large = fbm(pos * 9.0, 4, 1)              # ~10 cm blotches
    n_mid = fbm(pos * 45.0, 4, 2)               # ~2 cm
    n_fine = fbm(pos * 260.0, 3, 3)             # ~4 mm
    n_peel = fbm(pos * 300.0, 3, 4)             # powder coat structure ~3 mm

    # ---------------- powder-coated steel ---------------------------------------------------------
    ral7016 = srgb_to_lin([56 / 255, 62 / 255, 66 / 255])
    paint_col = ral7016[None, :] * (0.93 + 0.14 * n_large[:, None]) * (0.97 + 0.06 * n_fine[:, None])
    paint_col[paint_int] *= 1.06
    paint_rough = 0.56 + 0.08 * (n_mid - 0.5) + 0.05 * (n_fine - 0.5)
    paint_rough[paint_int] += 0.05

    # convex / concave edges
    convex = edge * smoothstep(0.72, 0.95, ao_s)
    concave = edge * (1 - smoothstep(0.55, 0.9, ao_s))

    # handling zones: where people touch, drag and rub the safe
    r_handle = np.hypot(X - hx, Zc - hz)
    near_handle = front & (part >= 2) & (r_handle < 0.13)
    touch = np.exp(-((r_handle / 0.075) ** 2)) * front * (part >= 2)
    pull_edge = np.exp(-(((X - P["door_x"][1]) / 0.04) ** 2)) * (part == 2) * smoothstep(0.08, 0.2, Zc) * \
        (1 - smoothstep(0.25, 0.33, Zc))
    top_front = smoothstep(0.30, 0.38, Zc) * smoothstep(-0.12, -0.2, Y) * (part == 1)
    bottom_edge = (1 - smoothstep(0.0, 0.06, Zc)) * (part == 1)
    jamb_lock = (np.abs(X - P["open_x"]) < 0.004) & (nrm[:, 0] < -0.9) & (Y < P["door_back"] + 0.001)

    wear_amount = np.where(Zm("HINGE"), 1.35, np.where(paint_ext, 1.0, np.where(paint_int, 0.35, 0.0)))
    wear_amount *= 1 + 0.9 * top_front + 0.7 * bottom_edge + 0.8 * pull_edge
    chip_noise = fbm(pos * 140.0, 4, 11)
    chip_field = convex * wear_amount * 0.95 + (chip_noise - 0.5) * 0.9 + 0.12 * jamb_lock
    chips = smoothstep(0.42, 0.47, chip_field)
    chip_rim = smoothstep(0.30, 0.42, chip_field) * (1 - chips)
    # few random paint chips on flat areas (knocks)
    knocks = smoothstep(0.83, 0.86, fbm(pos * 70.0, 3, 21)) * smoothstep(0.55, 0.75, n_mid) * paint_ext
    chips = np.maximum(chips, knocks * (part == 1))
    chip_rim = np.maximum(chip_rim, smoothstep(0.78, 0.83, fbm(pos * 70.0, 3, 21)) * smoothstep(0.55, 0.75, n_mid)
                          * paint_ext * (part == 1) * (1 - chips))
    chips *= painted
    chip_rim *= painted

    # ---------------- scratches -------------------------------------------------------------------
    # (a) swirl marks around the rotary handle (keys / rings / fingernails)
    swirl = np.zeros(M)
    sel = np.nonzero(near_handle | (Zm("ROSETTE") & front))[0]
    if len(sel):
        qa, qb = X[sel], Zc[sel]
        acc = np.zeros(len(sel))
        for k in range(150):
            cx = hx + RNG.normal(0, 0.006)
            cz = hz + RNG.normal(0, 0.006)
            rad = 0.031 + RNG.gamma(1.4, 0.012)
            a0 = RNG.uniform(-np.pi, np.pi)
            length = RNG.uniform(0.08, 0.75) * (1.0 if rad < 0.06 else 0.6)
            spiral = RNG.normal(0, 0.0025)            # slightly spiralling, not perfect circles
            w = RNG.uniform(0.00006, 0.0002)
            s = RNG.uniform(0.2, 0.85)
            dr = np.hypot(qa - cx, qb - cz)
            m = np.abs(dr - rad) < 0.004
            if not m.any():
                continue
            jj = np.nonzero(m)[0]
            ang = (np.arctan2(qb[jj] - cz, qa[jj] - cx) - a0 + np.pi) % (2 * np.pi) - np.pi
            t = ang / length
            inarc = (t >= 0) & (t <= 1)
            d = np.abs(dr[jj] - (rad + spiral * np.clip(t, 0, 1)))
            ww = np.maximum(w, 0.6 * texel[sel][jj])
            c = np.clip(1 - d / ww, 0, 1) * (w / ww) ** 0.35 * inarc * np.sin(np.pi * np.clip(t, 0, 1)) ** 0.8 * s
            acc[jj] = np.maximum(acc[jj], c)
        swirl[sel] = acc
        swirl *= smoothstep(0.125, 0.06, r_handle) * (1 - smoothstep(0.0, 1.0, 0))
    # (b) straight scratches: dense near the handle, some on the door, frame and top
    segs_front, segs_top, segs_side = [], [], []
    for k in range(170):
        if k < 110:     # near handle
            ang = RNG.uniform(0, np.pi)
            c = np.array([hx, hz]) + RNG.normal(0, 0.045, 2)
            ln = RNG.uniform(0.006, 0.035)
        else:           # anywhere on the front
            ang = RNG.normal(0, 0.5) if RNG.random() < 0.6 else RNG.uniform(0, np.pi)
            c = np.array([RNG.uniform(-0.21, 0.21), RNG.uniform(0.02, 0.36)])
            ln = RNG.uniform(0.01, 0.07)
        d = np.array([np.cos(ang), np.sin(ang)]) * ln / 2
        strength = RNG.uniform(0.3, 0.9) if k < 110 else RNG.uniform(0.12, 0.45)
        segs_front.append((*(c - d), *(c + d), RNG.uniform(0.00006, 0.0002), strength))
    for k in range(110):  # top: things dragged across, mostly left-right / front-back
        ang = RNG.normal(0, 0.25) + (np.pi / 2 if RNG.random() < 0.35 else 0)
        c = np.array([RNG.uniform(-0.22, 0.22), RNG.uniform(-0.2, 0.2)])
        ln = RNG.uniform(0.02, 0.12)
        d = np.array([np.cos(ang), np.sin(ang)]) * ln / 2
        segs_top.append((*(c - d), *(c + d), RNG.uniform(0.00006, 0.00022), RNG.uniform(0.15, 0.5)))
    for k in range(90):   # sides/back: mostly horizontal
        ang = RNG.normal(0, 0.15)
        c = np.array([RNG.uniform(-0.2, 0.2), RNG.uniform(0.01, 0.37)])
        ln = RNG.uniform(0.02, 0.1)
        d = np.array([np.cos(ang), np.sin(ang)]) * ln / 2
        segs_side.append((*(c - d), *(c + d), RNG.uniform(0.00006, 0.0002), RNG.uniform(0.1, 0.35)))
    scr = np.zeros(M)
    fr = front & (painted | Zm("ROSETTE", "HANDLE", "PLASTIC"))
    scr = np.maximum(scr, segment_lines(X, Zc, segs_front, texel, fr))
    scr = np.maximum(scr, segment_lines(X, Y, segs_top, texel, up & painted & (Zc > 0.37)))
    sidex = (np.abs(nrm[:, 0]) > 0.9) & painted & (part == 1) & (np.abs(X) > 0.2)
    scr = np.maximum(scr, segment_lines(Y, Zc, segs_side, texel, sidex))
    backy = (nrm[:, 1] > 0.9) & painted & (Y > 0.19)
    scr = np.maximum(scr, segment_lines(X, Zc, segs_side[:45], texel, backy))
    scratches = np.maximum(scr, swirl)

    # ---------------- painted surfaces ----------------------------------------------------------
    steel = srgb_to_lin([0.66, 0.665, 0.67])[None, :] * (0.85 + 0.2 * n_fine[:, None])
    rust = srgb_to_lin([0.36, 0.20, 0.12])[None, :] * (0.7 + 0.5 * n_fine[:, None])
    rusty = smoothstep(0.62, 0.75, fbm(pos * 90.0, 3, 31)) * chips * (0.4 + 0.6 * bottom_edge)
    pc = paint_col.copy()
    pc = lerp(pc, pc * 1.65 + 0.012, chip_rim * 0.8)                                  # chipped edge rim
    pc = lerp(pc, srgb_to_lin([0.44, 0.45, 0.46])[None, :] * (0.9 + 0.2 * n_fine[:, None]), np.clip(scratches * 0.85, 0, 1))
    pc = lerp(pc, steel, chips)
    pc = lerp(pc, rust, rusty)
    # dust on top-facing surfaces + grime in concave corners + finger grease near handle
    dust_col = srgb_to_lin([0.42, 0.40, 0.37])[None, :]
    dust_n = smoothstep(0.45, 0.8, 0.55 * n_mid + 0.45 * n_fine)
    dust = smoothstep(0.55, 0.95, nrm[:, 2]) * (0.04 + 0.10 * dust_n) * (part == 1) * (Zc > 0.3) * (1 - chips)
    dust += concave * 0.18 * smoothstep(0.3, 0.9, nrm[:, 2])
    pc = lerp(pc, dust_col, np.clip(dust, 0, 0.3))
    grime = np.clip(concave * 0.6 + (1 - ao_m) * 0.5, 0, 0.7)
    pc *= (1 - 0.45 * grime)[:, None]
    grease = (touch * 0.6 + pull_edge * 0.6) * smoothstep(0.35, 0.7, n_mid)
    pc *= (1 - 0.18 * grease)[:, None]
    pr = paint_rough.copy()
    pr = lerp(pr, 0.44, chip_rim * 0.7)
    pr = lerp(pr, 0.36 + 0.1 * n_fine, chips)
    pr = lerp(pr, 0.85, rusty)
    pr = lerp(pr, pr - 0.18, np.clip(scratches, 0, 1))
    pr = lerp(pr, 0.75, np.clip(dust * 2.0, 0, 1))
    pr -= 0.16 * np.clip(grease, 0, 1)
    pm = np.clip(chips * (1 - rusty) * 0.95 + scratches * 0.25, 0, 1)
    ph = 0.30 * (n_peel - 0.5) - 0.12 * chips - 0.08 * np.clip(scratches, 0, 1) + 0.03 * chip_rim
    ph += -1.0 * smoothstep(0.62, 0.8, fbm(pos * 14.0, 2, 41)) * smoothstep(0.88, 1.0, n_large) * (part == 1)  # dents

    m = painted
    base[m], rough[m], metal[m], height[m] = pc[m], pr[m], pm[m], ph[m]

    # ---------------- felt floor ------------------------------------------------------------------
    m = Zm("FELT")
    fib = fbm(pos[m] * np.array([2200.0, 2600.0, 2200.0]), 3, 51)
    felt = srgb_to_lin([0.17, 0.175, 0.19])[None, :] * (0.75 + 0.5 * fib[:, None]) * (0.9 + 0.2 * n_mid[m][:, None])
    lint = smoothstep(0.86, 0.9, fbm(pos[m] * 600.0, 2, 52))
    felt = lerp(felt, srgb_to_lin([0.4, 0.39, 0.37])[None, :], lint * 0.6)
    base[m] = felt * (0.65 + 0.35 * ao_m[m])[:, None]
    rough[m] = 0.93 + 0.05 * (fib - 0.5)
    metal[m] = 0
    height[m] = 0.3 * (fib - 0.5)

    # ---------------- zinc plated inner door plate (with screws) -----------------------------------
    m = Zm("ZINC")
    spang = vnoise(pos[m] * 160.0, 61)
    zc = srgb_to_lin([0.62, 0.64, 0.66])[None, :] * (0.96 + 0.05 * spang[:, None])
    whiterust = smoothstep(0.74, 0.84, fbm(pos[m] * 45, 3, 62)) * 0.15
    zc = lerp(zc, srgb_to_lin([0.78, 0.78, 0.76])[None, :], whiterust)
    zr = 0.42 + 0.05 * (spang - 0.5) + 0.2 * whiterust
    zh = 0.006 * (spang - 0.5)
    screws = Decal(-0.18, 0.18, 0.045, 0.335, ppm=12000)
    slots = Decal(-0.18, 0.18, 0.045, 0.335, ppm=12000)
    for sx, sz in ((-0.160, 0.065), (0.160, 0.065), (-0.160, 0.315), (0.160, 0.315), (0.0, 0.065), (0.0, 0.315)):
        screws.circle(sx, sz, 0.0042)
        slots.rect(sx - 0.0028, sz - 0.0004, sx + 0.0028, sz + 0.0004)
        slots.rect(sx - 0.0004, sz - 0.0028, sx + 0.0004, sz + 0.0028)
    plate_face = nrm[m, 1] > 0.9
    sh = screws.sample(X[m], Zc[m], 0.0003) * plate_face
    sl = slots.sample(X[m], Zc[m], 0.00015) * plate_face
    dome = sh
    zc = lerp(zc, srgb_to_lin([0.55, 0.56, 0.58])[None, :], sh)
    zc *= (1 - 0.6 * sl)[:, None]
    zr = lerp(zr, 0.32, sh)
    zh += 0.9 * dome - 0.6 * sl
    aof[m] *= 1 - 0.35 * smoothstep(0.0, 0.5, sh) * (1 - sh) - 0.5 * sl
    base[m], rough[m], metal[m], height[m] = zc * (0.8 + 0.2 * ao_m[m])[:, None], zr, 1.0, zh

    # ---------------- chrome parts (bolts, hinge pin caps) ----------------------------------------
    m = Zm("CHROME")
    base[m] = srgb_to_lin([0.80, 0.80, 0.80])[None, :] * (0.95 + 0.05 * n_fine[m][:, None])
    rough[m] = 0.16 + 0.12 * smoothstep(0.5, 0.8, n_mid[m])
    metal[m] = 1.0
    height[m] = 0.003 * (n_fine[m] - 0.5)

    # ---------------- black plastic: keypad bezel, battery box ------------------------------------
    m = Zm("PLASTIC")
    pl = srgb_to_lin([0.085, 0.085, 0.09])[None, :] * (0.9 + 0.2 * n_fine[m][:, None])
    scuff = np.clip(convex[m] * 0.8 + scratches[m] * 0.8, 0, 1)
    pl = lerp(pl, srgb_to_lin([0.22, 0.22, 0.23])[None, :], scuff * 0.6)
    pl *= (1 - 0.4 * concave[m])[:, None]
    pr_ = 0.45 + 0.06 * (n_mid[m] - 0.5) + 0.15 * scuff
    ph_ = 0.006 * (fbm(pos[m] * 1500.0, 2, 71) - 0.5)
    # LEDs above the display (red / green) and battery box label
    leds = Decal(kx - 0.04, kx + 0.04, kz + 0.04, kz + 0.055, ppm=20000)
    leds.circle(kx - 0.018, kz + 0.0485, 0.0013)
    ledg = Decal(kx - 0.04, kx + 0.04, kz + 0.04, kz + 0.055, ppm=20000)
    ledg.circle(kx + 0.018, kz + 0.0485, 0.0013)
    fface = nrm[m, 1] < -0.9
    lr = leds.sample(X[m], Zc[m], 0.0002) * fface
    lg = ledg.sample(X[m], Zc[m], 0.0002) * fface
    pl = lerp(pl, srgb_to_lin([0.55, 0.05, 0.03])[None, :], lr)
    pl = lerp(pl, srgb_to_lin([0.05, 0.45, 0.10])[None, :], lg)
    pr_ = lerp(pr_, 0.15, np.maximum(lr, lg))
    ph_ += 0.15 * np.maximum(lr, lg)
    # label on the battery cover: the surface faces +Y (inside), seen from behind -> mirrored X axis
    lab = Decal(-0.12, -0.06, 0.2025, 0.2875, ppm=20000)
    lab.text(-0.09, 0.255, "4 x AA", 0.006)
    lab.text(-0.09, 0.243, "1.5V", 0.004, bold=False)
    lab.rect(-0.114, 0.226, -0.066, 0.2265)
    bface = nrm[m, 1] > 0.9
    lt = lab.sample(-X[m], Zc[m], 0.00012) * bface
    pl = lerp(pl, srgb_to_lin([0.55, 0.55, 0.55])[None, :], lt * 0.8)
    ph_ -= 0.05 * lt
    # battery cover seam
    seam = Decal(0.06, 0.12, 0.2025, 0.2875, ppm=20000)
    seam.draw.rectangle(list(seam.px(0.064, 0.284)) + list(seam.px(0.116, 0.206)), outline=255, width=6)
    sm = seam.sample(X[m], Zc[m], 0.0001) * bface
    pl *= (1 - 0.7 * sm)[:, None]
    ph_ -= 0.3 * sm
    base[m], rough[m], metal[m], height[m] = pl, pr_, 0.0, ph_

    # ---------------- rubber buttons with printed digits -----------------------------------------
    m = Zm("RUBBER")
    rb = srgb_to_lin([0.13, 0.13, 0.135])[None, :] * (0.9 + 0.2 * n_fine[m][:, None])
    digits = Decal(kx - 0.0375, kx + 0.0375, kz - 0.0525, kz + 0.0525, ppm=30000)
    labels = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"]
    usage = {"1": 0.7, "2": 0.5, "5": 0.6, "8": 0.55, "0": 0.75, "#": 0.6, "3": 0.2, "4": 0.3, "6": 0.25,
             "7": 0.35, "9": 0.3, "*": 0.1}
    worn = Decal(kx - 0.0375, kx + 0.0375, kz - 0.0525, kz + 0.0525, ppm=30000)
    for i, s in enumerate(labels):
        row, col = divmod(i, 3)
        cx = kx + (col - 1) * 0.021
        cz = kz + 0.013 - row * 0.017
        digits.text(cx, cz, s, 0.0055)
        worn.rect(cx - 0.008, cz - 0.006, cx + 0.008, cz + 0.006, fill=int(255 * usage[s]))
    bf = nrm[m, 1] < -0.9
    dg = digits.sample(X[m], Zc[m], 0.00008) * bf
    wu = worn.sample(X[m], Zc[m], 0.0) * bf
    fade = 1 - wu * smoothstep(0.25, 0.75, fbm(pos[m] * 1800.0, 3, 81))
    rb = lerp(rb, srgb_to_lin([0.82, 0.82, 0.80])[None, :], dg * fade)
    # polished, slightly greasy centres of often used keys
    cdist = np.zeros(m.sum())
    rr = 0.55 + 0.1 * (n_fine[m] - 0.5) - 0.25 * wu * bf
    rr = lerp(rr, 0.5, dg * fade)
    base[m], rough[m], metal[m], height[m] = rb * (0.8 + 0.2 * ao_s[m])[:, None], rr, 0.0, \
        0.01 * (n_fine[m] - 0.5) + 0.02 * dg * fade + 0 * cdist

    # ---------------- display glass ---------------------------------------------------------------
    m = Zm("GLASS")
    gl = srgb_to_lin([0.035, 0.05, 0.045])[None, :] * np.ones((m.sum(), 1))
    seg_ = Decal(kx - 0.03, kx + 0.03, kz + 0.025, kz + 0.045, ppm=30000)
    for i in range(6):
        cx = kx - 0.0175 + i * 0.007
        seg_.rect(cx - 0.0022, kz + 0.0346, cx + 0.0022, kz + 0.0354)
    sg = seg_.sample(X[m], Zc[m], 0.00006) * (nrm[m, 1] < -0.9)
    gl = lerp(gl, srgb_to_lin([0.10, 0.14, 0.12])[None, :], sg)
    base[m], rough[m], metal[m], height[m] = gl, 0.06 + 0.1 * smoothstep(0.6, 0.9, n_mid[m]), 0.0, 0.0

    # ---------------- handle: satin chrome die-cast with brushing ----------------------------------
    m = Zm("HANDLE")
    br = fbm(pos[m] * np.array([60.0, 3000.0, 3000.0]), 2, 91)
    hc = srgb_to_lin([0.72, 0.72, 0.73])[None, :] * (0.92 + 0.12 * br[:, None])
    hc *= (1 - 0.5 * concave[m] - 0.25 * (1 - ao_s[m]))[:, None]
    hr = 0.27 + 0.08 * (br - 0.5) - 0.1 * convex[m] + 0.12 * smoothstep(0.55, 0.8, n_mid[m])
    smudge = smoothstep(0.45, 0.7, fbm(pos[m] * 120.0, 3, 92)) * 0.12
    base[m], rough[m], metal[m], height[m] = hc, hr + smudge, 1.0, 0.008 * (br - 0.5) - 0.05 * scratches[m]

    # ---------------- rosette: brushed stainless, circular brushing --------------------------------
    m = Zm("ROSETTE")
    rr_ = np.hypot(X[m] - hx, Zc[m] - hz)
    th = np.arctan2(Zc[m] - hz, X[m] - hx)
    circ = fbm(np.stack([rr_ * 5000.0, np.cos(th) * 3, np.sin(th) * 3], 1), 2, 93)
    rc = srgb_to_lin([0.62, 0.62, 0.63])[None, :] * (0.9 + 0.15 * circ[:, None])
    rc = lerp(rc, rc * 1.15, scratches[m])
    base[m] = rc * (1 - 0.35 * concave[m])[:, None]
    rough[m] = 0.32 + 0.08 * (circ - 0.5) - 0.12 * scratches[m]
    metal[m] = 1.0
    height[m] = 0.008 * (circ - 0.5) - 0.06 * scratches[m]

    # ---------------- nameplate -------------------------------------------------------------------
    m = Zm("ALU")
    np_ = Decal(-0.15, -0.09, 0.304, 0.322, ppm=30000)
    np_.text(-0.12, 0.3155, "VOID", 0.0062)
    np_.text(-0.12, 0.3082, "SECURITY  S-45", 0.0022, bold=False)
    np_.rect(-0.146, 0.3115, -0.094, 0.3118)
    eng = np_.sample(X[m], Zc[m], 0.00006) * (nrm[m, 1] < -0.9)
    ab = fbm(pos[m] * np.array([3000.0, 80.0, 3000.0]), 2, 95)
    al = srgb_to_lin([0.78, 0.78, 0.77])[None, :] * (0.9 + 0.12 * ab[:, None])
    al = lerp(al, srgb_to_lin([0.06, 0.06, 0.06])[None, :], eng)
    al *= (1 - 0.3 * concave[m])[:, None]
    base[m], rough[m] = al, lerp(0.33 + 0.06 * (ab - 0.5), 0.6, eng)
    metal[m] = 1 - eng
    height[m] = -0.12 * eng

    # ---------------- decals on painted parts: bolt receivers, anchor holes -----------------------
    holes = np.zeros(M)
    # bolt receivers in the jamb (lock side)
    m = jamb_lock
    for zb in (0.110, 0.270):
        d = np.hypot(Y - (P["door_front"] + P["swing_y"]) / 2, Zc - zb)
        holes = np.maximum(holes, m * smoothstep(0.0085, 0.0075, d))
    # anchoring holes: underside and back wall of the cavity
    under = (nrm[:, 2] < -0.9) & (Zc < 0.001) & (part == 1)
    back_in = (nrm[:, 1] < -0.9) & (Y > 0.1) & paint_int
    for sx in (-0.11, 0.11):
        holes = np.maximum(holes, under * smoothstep(0.0072, 0.0062, np.hypot(X - sx, Y - 0.05)))
        holes = np.maximum(holes, back_in * smoothstep(0.0072, 0.0062, np.hypot(X - sx, Zc - 0.12)))
    ring = smoothstep(0.0, 0.5, holes) * (1 - smoothstep(0.5, 1.0, holes))
    base = lerp(base, srgb_to_lin([0.02, 0.02, 0.02])[None, :], holes * 0.92)
    base = lerp(base, srgb_to_lin([0.45, 0.45, 0.46])[None, :], ring * 0.6)
    metal = np.maximum(metal, ring * 0.8)
    rough = lerp(rough, 0.7, holes)
    height -= 1.2 * holes
    aof *= 1 - 0.75 * holes

    # ---------------- hinge knuckles: a bit of oily dirt at the joint -----------------------------
    m = Zm("HINGE")
    for zc_ in P["hinge_zc"]:
        j = np.exp(-(((Zc[m] - zc_) / 0.003) ** 2))
        base[m] *= (1 - 0.5 * j)[:, None]
        rough[m] = lerp(rough[m], 0.35, j * 0.8)

    # ---------------- AO: combine with micro occlusion ---------------------------------------------
    aof = np.clip(aof * (0.75 + 0.25 * ao_s), 0, 1)

    rough = np.clip(rough, 0.04, 1.0)
    metal = np.clip(metal, 0, 1)
    base = np.clip(base, 0.0, 1.0)

    # ---------------- scatter, pad (nearest island texel) and save --------------------------------
    _, (iy, ix) = ndimage.distance_transform_edt(~cov, return_indices=True)

    def full(vals, ch):
        img = np.zeros((TEX * TEX, ch), np.float64)
        img[ii] = vals.reshape(M, ch)
        img = img.reshape(TEX, TEX, ch)
        img = img[iy, ix]
        return np.flipud(img)              # image row 0 = top

    def save(arr, name, mode="L"):
        a = np.clip(np.rint(arr * 255), 0, 255).astype(np.uint8)
        Image.fromarray(a[..., 0] if mode == "L" else a, mode).save(os.path.join(outdir, "textures", name),
                                                                    optimize=True)

    base_s = lin_to_srgb(full(base, 3))
    save(base_s, "VBI_SmallSafe_BaseColor.png", "RGB")
    save(full(rough, 1), "VBI_SmallSafe_Roughness.png")
    save(full(metal, 1), "VBI_SmallSafe_Metallic.png")
    save(full(aof, 1), "VBI_SmallSafe_AO.png")
    hfull = np.zeros(TEX * TEX)
    hfull[ii] = height
    hfull = hfull.reshape(TEX, TEX)[iy, ix]            # keep Blender row order for the bake
    np.save(os.path.join(work, "height_mm.npy"), hfull.astype(np.float32))
    np.savez_compressed(os.path.join(work, "compose_masks.npz"), chips=full(chips, 1)[..., 0].astype(np.float16),
                        scratches=full(scratches, 1)[..., 0].astype(np.float16),
                        cov=np.flipud(cov))
    # extra data for the DayZ conversion (linear values, image row order)
    np.savez_compressed(os.path.join(work, "pbr_linear.npz"), base=full(base, 3).astype(np.float32),
                        rough=full(rough, 1)[..., 0].astype(np.float32), metal=full(metal, 1)[..., 0].astype(np.float32),
                        ao=full(aof, 1)[..., 0].astype(np.float32), chips=full(chips, 1)[..., 0].astype(np.float32),
                        edge=full(convex, 1)[..., 0].astype(np.float32), up=full(nrm[:, 2], 1)[..., 0].astype(np.float32),
                        zpos=full(Zc, 1)[..., 0].astype(np.float32), cov=np.flipud(cov))
    print(f"done in {time.time() - t0:.1f}s; height range {height.min():.3f}..{height.max():.3f} mm")


if __name__ == "__main__":
    main()
