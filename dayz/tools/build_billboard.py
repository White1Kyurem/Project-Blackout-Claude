#!/usr/bin/env python3
"""Builds the PB_EventBillboard DayZ billboard: model, textures and preview files.

Run from anywhere:

    python3 dayz/tools/build_billboard.py
    python3 dayz/tools/build_billboard.py --poster path/to/other_poster.png --poster-name my_event

What it writes:

    dayz/PB_EventBillboard/data/pb_billboard.p3d        MLOD model (Object Builder / Addon Builder)
    dayz/PB_EventBillboard/data/<poster>_co.paa         poster texture (DXT1, 2048x1024)
    dayz/PB_EventBillboard/data/pb_billboard_metal_co.paa
    dayz/PB_EventBillboard/data/pb_billboard_concrete_co.paa
    dayz/source/textures/*.png                          the same textures as PNG (for ImageToPAA / editing)
    dayz/preview/pb_billboard.obj + .mtl                Wavefront copy of the visual LOD (Blender etc.)

Needs Python 3 with Pillow and NumPy. PAA mipmaps are LZO compressed when liblzo2 is installed
(as DayZ's ImageToPAA does); without it they are stored uncompressed, which the game also reads.

Coordinate system of the P3D: x = right, y = up, z = forward (left-handed, like Object Builder).
The origin is the ground point in the middle between the two legs. The front poster faces +z.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import io
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

DAYZ_DIR = Path(__file__).resolve().parents[1]
MOD_NAME = "PB_EventBillboard"
MOD_DIR = DAYZ_DIR / MOD_NAME
DATA_DIR = MOD_DIR / "data"
TEX_SRC_DIR = DAYZ_DIR / "source" / "textures"
PREVIEW_DIR = DAYZ_DIR / "preview"
PREFIX = MOD_NAME + "\\data\\"

# ---------------------------------------------------------------------------------------------
# Dimensions (metres)
# ---------------------------------------------------------------------------------------------
POSTER_W = 8.0          # visible poster width
POSTER_H = 4.5          # visible poster height (16:9)
POSTER_Y0 = 3.0         # height of the poster's lower edge above the ground
POSTER_Z = 0.15         # poster planes sit at z = +/-POSTER_Z (front / back)
FRAME = 0.18            # frame border width
FRAME_D = 0.18          # frame half depth (frame spans z = -FRAME_D .. +FRAME_D)
LEG_X = 2.6             # legs at x = +/-LEG_X
LEG_S = 0.30            # leg cross-section
METAL_TILE = 2.0        # metres per repeat of the metal texture
CONCRETE_TILE = 1.0     # metres per repeat of the concrete texture

X_IN = POSTER_W / 2                      # 4.00
X_OUT = X_IN + FRAME                     # 4.18
Y_TOP = POSTER_Y0 + POSTER_H             # 7.50
Y_FRAME_BOTTOM = POSTER_Y0 - FRAME       # 2.82
Y_FRAME_TOP = Y_TOP + FRAME              # 7.68
CAP_T = 0.07                             # rain cap thickness
CAP_O = 0.08                             # rain cap overhang
FOOT_TOP = 0.30                          # concrete footing top above ground

# LOD resolutions (special values understood by Object Builder and binarize)
RES_VISUAL = 1.0
RES_SHADOW = 10000.0
RES_GEOMETRY = 1.0e13
RES_VIEW_GEOMETRY = 6.0e15
RES_FIRE_GEOMETRY = 7.0e15

LENS_TEXTURE = "#(argb,8,8,3)color(0.92,0.9,0.82,1,CO)"


# ---------------------------------------------------------------------------------------------
# Small vector helpers
# ---------------------------------------------------------------------------------------------
def v(*c):
    return np.array(c, dtype=np.float64)


def unit(a):
    n = np.linalg.norm(a)
    return a / n if n > 0 else a


# ---------------------------------------------------------------------------------------------
# MLOD model
# ---------------------------------------------------------------------------------------------
@dataclass
class Face:
    points: list[int]
    uvs: list[tuple[float, float]]
    normal: int
    texture: str = ""
    material: str = ""


@dataclass
class Lod:
    resolution: float
    points: list[tuple[float, float, float]] = field(default_factory=list)
    normals: list[tuple[float, float, float]] = field(default_factory=list)
    faces: list[Face] = field(default_factory=list)
    selections: dict[str, tuple[set, set]] = field(default_factory=dict)
    sharp_edges: set = field(default_factory=set)
    properties: list[tuple[str, str]] = field(default_factory=list)
    mass: list[float] | None = None
    components: int = 0

    # -- building ------------------------------------------------------------------------------
    def add_point(self, p, mass=0.0):
        self.points.append(tuple(float(c) for c in p))
        if self.mass is not None:
            self.mass.append(float(mass))
        return len(self.points) - 1

    def select(self, names, points=(), faces=()):
        for name in names:
            pts, fcs = self.selections.setdefault(name, (set(), set()))
            pts.update(points)
            fcs.update(faces)

    def add_face(self, idx, pts, uvs, outward, texture="", material=""):
        """Adds a polygon. Points are reordered so the face is visible from `outward`.

        P3D faces are visible from the side where their points run clockwise. In the
        left-handed P3D frame that is the side the plain cross product (p1-p0)x(p2-p0)
        points to. Normals are stored pointing the other way, as Object Builder does.
        """
        p0, p1, p2 = (np.array(pts[i]) for i in range(3))
        if np.dot(np.cross(p1 - p0, p2 - p0), outward) < 0:
            idx = idx[::-1]
            uvs = uvs[::-1]
        n = unit(np.asarray(outward, dtype=np.float64))
        self.normals.append(tuple(float(c) for c in -n))
        self.faces.append(Face(list(idx), list(uvs), len(self.normals) - 1, texture, material))
        return len(self.faces) - 1

    # -- serialising ---------------------------------------------------------------------------
    def to_bytes(self) -> bytes:
        out = bytearray()
        out += b"P3DM"
        out += struct.pack("<6I", 0x1C, 0x100, len(self.points), len(self.normals), len(self.faces), 0)
        for p in self.points:
            out += struct.pack("<3fI", *p, 0)
        for n in self.normals:
            out += struct.pack("<3f", *n)
        for f in self.faces:
            out += struct.pack("<I", len(f.points))
            for i in range(4):
                if i < len(f.points):
                    out += struct.pack("<2I2f", f.points[i], f.normal, *f.uvs[i])
                else:
                    out += struct.pack("<2I2f", 0, 0, 0.0, 0.0)
            out += struct.pack("<I", 0)
            out += f.texture.encode("ascii") + b"\0"
            out += f.material.encode("ascii") + b"\0"

        out += b"TAGG"

        def tag(name, data):
            out.extend(b"\x01" + name.encode("ascii") + b"\0" + struct.pack("<I", len(data)) + data)

        if self.mass is not None:
            tag("#Mass#", struct.pack(f"<{len(self.mass)}f", *self.mass))
        if self.sharp_edges:
            edges = sorted(self.sharp_edges)
            tag("#SharpEdges#", b"".join(struct.pack("<2I", a, b) for a, b in edges))
        for name, (pts, fcs) in self.selections.items():
            data = bytearray(len(self.points) + len(self.faces))
            for i in pts:
                data[i] = 1
            for i in fcs:
                data[len(self.points) + i] = 1
            tag(name, bytes(data))
        for key, value in self.properties:
            tag("#Property#", key.encode("ascii").ljust(64, b"\0") + value.encode("ascii").ljust(64, b"\0"))
        if self.faces and any(f.texture for f in self.faces):
            uv = bytearray(struct.pack("<I", 0))
            for f in self.faces:
                for u, w in f.uvs:
                    uv += struct.pack("<2f", u, w)
            tag("#UVSet#", bytes(uv))
        out += b"\x01#EndOfFile#\0" + struct.pack("<I", 0)
        out += struct.pack("<f", self.resolution)
        return bytes(out)


def write_p3d(path: Path, lods: list[Lod]):
    data = bytearray(b"MLOD" + struct.pack("<2I", 0x101, len(lods)))
    for lod in lods:
        data += lod.to_bytes()
    path.write_bytes(bytes(data))


# Box faces: key -> the four corners (i, j, k) in a loop, and the axis/side of the face.
BOX_FACES = {
    "-a": [(0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)],
    "+a": [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)],
    "-b": [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)],
    "+b": [(0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)],
    "-c": [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)],
    "+c": [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
}


def add_box(lod: Lod, origin, a, b, c, *, texture="", material="", tile=1.0, selections=(),
            skip=(), face_override=None, triangulate=False, mass=0.0, component=False):
    """Adds a box spanned from `origin` by the (orthogonal) edge vectors a, b, c."""
    origin, a, b, c = (np.asarray(x, dtype=np.float64) for x in (origin, a, b, c))
    axes = {"a": a, "b": b, "c": c}
    corner = {}
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                corner[(i, j, k)] = origin + i * a + j * b + k * c
    centre = origin + (a + b + c) / 2
    idx = {key: lod.add_point(p, mass / 8.0) for key, p in corner.items()}
    point_ids = list(idx.values())
    face_ids = []
    for key, loop in BOX_FACES.items():
        if key in skip:
            continue
        pts = [corner[k] for k in loop]
        outward = (sum(pts) / 4) - centre
        # UV: project onto the two box axes spanning this face, world scale, v points down
        span = [axes[n] for n in "abc" if n != key[1]]
        span.sort(key=lambda e: abs(unit(e)[1]))           # most vertical axis last
        uhat, vhat = unit(span[0]), unit(span[1])
        if vhat[1] < 0:
            vhat = -vhat
        uvs = [(float(np.dot(p - origin, uhat) / tile), float(-np.dot(p - origin, vhat) / tile)) for p in pts]
        tex, mat = texture, material
        if face_override and key in face_override:
            tex, mat, uv_override = face_override[key]
            if uv_override is not None:
                uvs = uv_override
        ids = [idx[k] for k in loop]
        if triangulate:
            for tri in ((0, 1, 2), (0, 2, 3)):
                face_ids.append(lod.add_face([ids[t] for t in tri], [pts[t] for t in tri],
                                             [uvs[t] for t in tri], outward, tex, mat))
        else:
            face_ids.append(lod.add_face(ids, pts, uvs, outward, tex, mat))
    # every box edge is sharp (flat shading)
    for (i, j, k), p in idx.items():
        for d in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            n = (i + d[0], j + d[1], k + d[2])
            if n in idx:
                lod.sharp_edges.add(tuple(sorted((p, idx[n]))))
    names = list(selections)
    if component:
        lod.components += 1
        names.append(f"Component{lod.components:02d}")
    if names:
        lod.select(names, point_ids, face_ids)
    return point_ids, face_ids


def aabb(lod, x0, x1, y0, y1, z0, z1, **kw):
    return add_box(lod, (x0, y0, z0), (x1 - x0, 0, 0), (0, y1 - y0, 0), (0, 0, z1 - z0), **kw)


def beam(lod, p0, p1, width, depth, up=(0, 0, 1), **kw):
    """A box of width x depth cross-section running from p0 to p1."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    axis = p1 - p0
    d = unit(np.cross(axis, up))            # width direction
    e = unit(np.cross(d, axis))             # depth direction
    origin = p0 - d * width / 2 - e * depth / 2
    return add_box(lod, origin, d * width, axis, e * depth, **kw)


