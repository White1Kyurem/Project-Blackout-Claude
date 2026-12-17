"""
VBI Small Safe - step 2: one shared UV layout for body, door and handle.

    python 02_uv_layout.py <work_dir>

* Smart UV project per part (hard-surface islands split at 50 deg)
* uniform texel density, then weighted: visible front/handle/keypad larger, bottom/back smaller
* packing with a 16 px (2K) margin, 90 deg rotations allowed
"""
import math
import os
import sys

import bpy  # noqa: E402
import bmesh
from mathutils import Vector

TEX = 2048
MARGIN_PX = int(os.environ.get("VBI_UV_MARGIN_PX", "8"))   # packer margin; resulting gap is ~2x


def islands_of(bm, uv):
    """face islands connected through edges whose UVs are continuous"""
    parent = {f.index: f.index for f in bm.faces}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for e in bm.edges:
        if len(e.link_loops) != 2:
            continue
        l1, l2 = e.link_loops
        # l1 goes v0->v1 on face1, l2 goes v1->v0 on face2
        a1, b1 = l1[uv].uv, l1.link_loop_next[uv].uv
        a2, b2 = l2.link_loop_next[uv].uv, l2[uv].uv
        if (a1 - a2).length < 1e-6 and (b1 - b2).length < 1e-6:
            ra, rb = find(l1.face.index), find(l2.face.index)
            if ra != rb:
                parent[ra] = rb
    groups = {}
    for f in bm.faces:
        groups.setdefault(find(f.index), []).append(f)
    return list(groups.values())


def weight_for(faces, zone_layer, mw):
    zones = {}
    nrm = Vector((0, 0, 0))
    ctr = Vector((0, 0, 0))
    area = 0.0
    for f in faces:
        a = f.calc_area()
        zones[f[zone_layer]] = zones.get(f[zone_layer], 0) + a
        nrm += (mw.to_3x3() @ f.normal) * a
        ctr += (mw @ f.calc_center_median()) * a
        area += a
    z = max(zones, key=zones.get)
    nrm = nrm.normalized() if nrm.length > 0 else nrm
    ctr = ctr / max(area, 1e-12)
    # zone ids see 01_build_model.py
    if z in (6, 7, 8):          # keypad plastic, buttons, display
        return 2.2 if ctr.y < -0.19 else 0.9   # battery box (inside) stays normal
    if z == 10:                 # nameplate
        return 2.2
    if z in (9, 12):            # handle, rosette
        return 1.6
    if z == 5:                  # chrome bolts/pins
        return 1.2
    if z == 11:                 # hinges
        return 1.4
    if z == 13:                 # door paint
        return 1.3 if nrm.y < -0.9 else 1.0
    if z in (2, 3):             # interior
        return 0.8
    if z == 4:                  # inner door plate
        return 0.85
    if z == 1:
        if nrm.z < -0.9 and ctr.z < 0.01:
            return 0.35         # underside
        if nrm.y > 0.9 and ctr.y > 0.19:
            return 0.75         # back side
        return 1.0
    return 1.0


def main():
    work = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else ".")
    lod = int(os.environ.get("VBI_LOD", "1"))
    bpy.ops.wm.open_mainfile(filepath=os.path.join(work, f"stage1_geometry_lod{lod}.blend"))
    parts = [bpy.data.objects[n] for n in ("SmallSafe_Body", "SmallSafe_Door", "SmallSafe_Handle")]
    for ob in bpy.data.objects:
        ob.select_set(False)
    for ob in parts:
        if not ob.data.uv_layers:
            ob.data.uv_layers.new(name="UVMap")
        ob.select_set(True)
    vl = bpy.context.view_layer
    vl.objects.active = parts[0]
    ts = bpy.context.scene.tool_settings
    ts.use_uv_select_sync = True

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(float(os.environ.get("VBI_UV_ANGLE", "60"))), island_margin=0.0, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode='OBJECT')

    # weighted texel density
    n_islands = 0
    for ob in parts:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        uv = bm.loops.layers.uv.active
        zl = bm.faces.layers.int["zone"]
        bm.faces.ensure_lookup_table()
        for faces in islands_of(bm, uv):
            n_islands += 1
            w = weight_for(faces, zl, ob.matrix_world)
            loops = [l for f in faces for l in f.loops]
            c = sum((l[uv].uv for l in loops), Vector((0, 0))) / len(loops)
            for l in loops:
                l[uv].uv = c + (l[uv].uv - c) * w
        bm.to_mesh(ob.data)
        bm.free()

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(udim_source='CLOSEST_UDIM', rotate=True, rotate_method='CARDINAL', scale=True,
                            merge_overlap=False, margin_method='FRACTION', margin=MARGIN_PX / TEX,
                            shape_method='CONCAVE')
    bpy.ops.object.mode_set(mode='OBJECT')
    out = os.path.join(work, f"stage2_uv_lod{lod}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("islands:", n_islands, "saved", out)


if __name__ == "__main__":
    main()
