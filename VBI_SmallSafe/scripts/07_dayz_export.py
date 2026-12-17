"""
07 – DayZ export for VBI_SmallSafe

Produces a source folder that Addon Builder can pack directly
(mirrors the P:\\ drive layout, default prefix "vbi_smallsafe"):

    dayz/vbi_smallsafe/vbi_smallsafe.p3d       MLOD: LOD 1/2/3, Geometry, Memory,
                                                View Geometry, Fire Geometry
    dayz/vbi_smallsafe/model.cfg               skeleton + door/handle rotation
    dayz/vbi_smallsafe/config_example.cpp      model-related config entries (template)
    dayz/vbi_smallsafe/data/*.paa              _co, _nohq, _smdi, _as, _damage_mc, _destruct_mc
    dayz/vbi_smallsafe/data/*.rvmat            normal / damage / destruct
    dayz/texture_sources/*.png                 the same maps as PNG (for ImageToPAA / edits)

Run (bpy pip module or Blender):
    python 07_dayz_export.py <work_dir>
    blender -b -P 07_dayz_export.py -- <work_dir>

<work_dir> must contain the results of steps 01-05 (pbr_linear.npz, normal_gl.npy,
bake_pos.npy, compose_masks.npz) and work_dir/lods/stage1_geometry_lod{2,3}.blend
(01_build_model.py with VBI_LOD=2 / 3 and work_dir/lods as target).

Environment:
    VBI_PREFIX   path prefix inside the game file system   (default vbi_smallsafe)
    VBI_SKIP_PAA 1 = only write PNG sources, no .paa
"""
import bpy
import bmesh
import os
import sys
import math
import json
import numpy as np
from mathutils import Vector, Matrix
from mathutils.geometry import closest_point_on_tri
from scipy import ndimage
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from paa_writer import write_paa                                   # noqa: E402
from mlod_writer import (Lod, write_mlod, RES_GEOMETRY, RES_MEMORY,  # noqa: E402
                         RES_VIEW_GEOMETRY, RES_FIRE_GEOMETRY)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
WORK = os.path.abspath(argv[0] if argv else os.path.join(ROOT, "work"))
NAME = "vbi_smallsafe"
PREFIX = os.environ.get("VBI_PREFIX", NAME).strip("\\/").replace("/", "\\").lower()
OUT = os.path.join(ROOT, "dayz", NAME)
DATA = os.path.join(OUT, "data")
SRC = os.path.join(ROOT, "dayz", "texture_sources")
BLEND = os.path.join(ROOT, "blender", "VBI_SmallSafe.blend")

DOOR_OPEN_DEG = 105.0     # door swing
HANDLE_TURN_DEG = 80.0    # handle turn
MASS = dict(body=28.0, door=6.4, handle=0.6)      # kg, 35 kg total
PENETRATION = "dz\\data\\data\\penetration\\metalplate.rvmat"


def gpath(*parts):
    return "\\".join([PREFIX] + list(parts))


TEX = {k: gpath("data", f"{NAME}_{k}.paa") for k in ("co", "nohq", "smdi", "as", "damage_mc", "destruct_mc")}
RVMAT = gpath("data", f"{NAME}.rvmat")


# ==========================================================================
# 1. textures
# ==========================================================================
def lin_to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def fill_empty(img, cov):
    """copy every uncovered texel from the nearest covered one (edge padding)"""
    idx = ndimage.distance_transform_edt(~cov, return_distances=False, return_indices=True)
    return img[idx[0], idx[1]]


def noise3(pos, cell, seed):
    """smooth value noise 0..1 sampled at world positions (H,W,3), feature size ~cell metres"""
    rng = np.random.default_rng(seed)
    n = int(math.ceil(0.8 / cell)) + 4
    grid = ndimage.gaussian_filter(rng.random((n, n, n)).astype(np.float32), 1.0, mode="wrap")
    grid = (grid - grid.min()) / (grid.max() - grid.min())
    c = (pos.reshape(-1, 3) + 0.4) / cell + 1.0
    v = ndimage.map_coordinates(grid, c.T, order=1, mode="nearest")
    return v.reshape(pos.shape[:2])


def u8(x):
    return np.clip(np.rint(np.asarray(x) * 255.0), 0, 255).astype(np.uint8)