# ---------------------------------------------------------------------------------------------
# The billboard
# ---------------------------------------------------------------------------------------------
def build_visual(poster_tex, poster_mat, metal_tex, metal_mat, conc_tex, conc_mat) -> Lod:
    lod = Lod(RES_VISUAL)
    metal = dict(texture=metal_tex, material=metal_mat, tile=METAL_TILE)
    concrete = dict(texture=conc_tex, material=conc_mat, tile=CONCRETE_TILE)

    # Poster faces (hidden selections "poster_front" / "poster_back")
    for side, name in ((1, "poster_front"), (-1, "poster_back")):
        z = side * POSTER_Z
        # Seen from its own side, the viewer's left is +x for the front and -x for the back.
        left, right = (X_IN, -X_IN) if side > 0 else (-X_IN, X_IN)
        pts = [v(left, Y_TOP, z), v(right, Y_TOP, z), v(right, POSTER_Y0, z), v(left, POSTER_Y0, z)]
        uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        ids = [lod.add_point(p) for p in pts]
        f = lod.add_face(ids, pts, uvs, v(0, 0, side), poster_tex, poster_mat)
        for i in range(4):
            lod.sharp_edges.add(tuple(sorted((ids[i], ids[(i + 1) % 4]))))
        lod.select([name, "poster"], ids, [f])

    # Frame around the poster
    fr = dict(selections=("frame",), **metal)
    aabb(lod, -X_OUT, X_OUT, Y_TOP, Y_FRAME_TOP, -FRAME_D, FRAME_D, **fr)
    aabb(lod, -X_OUT, X_OUT, Y_FRAME_BOTTOM, POSTER_Y0, -FRAME_D, FRAME_D, **fr)
    aabb(lod, -X_OUT, -X_IN, POSTER_Y0, Y_TOP, -FRAME_D, FRAME_D, **fr)
    aabb(lod, X_IN, X_OUT, POSTER_Y0, Y_TOP, -FRAME_D, FRAME_D, **fr)
    # Rain cap on top
    aabb(lod, -X_OUT - CAP_O, X_OUT + CAP_O, Y_FRAME_TOP, Y_FRAME_TOP + CAP_T,
         -FRAME_D - CAP_O, FRAME_D + CAP_O, **fr)

    # Legs, mounting plates, concrete footings
    for sx in (-1, 1):
        x = sx * LEG_X
        aabb(lod, x - LEG_S / 2, x + LEG_S / 2, FOOT_TOP - 0.05, Y_FRAME_BOTTOM - 0.08,
             -LEG_S / 2, LEG_S / 2, selections=("legs",), skip=("-b",), **metal)
        aabb(lod, x - 0.30, x + 0.30, Y_FRAME_BOTTOM - 0.08, Y_FRAME_BOTTOM,
             -0.22, 0.22, selections=("legs",), **metal)
        aabb(lod, x - 0.5, x + 0.5, -0.45, FOOT_TOP, -0.5, 0.5,
             selections=("footings",), skip=("-b",), **concrete)

    # Bracing between the legs: two struts and an X
    xi = LEG_X - LEG_S / 2
    for y in (0.9, 2.45):
        aabb(lod, -xi, xi, y - 0.06, y + 0.06, -0.06, 0.06, selections=("bracing",), **metal)
    for zoff, (ya, yb) in ((0.045, (0.96, 2.39)), (-0.045, (2.39, 0.96))):
        beam(lod, (-xi, ya, zoff), (xi, yb, zoff), 0.07, 0.07, up=(0, 0, 1),
             selections=("bracing",), **metal)

    # Flood lights above the poster, three on each side
    centre_target_y = POSTER_Y0 + POSTER_H * 0.45
    for side in (1, -1):
        for x in (-2.7, 0.0, 2.7):
            s = v(x, Y_FRAME_TOP + CAP_T - 0.02, side * (FRAME_D + 0.02))
            e = v(x, Y_FRAME_TOP + 0.36, side * 1.02)
            beam(lod, s, e, 0.06, 0.06, up=(1, 0, 0), selections=("lights",), **metal)
            head = v(x, Y_FRAME_TOP + 0.30, side * 1.12)
            n = unit(v(0, centre_target_y - head[1], side * POSTER_Z - head[2]))   # lens normal
            ax = v(1, 0, 0)
            ab = unit(np.cross(n, ax))
            a_vec, b_vec, c_vec = ax * 0.62, ab * 0.34, n * 0.13
            origin = head - a_vec / 2 - b_vec / 2 - c_vec / 2
            add_box(lod, origin, a_vec, b_vec, c_vec, selections=("lights",),
                    face_override={"+c": (LENS_TEXTURE, metal_mat, [(0, 0), (1, 0), (1, 1), (0, 1)])},
                    **metal)
    return lod


