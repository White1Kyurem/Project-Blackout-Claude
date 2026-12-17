"""
UV layout check: overlaps, islands outside 0..1, smallest gap between islands (pixels at 2K),
texel density per part. Writes a UV layout image.

    python check_uv.py <file.blend> [out_png]
"""
import sys

import bpy  # noqa: E402
import bmesh
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from importlib import import_module  # noqa: E402

islands_of = import_module("02_uv_layout").islands_of

TEX = 2048


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    blend = args[0]
    out_png = args[1] if len(args) > 1 else None
    bpy.ops.wm.open_mainfile(filepath=blend)
    parts = [bpy.data.objects[n] for n in ("SmallSafe_Body", "SmallSafe_Door", "SmallSafe_Handle")]
    count = np.zeros((TEX, TEX), np.int32)
    label = np.zeros((TEX, TEX), np.int32)
    lid = 0
    uv_min, uv_max = np.array([9.0, 9.0]), np.array([-9.0, -9.0])
    dens = {}
    layout = Image.new("RGB", (TEX, TEX), (30, 30, 30))
    ld = ImageDraw.Draw(layout)
    for ob in parts:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        uv = bm.loops.layers.uv.active
        a3 = a2 = 0.0
        for faces in islands_of(bm, uv):
            lid += 1
            polys = [[(l[uv].uv.x * TEX, (1 - l[uv].uv.y) * TEX) for l in f.loops] for f in faces]
            pts = np.array([p for poly in polys for p in poly])
            uv_min = np.minimum(uv_min, pts.min(0) / TEX)
            uv_max = np.maximum(uv_max, pts.max(0) / TEX)
            x0, y0 = np.floor(pts.min(0)).astype(int) - 2
            x1, y1 = np.ceil(pts.max(0)).astype(int) + 2
            x0, y0 = max(x0, 0), max(y0, 0)
            x1, y1 = min(x1, TEX), min(y1, TEX)
            m = Image.new("L", (x1 - x0, y1 - y0), 0)
            d = ImageDraw.Draw(m)
            for poly in polys:
                d.polygon([(x - x0, y - y0) for x, y in poly], fill=1)
            m = np.asarray(m).astype(bool)
            count[y0:y1, x0:x1] += m
            label[y0:y1, x0:x1][m] = lid
            col = tuple(int(c) for c in np.random.default_rng(lid).integers(60, 230, 3))
            for poly in polys:
                ld.polygon(poly, fill=col, outline=(255, 255, 255))
            for f in faces:
                a3 += f.calc_area()
                a2 += f.calc_area_uv(uv) if hasattr(f, "calc_area_uv") else 0
        dens[ob.name] = (a3, a2)
        bm.free()
    overlap = int((count > 1).sum())
    # smallest gap: grow labels one pixel per step, detect when two islands meet
    lab = label.copy()
    gap = None
    for step in range(1, 40):
        new = lab.copy()
        meet = np.zeros_like(lab, bool)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sh = np.roll(np.roll(lab, dy, 0), dx, 1)
            empty = new == 0
            new[empty & (sh > 0)] = sh[empty & (sh > 0)]
            meet |= (lab > 0) & (sh > 0) & (sh != lab)
        if meet.any():
            gap = 2 * (step - 1)
            break
        lab = new
    cover = (label > 0).mean()
    print(f"islands={lid} overlap_px={overlap} uv_bounds={uv_min.round(4)}..{uv_max.round(4)} "
          f"coverage={cover:.1%} min_gap_px~{gap}")
    for k, (a3, a2) in dens.items():
        if a2 > 0:
            print(f"  {k}: surface {a3 * 1e4:.0f} cm2, uv {a2:.4f} -> {np.sqrt(a2 * TEX * TEX / a3) / 100:.1f} px/cm (avg)")
    if out_png:
        layout.save(out_png)


if __name__ == "__main__":
    main()
