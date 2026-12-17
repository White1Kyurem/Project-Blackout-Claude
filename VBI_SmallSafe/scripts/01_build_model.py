"""
VBI Small Safe - step 1: geometry, collision, pivots and shared UV layout.

Run (Blender in background mode or bpy module):
    blender -b -P 01_build_model.py -- <work_dir>
    python 01_build_model.py <work_dir>          (with the "bpy" pip module)

Units: metres. Blender axes: X right, Y back, Z up. The door faces -Y (Blender "Front" view).
Origin of the safe: centre of the underside (0, 0, 0).
"""
import math
import os
import sys

import bpy  # noqa: E402  (must come before bmesh when using the bpy pip module)
import bmesh
from mathutils import Matrix, Vector

# ---------------------------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------------------------
W, D, H = 0.45, 0.40, 0.38            # outer size
FRONT, BACK = -D / 2, D / 2
FRAME = 0.030                           # front frame width around the door opening
OPEN_X = W / 2 - FRAME                  # opening half width (0.195)
OPEN_Z0, OPEN_Z1 = FRAME, H - FRAME     # opening bottom/top (0.03 .. 0.35)
JAMB = 0.045                            # door thickness / depth of the jamb
BACK_WALL = 0.030
GAP = 0.002                             # gap between door and jamb
CHAMFER_OUT = 0.003
CHAMFER_RIM = 0.002

DOOR_X0, DOOR_X1 = -OPEN_X + GAP, OPEN_X - GAP
DOOR_Z0, DOOR_Z1 = OPEN_Z0 + GAP, OPEN_Z1 - GAP
DOOR_FRONT = FRONT + 0.0005             # door sits 0.5 mm behind the frame face
DOOR_BACK = FRONT + JAMB                # -0.155

HINGE_X = -OPEN_X                       # hinge axis: vertical line at the left edge of the opening ...
HINGE_Y = FRONT - 0.007                 # ... 7 mm in front of the front face
HINGE_R = 0.006
HINGE_ZC = (0.090, 0.290)               # centres of the two hinges
DOOR_PIVOT = Vector((HINGE_X, HINGE_Y, (DOOR_Z0 + DOOR_Z1) / 2))

# swing bevel on the lock edge: the hinge line sits in front of the door, so the rear corner of the
# lock edge would sweep through the jamb while the door starts to open. The rear part of the lock-side
# face (behind SWING_Y) is therefore angled back by SWING_IN (stepped edge as on real safe doors).
SWING_Y = -0.179
SWING_IN = 0.0025

HANDLE_C = Vector((0.085, DOOR_FRONT, 0.135))   # handle rotation centre on the door face, axis = Y
KEYPAD_C = Vector((0.085, DOOR_FRONT, 0.245))

# zone ids (face attribute "zone") - used for texturing
Z = dict(PAINT_EXT=1, PAINT_INT=2, FELT=3, ZINC=4, CHROME=5, PLASTIC=6, RUBBER=7, GLASS=8,
         HANDLE=9, ALU=10, HINGE=11, ROSETTE=12, DOOR_PAINT=13)

LOD = int(os.environ.get("VBI_LOD", "1"))   # 1 = full detail, 2 = reduced, 3 = very low