def build_collision(resolution, *, mass=False, fire=False, properties=()) -> Lod:
    lod = Lod(resolution, mass=[] if mass else None)
    lod.properties = list(properties)
    tri = dict(triangulate=True, component=True)
    for sx in (-1, 1):
        x = sx * LEG_X
        aabb(lod, x - 0.5, x + 0.5, -0.45, FOOT_TOP, -0.5, 0.5, mass=900.0, **tri)
        aabb(lod, x - LEG_S / 2, x + LEG_S / 2, FOOT_TOP, Y_FRAME_BOTTOM, -LEG_S / 2, LEG_S / 2,
             mass=180.0, **tri)
    aabb(lod, -X_OUT, X_OUT, Y_FRAME_BOTTOM, Y_FRAME_TOP + CAP_T, -FRAME_D, FRAME_D, mass=700.0, **tri)
    if fire:
        xi = LEG_X - LEG_S / 2
        for y in (0.9, 2.45):
            aabb(lod, -xi, xi, y - 0.06, y + 0.06, -0.06, 0.06, **tri)
        for zoff, (ya, yb) in ((0.045, (0.96, 2.39)), (-0.045, (2.39, 0.96))):
            beam(lod, (-xi, ya, zoff), (xi, yb, zoff), 0.07, 0.07, up=(0, 0, 1), **tri)
    return lod