def make_textures(write_paa_files=True):
    os.makedirs(SRC, exist_ok=True)
    os.makedirs(DATA, exist_ok=True)
    d = np.load(os.path.join(WORK, "pbr_linear.npz"))
    base, rough, metal, ao, edge, cov = d["base"], d["rough"], d["metal"], d["ao"], d["edge"], d["cov"]
    chips = d["chips"]
    scr = np.load(os.path.join(WORK, "compose_masks.npz"))["scratches"].astype(np.float32)
    nrm = np.load(os.path.join(WORK, "normal_gl.npy"))              # 0..1, OpenGL, image rows
    pos = np.load(os.path.join(WORK, "bake_pos.npy"))[::-1, :, :3] - 0.5   # world position, image rows

    gloss = 1.0 - rough
    lum = np.clip(base @ np.array([0.2126, 0.7152, 0.0722], np.float32), 0, 1)

    # _co: diffuse colour; metals get darker because DayZ adds their colour via specular
    co = lin_to_srgb(base * (1.0 - 0.6 * metal)[..., None])
    # _smdi: R = 1, G = specular intensity, B = glossiness
    spec = (1 - metal) * 0.22 * (0.4 + 0.6 * gloss) + metal * (0.35 + 0.55 * lum) * (0.5 + 0.5 * gloss)
    smdi = np.stack([np.ones_like(spec), spec, gloss], -1)
    # _as: ambient shadow (AO)
    as_ = np.repeat(ao[..., None], 3, -1)
    # _nohq: DirectX-style tangent normal (green inverted)
    nohq = nrm.copy()
    nohq[..., 1] = 1.0 - nohq[..., 1]

    # macro textures for the damage states (RGB colour, alpha = coverage)
    n_big = noise3(pos, 0.05, 11)
    n_fine = noise3(pos, 0.012, 12)
    grime = np.array([0.16, 0.15, 0.14], np.float32)
    rust = np.array([0.36, 0.22, 0.14], np.float32)
    soot = np.array([0.10, 0.09, 0.085], np.float32)
    t = smoothstep(0.35, 0.75, n_fine)[..., None]
    dmg_rgb = grime * (1 - t) + rust * t
    dmg_a = np.clip(0.10 + 0.8 * edge + 0.5 * smoothstep(0.55, 0.8, n_big) + 0.9 * scr + 0.4 * chips, 0, 1) * 0.7
    t2 = smoothstep(0.3, 0.7, n_big)[..., None]
    des_rgb = soot * (1 - t2) + rust * 0.8 * t2
    des_a = np.clip(0.40 + 0.8 * edge + 0.6 * smoothstep(0.35, 0.7, n_fine) + scr, 0, 1) * 0.92

    maps = {
        "co": (np.dstack([u8(co), np.full(cov.shape, 255, np.uint8)]), "DXT1", "srgb"),
        "nohq": (np.dstack([u8(nohq), np.full(cov.shape, 255, np.uint8)]), "DXT5", "normal"),
        "smdi": (np.dstack([u8(smdi), np.full(cov.shape, 255, np.uint8)]), "DXT1", "linear"),
        "as": (np.dstack([u8(as_), np.full(cov.shape, 255, np.uint8)]), "DXT1", "linear"),
        "damage_mc": (np.dstack([u8(lin_to_srgb(dmg_rgb)), u8(dmg_a)]), "DXT5", "srgb"),
        "destruct_mc": (np.dstack([u8(lin_to_srgb(des_rgb)), u8(des_a)]), "DXT5", "srgb"),
    }
    report = {}
    for key, (img, fmt, mip) in maps.items():
        img = fill_empty(img, cov)
        png = os.path.join(SRC, f"{NAME}_{key}.png")
        Image.fromarray(img if img[..., 3].min() < 255 else img[..., :3]).save(png, optimize=True)
        entry = dict(png=os.path.relpath(png, ROOT), format=fmt)
        if write_paa_files:
            paa = os.path.join(DATA, f"{NAME}_{key}.paa")
            size, nmips = write_paa(paa, img, fmt, mip)
            entry.update(paa=os.path.relpath(paa, ROOT), bytes=size, mips=nmips)
        report[key] = entry
        print(f"texture {key:12s} {fmt}  {entry.get('bytes', '-')}")
    return report