def seg(n):
    """cylinder segment count per LOD"""
    return {1: n, 2: max(8, n // 2), 3: 6}[LOD]


# ---------------------------------------------------------------------------------------------
# bmesh helpers
# ---------------------------------------------------------------------------------------------
class Builder:
    def __init__(self):
        self.bm = bmesh.new()
        self.zone = self.bm.faces.layers.int.new("zone")

    def snapshot(self):
        return set(self.bm.faces)

    def tag_new(self, before, zone, smooth=False):
        new = [f for f in self.bm.faces if f not in before]
        for f in new:
            f[self.zone] = zone
            f.smooth = smooth
        return new

    def box(self, x0, x1, y0, y1, z0, z1, zone, drop=(), bevel=0.0, bevel_pred=None, bevel_seg=1):
        """axis aligned box. drop: faces to delete, given as '-x','+x','-y','+y','-z','+z'."""
        before = self.snapshot()
        res = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = res["verts"]
        c = Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
        s = Vector((x1 - x0, y1 - y0, z1 - z0))
        for v in verts:
            v.co = Vector((c.x + v.co.x * s.x, c.y + v.co.y * s.y, c.z + v.co.z * s.z))
        faces = self.tag_new(before, zone)
        self.bm.normal_update()
        if bevel > 0:
            edges = set()
            for f in faces:
                for e in f.edges:
                    if bevel_pred is None or bevel_pred(e, (x0, x1, y0, y1, z0, z1)):
                        edges.add(e)
            if edges:
                bmesh.ops.bevel(self.bm, geom=list(edges), offset=bevel, offset_type='OFFSET',
                                segments=bevel_seg, profile=0.5, affect='EDGES', clamp_overlap=True)
                faces = self.tag_new(before, zone)
        self.bm.normal_update()
        kill = []
        for f in self.bm.faces:
            if f in before:
                continue
            n = f.normal
            fc = f.calc_center_median()
            for d in drop:
                ax = "xyz".index(d[1])
                sign = 1 if d[0] == "+" else -1
                lim = (x0, x1, y0, y1, z0, z1)[ax * 2 + (1 if sign > 0 else 0)]
                if n[ax] * sign > 0.99 and abs(fc[ax] - lim) < 1e-5:
                    kill.append(f)
        if kill:
            bmesh.ops.delete(self.bm, geom=kill, context='FACES_ONLY')
        return [f for f in self.bm.faces if f not in before]

    def cylinder(self, center, axis, radius, length, segments, zone, cap_start=True, cap_end=True,
                 cap_zone=None, chamfer_end=0.0):
        """cylinder from center along +axis by length. axis in 'X','Y','Z' or '-Y' etc."""
        before = self.snapshot()
        res = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segments,
                                    radius1=radius, radius2=radius, depth=length)
        verts = res["verts"]
        # create_cone builds along Z, centred at origin -> move so that it starts at 0
        sign = -1 if axis.startswith("-") else 1
        a = axis[-1]
        if a == "Z":
            rot = Matrix.Identity(3)
        elif a == "X":
            rot = Matrix.Rotation(math.radians(90), 3, "Y")
        else:
            rot = Matrix.Rotation(math.radians(-90), 3, "X")
        if sign < 0:
            rot = rot @ Matrix.Rotation(math.radians(180), 3, "X")
        for v in verts:
            p = v.co.copy()
            p.z += length / 2
            v.co = rot @ p + Vector(center)
        new = self.tag_new(before, zone)
        self.bm.normal_update()
        dirv = rot @ Vector((0, 0, 1))
        start_cap = end_cap = None
        for f in new:
            if len(f.verts) == segments:
                if f.normal.dot(dirv) > 0.99:
                    end_cap = f
                elif f.normal.dot(dirv) < -0.99:
                    start_cap = f
        for f in new:
            if f not in (start_cap, end_cap):
                f.smooth = True
        if cap_zone is not None:
            for f in (start_cap, end_cap):
                if f is not None:
                    f[self.zone] = cap_zone
        if chamfer_end > 0 and end_cap is not None and LOD == 1:
            b2 = self.snapshot()
            bmesh.ops.bevel(self.bm, geom=list(end_cap.edges), offset=chamfer_end, offset_type='OFFSET',
                            segments=1, profile=0.5, affect='EDGES', clamp_overlap=True)
            for f in self.bm.faces:
                if f not in b2:
                    f[self.zone] = cap_zone if cap_zone is not None else zone
                    f.smooth = False
        kill = []
        if not cap_start and start_cap is not None and start_cap.is_valid:
            kill.append(start_cap)
        if not cap_end and end_cap is not None and end_cap.is_valid:
            kill.append(end_cap)
        if kill:
            bmesh.ops.delete(self.bm, geom=kill, context='FACES_ONLY')
        return [f for f in self.bm.faces if f not in before]

    def to_object(self, name, origin=Vector((0, 0, 0)), collection=None):
        bm = self.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        for v in bm.verts:
            v.co -= origin
        bm.normal_update()
        # sharp edges: everything with an angle > 35 deg and every flat/smooth border
        for e in bm.edges:
            if len(e.link_faces) == 2:
                f1, f2 = e.link_faces
                ang = f1.normal.angle(f2.normal, 0.0)
                e.smooth = not (ang > math.radians(35) or (f1.smooth != f2.smooth)
                                or f1[self.zone] != f2[self.zone])
            else:
                e.smooth = False
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        ob.location = origin
        return ob


def front_pred_y(y_front):
    """bevel only edges lying in the front plane"""
    def p(e, b):
        return all(abs(v.co.y - y_front) < 1e-6 for v in e.verts)
    return p


# ---------------------------------------------------------------------------------------------
# Body
# ---------------------------------------------------------------------------------------------
def build_body():
    B = Builder()
    bm = B.bm
    # outer shell
    before = B.snapshot()
    res = bmesh.ops.create_cube(bm, size=1.0)
    for v in res["verts"]:
        v.co = Vector((v.co.x * W, v.co.y * D, v.co.z * H + H / 2))
    B.tag_new(before, Z["PAINT_EXT"])
    if LOD < 3:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=CHAMFER_OUT, offset_type='OFFSET', segments=1,
                        profile=0.5, affect='EDGES', clamp_overlap=True)
        B.tag_new(before, Z["PAINT_EXT"])
    bm.normal_update()
    front = max((f for f in bm.faces if f.normal.y < -0.99), key=lambda f: f.calc_area())
    inset = (W / 2 - (CHAMFER_OUT if LOD < 3 else 0)) - OPEN_X
    r = bmesh.ops.inset_individual(bm, faces=[front], thickness=inset, depth=0.0, use_even_offset=True)
    B.tag_new(before, Z["PAINT_EXT"])
    inner = front  # inset_individual keeps the original face as the inner one
    rim_edges = list(inner.edges)
    # jamb (painted like exterior)
    r = bmesh.ops.extrude_face_region(bm, geom=[inner])
    nv = [g for g in r["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=nv, vec=(0, JAMB, 0))
    B.tag_new(before, Z["PAINT_EXT"])
    old = inner
    inner = [g for g in r["geom"] if isinstance(g, bmesh.types.BMFace)][0]
    if old.is_valid and old is not inner:
        bmesh.ops.delete(bm, geom=[old], context='FACES_ONLY')
    # cavity
    before_cav = B.snapshot()
    r = bmesh.ops.extrude_face_region(bm, geom=[inner])
    nv = [g for g in r["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=nv, vec=(0, (BACK - BACK_WALL) - (FRONT + JAMB), 0))
    cav = [g for g in r["geom"] if isinstance(g, bmesh.types.BMFace)][0]
    bmesh.ops.delete(bm, geom=[inner], context='FACES_ONLY') if inner.is_valid and inner is not cav else None
    for f in bm.faces:
        if f not in before_cav:
            f[B.zone] = Z["PAINT_INT"]
    cav[B.zone] = Z["PAINT_INT"]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # remove possible duplicated inner face left by extrusion
    bm.normal_update()
    if LOD < 3:
        rim = [e for e in bm.edges if all(abs(v.co.y - FRONT) < 1e-6 for v in e.verts)
               and all(abs(v.co.x) <= OPEN_X + 1e-6 and OPEN_Z0 - 1e-6 <= v.co.z <= OPEN_Z1 + 1e-6 for v in e.verts)]
        b2 = B.snapshot()
        bmesh.ops.bevel(bm, geom=rim, offset=CHAMFER_RIM, offset_type='OFFSET', segments=1, profile=0.5,
                        affect='EDGES', clamp_overlap=True)
        B.tag_new(b2, Z["PAINT_EXT"])
    # check that the body shell is closed
    assert all(len(e.link_faces) == 2 for e in bm.edges), "body shell not manifold"

    cav_y0 = FRONT + JAMB
    cav_y1 = BACK - BACK_WALL
    # felt mat on the cavity floor
    B.box(-OPEN_X + 0.0005, OPEN_X - 0.0005, cav_y0 + 0.004, cav_y1 - 0.0005, OPEN_Z0, OPEN_Z0 + 0.004,
          Z["FELT"], drop=("-z",))
    # shelf with front lip and two rails (LOD3: plain shelf plate only)
    sz1 = 0.185
    B.box(-OPEN_X + 0.0005, OPEN_X - 0.0005, -0.120, cav_y1 - 0.002, sz1 - 0.004, sz1, Z["PAINT_INT"])
    if LOD < 3:
        B.box(-OPEN_X + 0.0005, OPEN_X - 0.0005, -0.120, -0.1165, sz1 - 0.017, sz1 - 0.004, Z["PAINT_INT"],
              drop=("+z",))
        if LOD == 1:
            for sx in (-1, 1):
                xa, xb = (-OPEN_X, -OPEN_X + 0.011) if sx < 0 else (OPEN_X - 0.011, OPEN_X)
                B.box(xa, xb, -0.110, cav_y1, sz1 - 0.014, sz1 - 0.004, Z["PAINT_INT"],
                      drop=(("-x",) if sx < 0 else ("+x",)) + ("+y", "+z"))
    # static hinge halves (lower knuckles) + leaves
    for zc in HINGE_ZC:
        B.cylinder((HINGE_X, HINGE_Y, zc - 0.028), "Z", HINGE_R, 0.0275, seg(12), Z["HINGE"])
        if LOD == 1:
            B.cylinder((HINGE_X, HINGE_Y, zc - 0.0295), "Z", HINGE_R * 0.65, 0.0015, seg(12), Z["CHROME"],
                       cap_end=False)
        B.box(-W / 2 + 0.0065, HINGE_X, FRONT - 0.0035, FRONT + 0.0005, zc - 0.028, zc - 0.0005, Z["HINGE"],
              drop=("+y",), bevel=0.0008 if LOD == 1 else 0,
              bevel_pred=lambda e, b: all(abs(v.co.y - b[2]) < 1e-6 for v in e.verts))
    return B.to_object("SmallSafe_Body")


# ---------------------------------------------------------------------------------------------
# Door (origin on the hinge axis)
# ---------------------------------------------------------------------------------------------
def build_door():
    B = Builder()
    # slab, chamfered front edges
    slab = B.box(DOOR_X0, DOOR_X1, DOOR_FRONT, DOOR_BACK, DOOR_Z0, DOOR_Z1, Z["DOOR_PAINT"],
                 bevel=0.002 if LOD < 3 else 0, bevel_pred=front_pred_y(DOOR_FRONT))
    geom = set(slab)
    for f in slab:
        geom.update(f.edges)
        geom.update(f.verts)
    bmesh.ops.bisect_plane(B.bm, geom=list(geom), plane_co=(0, SWING_Y, 0), plane_no=(0, 1, 0))
    for v in B.bm.verts:
        if abs(v.co.x - DOOR_X1) < 1e-6 and abs(v.co.y - DOOR_BACK) < 1e-6:
            v.co.x = DOOR_X1 - SWING_IN
    B.bm.normal_update()
    # inner cover plate + battery box (inside of the door)
    B.box(-0.173, 0.173, DOOR_BACK, DOOR_BACK + 0.006, 0.052, 0.328, Z["ZINC"], drop=("-y",),
          bevel=0.0015 if LOD == 1 else 0, bevel_pred=lambda e, b: all(abs(v.co.y - b[3]) < 1e-6 for v in e.verts))
    if LOD < 3:
        B.box(0.060, 0.120, DOOR_BACK + 0.006, DOOR_BACK + 0.024, 0.2025, 0.2875, Z["PLASTIC"], drop=("-y",),
              bevel=0.002 if LOD == 1 else 0, bevel_pred=lambda e, b: all(abs(v.co.y - b[3]) < 1e-6 for v in e.verts))
    # locking bolts (retracted, faces visible on the lock edge)
    if LOD == 1:
        for zb in (0.110, 0.270):
            B.cylinder((DOOR_X1 - 0.0012, (DOOR_FRONT + SWING_Y) / 2, zb), "X", 0.007, 0.0015, seg(12),
                       Z["CHROME"], cap_start=False)
    # hinge halves on the door (upper knuckles) + leaves + pin caps
    for zc in HINGE_ZC:
        B.cylinder((HINGE_X, HINGE_Y, zc + 0.0005), "Z", HINGE_R, 0.0275, seg(12), Z["HINGE"])
        if LOD == 1:
            B.cylinder((HINGE_X, HINGE_Y, zc + 0.028), "Z", HINGE_R * 0.65, 0.0015, seg(12), Z["CHROME"],
                       cap_start=False)
        B.box(HINGE_X, DOOR_X0 + 0.021, FRONT - 0.0035, DOOR_FRONT + 0.0005, zc + 0.0005, zc + 0.028, Z["HINGE"],
              drop=("+y",), bevel=0.0008 if LOD == 1 else 0,
              bevel_pred=lambda e, b: all(abs(v.co.y - b[2]) < 1e-6 for v in e.verts))
    # escutcheon / rosette under the handle
    B.cylinder((HANDLE_C.x, DOOR_FRONT + 0.0005, HANDLE_C.z), "-Y", 0.030, 0.0055, seg(24), Z["ROSETTE"],
               cap_start=False, chamfer_end=0.0015)
    # keypad bezel, display and 3x4 buttons
    kx, kz = KEYPAD_C.x, KEYPAD_C.z
    B.box(kx - 0.0375, kx + 0.0375, DOOR_FRONT - 0.008, DOOR_FRONT + 0.0005, kz - 0.0525, kz + 0.0525,
          Z["PLASTIC"], drop=("+y",), bevel=0.002 if LOD < 3 else 0,
          bevel_pred=lambda e, b: all(abs(v.co.y - b[2]) < 1e-6 for v in e.verts))
    yb = DOOR_FRONT - 0.008
    if LOD < 3:
        B.box(kx - 0.027, kx + 0.027, yb - 0.0008, yb + 0.0002, kz + 0.027, kz + 0.043, Z["GLASS"], drop=("+y",))
    if LOD == 1:
        for row in range(4):
            for col in range(3):
                cx = kx + (col - 1) * 0.021
                cz = kz + 0.013 - row * 0.017
                B.box(cx - 0.008, cx + 0.008, yb - 0.003, yb + 0.0002, cz - 0.006, cz + 0.006, Z["RUBBER"],
                      drop=("+y",))
    # nameplate
    if LOD < 3:
        B.box(-0.150, -0.090, DOOR_FRONT - 0.001, DOOR_FRONT + 0.0002, 0.304, 0.322, Z["ALU"], drop=("+y",))
    return B.to_object("SmallSafe_Door", origin=DOOR_PIVOT)


# ---------------------------------------------------------------------------------------------
# Rotary handle (origin on its rotation axis, axis = local Y)
# ---------------------------------------------------------------------------------------------
def build_handle():
    B = Builder()
    y0 = DOOR_FRONT - 0.005                      # front face of the rosette
    B.cylinder((HANDLE_C.x, y0, HANDLE_C.z), "-Y", 0.017, 0.022, seg(20), Z["HANDLE"], cap_start=False,
               chamfer_end=0.002)
    B.box(HANDLE_C.x - 0.0525, HANDLE_C.x + 0.0525, y0 - 0.030, y0 - 0.012, HANDLE_C.z - 0.010,
          HANDLE_C.z + 0.010, Z["HANDLE"], bevel=0.0035 if LOD == 1 else (0.003 if LOD == 2 else 0),
          bevel_seg=2 if LOD == 1 else 1)
    return B.to_object("SmallSafe_Handle", origin=Vector((HANDLE_C.x, DOOR_FRONT, HANDLE_C.z)))


# ---------------------------------------------------------------------------------------------
# Collision (simple convex boxes, flat top and bottom)
# ---------------------------------------------------------------------------------------------
def collision_box(name, x0, x1, y0, y1, z0, z1, origin):
    B = Builder()
    B.box(x0, x1, y0, y1, z0, z1, 0)
    ob = B.to_object(name, origin=origin)
    ob.display_type = 'WIRE'
    ob.hide_render = True
    ob["collision"] = True
    return ob


def main():
    work = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else ".")
    os.makedirs(work, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.unit_settings.system = 'METRIC'
    scn.unit_settings.scale_length = 1.0
    scn.unit_settings.length_unit = 'CENTIMETERS'

    body = build_body()
    door = build_door()
    handle = build_handle()
    bpy.context.view_layer.update()
    handle.parent = door
    handle.matrix_parent_inverse = door.matrix_world.inverted()

    hy = HANDLE_C.y - 0.005
    c_body = collision_box("SmallSafe_Collision_Body", -W / 2, W / 2, FRONT, BACK, 0.0, H, Vector((0, 0, 0)))
    c_door = collision_box("SmallSafe_Collision_Door", DOOR_X0, DOOR_X1, DOOR_FRONT, DOOR_BACK, DOOR_Z0, DOOR_Z1,
                           DOOR_PIVOT)
    c_handle = collision_box("SmallSafe_Collision_Handle", HANDLE_C.x - 0.0525, HANDLE_C.x + 0.0525, hy - 0.030, hy,
                             HANDLE_C.z - 0.017, HANDLE_C.z + 0.017, Vector((HANDLE_C.x, DOOR_FRONT, HANDLE_C.z)))
    bpy.context.view_layer.update()
    c_door.parent = door
    c_door.matrix_parent_inverse = door.matrix_world.inverted()
    bpy.context.view_layer.update()
    c_handle.parent = handle
    c_handle.matrix_parent_inverse = handle.matrix_world.inverted()

    # helper empties that document the axes (also used for the DayZ memory LOD)
    e = bpy.data.objects.new("HingeAxis", None)
    e.empty_display_type = 'SINGLE_ARROW'
    e.empty_display_size = 0.2
    e.location = (HINGE_X, HINGE_Y, DOOR_Z0)
    scn.collection.objects.link(e)
    e2 = bpy.data.objects.new("HandleAxis", None)
    e2.empty_display_type = 'SINGLE_ARROW'
    e2.empty_display_size = 0.06
    e2.location = HANDLE_C
    e2.rotation_euler = (math.radians(90), 0, 0)   # arrow along -Y
    scn.collection.objects.link(e2)

    for ob in (body, door, handle):
        ob["vbi_part"] = ob.name
    scn["vbi_params"] = dict(W=W, D=D, H=H, hinge=[HINGE_X, HINGE_Y], hinge_z=[DOOR_Z0, DOOR_Z1],
                             handle=list(HANDLE_C), keypad=list(KEYPAD_C), door_pivot=list(DOOR_PIVOT),
                             front=FRONT, door_front=DOOR_FRONT, door_back=DOOR_BACK, lod=LOD)
    import json
    with open(os.path.join(work, "params.json"), "w") as fh:
        json.dump(dict(scn["vbi_params"].to_dict(), zones=Z, hinge_zc=list(HINGE_ZC), open_x=OPEN_X,
                       open_z=[OPEN_Z0, OPEN_Z1], jamb=JAMB, back_wall=BACK_WALL, door_x=[DOOR_X0, DOOR_X1],
                       door_z=[DOOR_Z0, DOOR_Z1], swing_y=SWING_Y, swing_in=SWING_IN), fh, indent=1)
    out = os.path.join(work, f"stage1_geometry_lod{LOD}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out)
    for ob in (body, door, handle):
        me = ob.data
        print(f"{ob.name}: verts={len(me.vertices)} faces={len(me.polygons)} "
              f"tris={sum(len(p.vertices) - 2 for p in me.polygons)}")
    print("saved", out)


if __name__ == "__main__":
    main()