def build_shadow() -> Lod:
    lod = Lod(RES_SHADOW)
    tri = dict(triangulate=True)
    for sx in (-1, 1):
        x = sx * LEG_X
        aabb(lod, x - LEG_S / 2, x + LEG_S / 2, FOOT_TOP - 0.05, Y_FRAME_BOTTOM, -LEG_S / 2, LEG_S / 2, **tri)
        aabb(lod, x - 0.5, x + 0.5, -0.45, FOOT_TOP, -0.5, 0.5, **tri)
    aabb(lod, -X_OUT, X_OUT, Y_FRAME_BOTTOM, Y_FRAME_TOP + CAP_T, -FRAME_D, FRAME_D, **tri)
    xi = LEG_X - LEG_S / 2
    for y in (0.9, 2.45):
        aabb(lod, -xi, xi, y - 0.06, y + 0.06, -0.06, 0.06, **tri)
    return lod


# ---------------------------------------------------------------------------------------------
# Textures
# ---------------------------------------------------------------------------------------------
def periodic_noise(size, sigma_x, sigma_y, rng):
    """Gaussian-filtered white noise. Filtering in the frequency domain makes it tile seamlessly."""
    white = rng.standard_normal((size, size))
    fy = np.fft.fftfreq(size)[:, None]
    fx = np.fft.fftfreq(size)[None, :]
    filt = np.exp(-2 * np.pi ** 2 * ((sigma_x * fx) ** 2 + (sigma_y * fy) ** 2))
    out = np.real(np.fft.ifft2(np.fft.fft2(white) * filt))
    out -= out.mean()
    return out / (out.std() + 1e-12)