# ==========================================================================
# 2. rvmat
# ==========================================================================
def stage(i, tex, uv="tex"):
    s = f'class Stage{i}\n{{\n\ttexture = "{tex}";\n\tuvSource = "{uv}";\n'
    if uv != "none":
        s += ("\tclass uvTransform\n\t{\n\t\taside[] = {1,0,0};\n\t\tup[] = {0,1,0};\n"
              "\t\tdir[] = {0,0,0};\n\t\tpos[] = {0,0,0};\n\t};\n")
    return s + "};\n"


def rvmat_text(macro):
    head = ("ambient[] = {1,1,1,1};\n"
            "diffuse[] = {1,1,1,1};\n"
            "forcedDiffuse[] = {0,0,0,0};\n"
            "emmisive[] = {0,0,0,1};\n"
            "specular[] = {1,1,1,1};\n"
            "specularPower = 90;\n"
            'PixelShaderID = "Super";\n'
            'VertexShaderID = "Super";\n')
    return head + "".join([
        stage(1, TEX["nohq"]),
        stage(2, "#(argb,8,8,3)color(0.5,0.5,0.5,1,DT)"),
        stage(3, macro),
        stage(4, TEX["as"]),
        stage(5, TEX["smdi"]),
        stage(6, "#(ai,64,64,1)fresnel(1.4,0.7)", "none"),
        stage(7, "dz\\data\\data\\env_land_co.paa"),
    ])


def write_rvmats():
    files = {
        f"{NAME}.rvmat": rvmat_text("#(argb,8,8,3)color(0,0,0,0,MC)"),
        f"{NAME}_damage.rvmat": rvmat_text(TEX["damage_mc"]),
        f"{NAME}_destruct.rvmat": rvmat_text(TEX["destruct_mc"]),
    }
    for fn, txt in files.items():
        with open(os.path.join(DATA, fn), "w", newline="\r\n") as fh:
            fh.write(txt)
    return list(files)


# ==========================================================================
# 3. geometry helpers
# ==========================================================================
def load_objects(path, names, prefix):
    """append mesh objects from another .blend, renamed with a prefix"""
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n in names]
    out = {}
    for ob in dst.objects:
        if ob is None:
            continue
        base = ob.name.split(".")[0]          # appended names may get a .001 suffix
        ob.name = prefix + base
        bpy.context.scene.collection.objects.link(ob)
        out[base] = ob
    return out


class SourceFaces:
    """per-face planar UV maps of the LOD1 mesh, used to transfer UVs to lower LODs"""

    def __init__(self, ob):
        me = ob.data
        uv = me.uv_layers[0].data
        zone = me.attributes["zone"].data
        self.faces = []
        for p in me.polygons:
            pts = [me.vertices[v].co.copy() for v in p.vertices]
            uvs = [uv[li].uv.copy() for li in p.loop_indices]
            n = p.normal.copy()
            e1 = (pts[1] - pts[0]).normalized()
            e2 = n.cross(e1).normalized()
            A = np.array([[(q - pts[0]).dot(e1), (q - pts[0]).dot(e2), 1.0] for q in pts])
            B = np.array([[w.x, w.y] for w in uvs])
            M, *_ = np.linalg.lstsq(A, B, rcond=None)
            tris = [(pts[0], pts[k], pts[k + 1]) for k in range(1, len(pts) - 1)]
            self.faces.append(dict(n=n, o=pts[0], e1=e1, e2=e2, M=M, tris=tris, zone=zone[p.index].value))

    def best(self, center, normal, zone):
        best, best_s = None, 1e9
        for f in self.faces:
            dot = f["n"].dot(normal)
            if dot < 0.5:
                continue
            dist = min((center - closest_point_on_tri(center, *t)).length for t in f["tris"])
            s = dist + (1.0 - dot) * 0.05 + (0.0 if f["zone"] == zone else 0.02)
            if s < best_s:
                best, best_s = f, s
        return best

    @staticmethod
    def uv(f, co):
        q = co - f["o"]
        s, t = q.dot(f["e1"]), q.dot(f["e2"])
        u, v = np.array([s, t, 1.0]) @ f["M"]
        return float(u), float(v)