def fractal(size, sigmas, rng, aspect=1.0):
    total = np.zeros((size, size))
    weight = 0.0
    for s, w in sigmas:
        total += w * periodic_noise(size, s, s * aspect, rng)
        weight += w * w
    return total / math.sqrt(weight)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def to_image(rgb):
    return Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")


def wrap_lines(size, count, rng, length, width):
    """Random short scratches, drawn with wrap-around so the texture still tiles."""
    img = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(img)
    for _ in range(count):
        x, y = rng.uniform(0, size, 2)
        ang = rng.uniform(0, math.pi) if rng.random() < 0.4 else rng.normal(0, 0.25)
        ln = rng.uniform(*length)
        dx, dy = math.cos(ang) * ln, math.sin(ang) * ln
        shade = int(rng.uniform(90, 230))
        for ox in (-size, 0, size):
            for oy in (-size, 0, size):
                draw.line((x + ox, y + oy, x + dx + ox, y + dy + oy), fill=shade, width=width)
    return np.asarray(img.filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float64) / 255.0


def make_metal(size=1024, seed=7):
    rng = np.random.default_rng(seed)
    base = np.array([0.175, 0.178, 0.19])
    var = fractal(size, [(96, 1.0), (40, 0.6), (14, 0.35)], rng)
    grain = periodic_noise(size, 0.8, 0.8, rng)
    streak = periodic_noise(size, 2.5, 70, rng)
    rust_n = fractal(size, [(28, 1.0), (9, 0.5), (3, 0.25)], rng)
    rgb = base[None, None, :] * (1 + 0.10 * var[..., None] + 0.035 * grain[..., None])
    # vertical grime runs
    grime = smoothstep(0.6, 2.2, streak)[..., None]
    rgb = rgb * (1 - 0.28 * grime) + np.array([0.10, 0.085, 0.07]) * 0.28 * grime
    # rust patches
    rust = (smoothstep(1.55, 2.4, rust_n) * 0.85)[..., None]
    rust_col = np.array([0.33, 0.17, 0.08]) * (1 + 0.25 * grain[..., None])
    rgb = rgb * (1 - rust) + rust_col * rust
    # scratches showing bare steel
    scr = wrap_lines(size, 160, rng, (8, 60), 1)[..., None]
    rgb = rgb * (1 - 0.55 * scr) + np.array([0.48, 0.48, 0.49]) * 0.55 * scr
    return to_image(rgb)