def transfer_uvs(src_ob, dst_ob):
    sf = SourceFaces(src_ob)
    me = dst_ob.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    layer = me.uv_layers.new(name="UVMap")
    zone = me.attributes["zone"].data
    for p in me.polygons:
        f = sf.best(p.center, p.normal, zone[p.index].value)
        for li, vi in zip(p.loop_indices, p.vertices):
            layer.data[li].uv = SourceFaces.uv(f, me.vertices[vi].co)


def mesh_world_triangulated(ob, matrix):
    """evaluated copy of the mesh in model space; n-gons and non-planar quads triangulated"""
    me = ob.data.copy()
    me.transform(matrix)
    bm = bmesh.new()
    bm.from_mesh(me)
    tri = []
    for f in bm.faces:
        if len(f.verts) > 4:
            tri.append(f)
        elif len(f.verts) == 4:
            a, b, c, d = (v.co for v in f.verts)
            n = (b - a).cross(c - a)
            if n.length < 1e-12 or abs((d - a).dot(n.normalized())) > 2e-5:
                tri.append(f)
    if tri:
        bmesh.ops.triangulate(bm, faces=tri, quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(me)
    bm.free()
    return me


def add_mesh_to_lod(lod, me, selections, tex="", mat="", with_uv=True, normals_cache=None):
    """append mesh to the LOD; returns the vertex index range"""
    base = len(lod.verts)
    lod.verts.extend(tuple(v.co) for v in me.vertices)
    cache = normals_cache if normals_cache is not None else {}
    if not cache and lod.normals:
        for i, n in enumerate(lod.normals):
            cache[n] = i
    cn = me.corner_normals
    uv = me.uv_layers[0].data if (with_uv and me.uv_layers) else None
    sharp_face = me.attributes.get("sharp_face")
    sharp_edge = me.attributes.get("sharp_edge")
    for p in me.polygons:
        f = dict(v=[], n=[], uv=[], tex=tex, mat=mat)
        for li in p.loop_indices:
            vi = me.loops[li].vertex_index
            nv = tuple(round(c, 6) for c in cn[li].vector)
            if nv not in cache:
                cache[nv] = len(lod.normals)
                lod.normals.append(nv)
            f["v"].append(base + vi)
            f["n"].append(cache[nv])
            f["uv"].append(tuple(uv[li].uv) if uv else (0.0, 0.0))
        lod.faces.append(f)
    # sharp edges: marked sharp, or bordering a flat-shaded face
    flat_edges = set()
    if sharp_face is not None:
        for p in me.polygons:
            if sharp_face.data[p.index].value:
                flat_edges.update(p.edge_keys)
    for e in me.edges:
        if (sharp_edge is not None and sharp_edge.data[e.index].value) or e.key in flat_edges:
            lod.sharp_edges.append((base + e.vertices[0], base + e.vertices[1]))
    rng = range(base, base + len(me.vertices))
    for s in selections:
        lod.add_selection(s, rng)
    return rng


def box_mesh(ob, matrix):
    me = ob.data.copy()
    me.transform(matrix)
    return me


# ==========================================================================
# 4. p3d
# ==========================================================================
def build_p3d():
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    scn = bpy.context.scene
    scn.frame_set(1)                      # door + handle closed
    # make sure nothing is animated away from the rest pose
    for ob in scn.objects:
        ob.animation_data_clear()
    bpy.context.view_layer.update()

    body = bpy.data.objects["SmallSafe_Body"]
    door = bpy.data.objects["SmallSafe_Door"]
    handle = bpy.data.objects["SmallSafe_Handle"]
    parts = dict(body=body, door=door, handle=handle)
    sel_of = dict(body=["camo"], door=["camo", "door"], handle=["camo", "handle"])
    mw = {k: ob.matrix_world.copy() for k, ob in parts.items()}

    lods = []
    stats = {}
    # ---- visual LOD 1 (the textured model)
    lod1 = Lod(1.0)
    cache = {}
    for k, ob in parts.items():
        me = mesh_world_triangulated(ob, mw[k])
        add_mesh_to_lod(lod1, me, sel_of[k], TEX["co"], RVMAT, normals_cache=cache)
    lods.append(lod1)

    # ---- visual LOD 2 / 3: reduced builds, UVs transferred from LOD1
    names = ["SmallSafe_Body", "SmallSafe_Door", "SmallSafe_Handle"]
    for res in (2, 3):
        path = os.path.join(WORK, "lods", f"stage1_geometry_lod{res}.blend")
        objs = load_objects(path, names, f"L{res}_")
        lod = Lod(float(res))
        cache = {}
        for k, src in parts.items():
            dst = objs["SmallSafe_" + k.capitalize()]
            transfer_uvs(src, dst)
            me = mesh_world_triangulated(dst, mw[k])
            add_mesh_to_lod(lod, me, sel_of[k], TEX["co"], RVMAT, normals_cache=cache)
        lods.append(lod)

    # ---- geometry, view geometry, fire geometry from the collision boxes
    col = dict(body=bpy.data.objects["SmallSafe_Collision_Body"],
               door=bpy.data.objects["SmallSafe_Collision_Door"],
               handle=bpy.data.objects["SmallSafe_Collision_Handle"])

    def collision_lod(res, mat="", mass=False, props=()):
        lod = Lod(res)
        lod.write_uvset = False
        masses = []
        for ci, (k, ob) in enumerate(col.items(), start=1):
            me = box_mesh(ob, ob.matrix_world)
            sels = [f"Component{ci:02d}"] + ([k] if k != "body" else [])
            r = add_mesh_to_lod(lod, me, sels, "", mat, with_uv=False, normals_cache={})
            masses += [MASS[k] / len(r)] * len(r)
        lod.sharp_edges = []               # boxes are flat-shaded anyway
        if mass:
            lod.mass = masses
        lod.properties = list(props)
        return lod

    lods.append(collision_lod(RES_GEOMETRY, mass=True, props=[("autocenter", "0")]))

    # ---- memory
    mem = Lod(RES_MEMORY)
    mem.write_uvset = False
    P = json.load(open(os.path.join(WORK, "params.json")))
    hx, hy = P["hinge"]
    z0, z1 = P["hinge_z"]
    hc = P["handle"]

    def point(name, co):
        mem.verts.append(tuple(co))
        mem.add_selection(name, [len(mem.verts) - 1])
        return len(mem.verts) - 1

    # door axis: bottom -> top on the hinge line; handle axis: hub centre -> 2 cm out of the door
    point("door_axis", (hx, hy, z0))
    point("door_axis", (hx, hy, z1))
    point("handle_axis", (hc[0], hc[1], hc[2]))
    point("handle_axis", (hc[0], hc[1] - 0.02, hc[2]))
    point("door_action", (hc[0], hc[1] - 0.03, hc[2]))
    kp = P["keypad"]
    point("codelock", (kp[0], kp[1] - 0.005, kp[2]))
    point("ce_center", (0.0, 0.0, P["H"] / 2))
    point("ce_radius", (P["W"] / 2 + 0.02, 0.0, P["H"] / 2))
    point("invView", (0.0, -0.9, 0.45))
    # memory points that move with the door (incl. the handle axis) are also in "door"
    mem.add_selection("door", [2, 3, 4, 5])
    lods.insert(4, mem)

    lods.append(collision_lod(RES_VIEW_GEOMETRY))
    lods.append(collision_lod(RES_FIRE_GEOMETRY, mat=PENETRATION))

    os.makedirs(OUT, exist_ok=True)
    p3d = os.path.join(OUT, f"{NAME}.p3d")
    size = write_mlod(p3d, lods)
    for lod in lods:
        stats[f"{lod.resolution:g}"] = dict(verts=len(lod.verts), faces=len(lod.faces),
                                            tris=sum(len(f["v"]) - 2 for f in lod.faces),
                                            selections=sorted(lod.selections))
    print("p3d", p3d, size, "bytes")
    for k, v in stats.items():
        print(" ", k, v)
    return p3d, stats


# ==========================================================================
# 5. model.cfg / config template
# ==========================================================================
def write_model_cfg():
    door = math.radians(DOOR_OPEN_DEG)
    hdl = -math.radians(HANDLE_TURN_DEG)
    txt = f"""class CfgSkeletons
{{
	class Default
	{{
		isDiscrete = 1;
		skeletonInherit = "";
		skeletonBones[] = {{}};
	}};
	class VBI_SmallSafe_Skeleton: Default
	{{
		skeletonInherit = "Default";
		skeletonBones[] =
		{{
			"door","",
			"handle","door"
		}};
	}};
}};
class CfgModels
{{
	class Default
	{{
		sectionsInherit = "";
		sections[] = {{}};
		skeletonName = "";
	}};
	class {NAME}: Default
	{{
		skeletonName = "VBI_SmallSafe_Skeleton";
		sections[] = {{"camo"}};
		class Animations
		{{
			// door swings {DOOR_OPEN_DEG:g} deg outwards around the hinge line (memory: door_axis, bottom -> top)
			// if it opens into the body in Buldozer, flip the sign of angle1
			class door
			{{
				type = "rotation";
				selection = "door";
				source = "door";
				axis = "door_axis";
				memory = 1;
				minValue = 0;
				maxValue = 1;
				angle0 = 0;
				angle1 = {door:.4f};
			}};
			// handle turns {HANDLE_TURN_DEG:g} deg around handle_axis (hub -> out of the door); child of door
			class handle
			{{
				type = "rotation";
				selection = "handle";
				source = "handle";
				axis = "handle_axis";
				memory = 1;
				minValue = 0;
				maxValue = 1;
				angle0 = 0;
				angle1 = {hdl:.4f};
			}};
		}};
	}};
}};
"""
    with open(os.path.join(OUT, "model.cfg"), "w", newline="\r\n") as fh:
        fh.write(txt)


def write_config_example():
    dmg = gpath("data", f"{NAME}_damage.rvmat")
    des = gpath("data", f"{NAME}_destruct.rvmat")
    txt = f"""// Model-related config entries for VBI_SmallSafe.
// Void's Base Items already defines VBI_SmallSafe (and its _Kit); merge these entries
// into that class instead of adding a second definition. Base class, cargo size and
// weight are only suggestions.
class CfgPatches
{{
	class VBI_SmallSafe_Model
	{{
		units[] = {{}};
		weapons[] = {{}};
		requiredVersion = 0.1;
		requiredAddons[] = {{"DZ_Data"}};
	}};
}};
class CfgVehicles
{{
	class Container_Base;
	class VBI_SmallSafe: Container_Base
	{{
		scope = 2;
		displayName = "Small Safe";
		descriptionShort = "Small powder-coated steel safe with keypad.";
		model = "{gpath(NAME + '.p3d')}";
		hiddenSelections[] = {{"camo"}};
		hiddenSelectionsTextures[] = {{"{TEX['co']}"}};
		hiddenSelectionsMaterials[] = {{"{RVMAT}"}};
		weight = 35000;
		itemSize[] = {{5,5}};
		itemsCargoSize[] = {{6,5}};
		physLayer = "item_large";
		carveNavmesh = 1;
		heavyItem = 1;
		class AnimationSources
		{{
			class door
			{{
				source = "user";
				animPeriod = 0.9;
				initPhase = 0;
			}};
			class handle
			{{
				source = "user";
				animPeriod = 0.3;
				initPhase = 0;
			}};
		}};
		class DamageSystem
		{{
			class GlobalHealth
			{{
				class Health
				{{
					hitpoints = 1000;
					healthLevels[] =
					{{
						{{1.0,{{"{RVMAT}"}}}},
						{{0.7,{{"{RVMAT}"}}}},
						{{0.5,{{"{dmg}"}}}},
						{{0.3,{{"{dmg}"}}}},
						{{0.0,{{"{des}"}}}}
					}};
				}};
			}};
		}};
	}};
}};
"""
    with open(os.path.join(OUT, "config_example.cpp"), "w", newline="\r\n") as fh:
        fh.write(txt)


# ==========================================================================
def main():
    os.makedirs(DATA, exist_ok=True)
    tex = make_textures(write_paa_files=os.environ.get("VBI_SKIP_PAA") != "1")
    rv = write_rvmats()
    p3d, stats = build_p3d()
    write_model_cfg()
    write_config_example()
    summary = dict(prefix=PREFIX, textures=tex, rvmats=rv, p3d=os.path.relpath(p3d, ROOT), lods=stats)
    with open(os.path.join(WORK, "dayz_export.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    print("done")


if __name__ == "__main__":
    main()