def make_concrete(size=512, seed=11):
    rng = np.random.default_rng(seed)
    base = np.array([0.53, 0.52, 0.49])
    var = fractal(size, [(64, 1.0), (24, 0.7), (8, 0.4), (2, 0.25)], rng)
    fine = periodic_noise(size, 0.7, 0.7, rng)
    stain = fractal(size, [(40, 1.0), (12, 0.4)], rng)
    rgb = base[None, None, :] * (1 + 0.09 * var[..., None] + 0.05 * fine[..., None])
    dark = smoothstep(0.8, 2.2, stain)[..., None] * 0.35
    rgb = rgb * (1 - dark) + np.array([0.28, 0.27, 0.24]) * dark
    pores = (rng.random((size, size)) < 0.004).astype(np.float64)
    pores = np.asarray(Image.fromarray((pores * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7)),
                       dtype=np.float64) / 255.0
    rgb = rgb * (1 - 0.8 * np.clip(pores * 4, 0, 1))[..., None]
    return to_image(rgb)


def make_poster(src: Path, size=(2048, 1024)):
    img = Image.open(src).convert("RGB")
    return img.resize(size, Image.LANCZOS)


# ---------------------------------------------------------------------------------------------
# PAA writer (DXT1)
# ---------------------------------------------------------------------------------------------
class Lzo:
    def __init__(self):
        name = ctypes.util.find_library("lzo2") or "liblzo2.so.2"
        try:
            self.lib = ctypes.CDLL(name)
        except OSError:
            self.lib = None
            return
        self.lib.lzo1x_1_compress.argtypes = [ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p,
                                              ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
        self.lib.lzo1x_decompress_safe.argtypes = [ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p,
                                                   ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
        self.work = ctypes.create_string_buffer(16384 * ctypes.sizeof(ctypes.c_void_p))

    def compress(self, data: bytes) -> bytes | None:
        if self.lib is None:
            return None
        dst = ctypes.create_string_buffer(len(data) + len(data) // 16 + 64 + 3)
        dst_len = ctypes.c_ulong(len(dst))
        if self.lib.lzo1x_1_compress(data, len(data), dst, ctypes.byref(dst_len), self.work) != 0:
            return None
        packed = dst.raw[:dst_len.value]
        # round trip check
        back = ctypes.create_string_buffer(len(data))
        back_len = ctypes.c_ulong(len(data))
        if (self.lib.lzo1x_decompress_safe(packed, len(packed), back, ctypes.byref(back_len), None) != 0
                or back.raw[:back_len.value] != data):
            return None
        return packed


def dxt1(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="DDS", pixel_format="DXT1")
    raw = buf.getvalue()
    assert raw[:4] == b"DDS " and raw[84:88] == b"DXT1"
    size = max(1, (img.width + 3) // 4) * max(1, (img.height + 3) // 4) * 8
    data = raw[128:128 + size]
    assert len(data) == size
    return data


def write_paa(path: Path, img: Image.Image, lzo: Lzo):
    img = img.convert("RGB")
    w, h = img.size
    assert w & (w - 1) == 0 and h & (h - 1) == 0, "PAA textures need power-of-two sizes"
    levels = []
    while True:
        level = img if (w, h) == img.size else img.resize((w, h), Image.LANCZOS)
        levels.append((w, h, dxt1(level)))
        if w <= 4 or h <= 4:
            break
        w, h = w // 2, h // 2

    mips = []
    for w, h, data in levels:
        packed = lzo.compress(data) if w > 128 else None
        if packed is not None and len(packed) < len(data):
            mips.append((w | 0x8000, h, packed))
        else:
            mips.append((w, h, data))

    avg = np.asarray(img, dtype=np.float64).reshape(-1, 3).mean(axis=0)
    r, g, b = (int(round(c)) for c in avg)
    taggs = [(b"GGATCGVA", bytes((b, g, r, 255))), (b"GGATCXAM", b"\xff\xff\xff\xff")]
    header = struct.pack("<H", 0xFF01)
    for name, data in taggs:
        header += name + struct.pack("<I", len(data)) + data
    offset = len(header) + 8 + 4 + 64 + 2
    offsets = []
    for _w, _h, data in mips:
        offsets.append(offset)
        offset += 2 + 2 + 3 + len(data)
    offsets += [0] * (16 - len(offsets))
    out = bytearray(header)
    out += b"GGATSFFO" + struct.pack("<I", 64) + struct.pack("<16I", *offsets)
    out += struct.pack("<H", 0)  # no palette
    for w, h, data in mips:
        out += struct.pack("<HH", w, h) + len(data).to_bytes(3, "little") + data
    out += b"\0" * 6
    path.write_bytes(bytes(out))
    return len(mips), any(m[0] & 0x8000 for m in mips)


# ---------------------------------------------------------------------------------------------
# Wavefront export of the visual LOD (Blender / other tools; y-up, right-handed)
# ---------------------------------------------------------------------------------------------
def write_obj(path: Path, lod: Lod, tex_files: dict[str, str]):
    mtl_names = {}
    lines = [f"mtllib {path.with_suffix('.mtl').name}", "o pb_billboard"]
    for x, y, z in lod.points:
        lines.append(f"v {x:.5f} {y:.5f} {-z:.5f}")        # left-handed -> right-handed
    uv_index = 0
    current = None
    body = []
    for f in lod.faces:
        mname = mtl_names.setdefault(f.texture, f"mat{len(mtl_names)}")
        if mname != current:
            body.append(f"usemtl {mname}")
            current = mname
        refs = []
        for (u, w) in f.uvs:
            lines.append(f"vt {u:.5f} {1.0 - w:.5f}")
            uv_index += 1
            refs.append(uv_index)
        # P3D faces are clockwise; OBJ faces are counter-clockwise
        body.append("f " + " ".join(f"{p + 1}/{t}" for p, t in reversed(list(zip(f.points, refs)))))
    path.write_text("\n".join(lines + body) + "\n")
    mtl = []
    for tex, name in mtl_names.items():
        mtl += [f"newmtl {name}", "Kd 1 1 1", "Ka 0 0 0", "Ks 0.05 0.05 0.05"]
        if tex in tex_files:
            mtl.append(f"map_Kd {tex_files[tex]}")
        else:
            mtl[-3] = "Kd 0.92 0.90 0.82"
        mtl.append("")
    path.with_suffix(".mtl").write_text("\n".join(mtl))


# ---------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--poster", type=Path, default=DAYZ_DIR / "source" / "davids_deathmatch_poster.png",
                    help="poster image (any size; it is fitted to the 16:9 board)")
    ap.add_argument("--poster-name", default="dd_poster",
                    help="texture name for the poster (written as <name>_co.paa)")
    ap.add_argument("--texture-only", action="store_true",
                    help="only write the poster texture (for a new event); leave the model as it is")
    args = ap.parse_args()

    for d in (DATA_DIR, TEX_SRC_DIR, PREVIEW_DIR):
        d.mkdir(parents=True, exist_ok=True)

    poster_name = args.poster_name + "_co"
    if args.texture_only:
        img = make_poster(args.poster)
        img.save(TEX_SRC_DIR / f"{poster_name}.png", optimize=True)
        count, packed = write_paa(DATA_DIR / f"{poster_name}.paa", img, Lzo())
        print(f"{poster_name}.paa  {img.width}x{img.height}  {count} mipmaps  {'LZO' if packed else 'raw'}")
        print(f'config.cpp texture path: "{PREFIX}{poster_name}.paa"')
        return
    textures = {
        poster_name: make_poster(args.poster),
        "pb_billboard_metal_co": make_metal(),
        "pb_billboard_concrete_co": make_concrete(),
    }
    lzo = Lzo()
    for name, img in textures.items():
        img.save(TEX_SRC_DIR / f"{name}.png", optimize=True)
        count, packed = write_paa(DATA_DIR / f"{name}.paa", img, lzo)
        print(f"{name}.paa  {img.width}x{img.height}  {count} mipmaps  {'LZO' if packed else 'raw'}")

    poster_tex = PREFIX + poster_name + ".paa"
    metal_tex = PREFIX + "pb_billboard_metal_co.paa"
    conc_tex = PREFIX + "pb_billboard_concrete_co.paa"
    visual = build_visual(poster_tex, PREFIX + "pb_billboard_poster.rvmat",
                          metal_tex, PREFIX + "pb_billboard_metal.rvmat",
                          conc_tex, PREFIX + "pb_billboard_concrete.rvmat")
    geometry = build_collision(RES_GEOMETRY, mass=True,
                               properties=[("autocenter", "0"), ("class", "house")])
    view_geo = build_collision(RES_VIEW_GEOMETRY)
    fire_geo = build_collision(RES_FIRE_GEOMETRY, fire=True)
    shadow = build_shadow()
    lods = [visual, shadow, geometry, view_geo, fire_geo]
    write_p3d(DATA_DIR / "pb_billboard.p3d", lods)
    for lod in lods:
        print(f"LOD {lod.resolution:g}: {len(lod.points)} points, {len(lod.faces)} faces, "
              f"selections: {', '.join(lod.selections) or '-'}")

    rel = Path("..") / "source" / "textures"
    write_obj(PREVIEW_DIR / "pb_billboard.obj", visual, {
        poster_tex: (rel / f"{poster_name}.png").as_posix(),
        metal_tex: (rel / "pb_billboard_metal_co.png").as_posix(),
        conc_tex: (rel / "pb_billboard_concrete_co.png").as_posix(),
    })
    print("done")


if __name__ == "__main__":
    main()
