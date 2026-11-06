"""Blender assembly, texture writing, export (FBX/OBJ/blend) and preview rendering."""
import os, math
import numpy as np
from PIL import Image
import bpy


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_textures(model, outdir, base, log=print):
    os.makedirs(outdir, exist_ok=True)
    A = model.atlas
    col = np.clip(A['col'], 0, 1)
    nrm = A['nrm']
    rough, metal = A['rough'], A['metal']
    co = (col * 255 + 0.5).astype(np.uint8)
    Image.fromarray(co).save(os.path.join(outdir, base + '_co.png'), optimize=True)
    n8 = ((nrm * 0.5 + 0.5) * 255 + 0.5).clip(0, 255).astype(np.uint8)
    Image.fromarray(n8).save(os.path.join(outdir, base + '_nohq.png'), optimize=True)
    spec = np.clip(0.08 + 0.72 * metal + 0.12 * (1 - rough) * (1 - metal), 0, 1)
    gloss = np.clip(1 - rough, 0, 1)
    sm = np.stack([np.ones_like(spec), spec, gloss], -1)
    Image.fromarray((sm * 255 + 0.5).astype(np.uint8)).save(os.path.join(outdir, base + '_smdi.png'), optimize=True)
    for suf in ('_co', '_nohq', '_smdi'):
        p = os.path.join(outdir, base + suf + '.png')
        log('  %s %.1f MB' % (os.path.basename(p), os.path.getsize(p) / 1e6))


def _img(path, noncolor):
    img = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    return img


def make_material(name, tex_dir, base):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    outn = nt.nodes.new('ShaderNodeOutputMaterial')
    outn.location = (600, 0)
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    nt.links.new(bsdf.outputs[0], outn.inputs[0])
    tco = nt.nodes.new('ShaderNodeTexImage')
    tco.image = _img(os.path.join(tex_dir, base + '_co.png'), False)
    tco.location = (-400, 300)
    tco.label = 'DayZ _co'
    nt.links.new(tco.outputs['Color'], bsdf.inputs['Base Color'])
    tn = nt.nodes.new('ShaderNodeTexImage')
    tn.image = _img(os.path.join(tex_dir, base + '_nohq.png'), True)
    tn.location = (-400, -300)
    tn.label = 'DayZ _nohq'
    nm = nt.nodes.new('ShaderNodeNormalMap')
    nm.location = (0, -300)
    nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
    nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    ts = nt.nodes.new('ShaderNodeTexImage')
    ts.image = _img(os.path.join(tex_dir, base + '_smdi.png'), True)
    ts.location = (-400, 0)
    ts.label = 'DayZ _smdi'
    sep = nt.nodes.new('ShaderNodeSeparateColor')
    sep.location = (-150, 0)
    nt.links.new(ts.outputs['Color'], sep.inputs['Color'])
    inv = nt.nodes.new('ShaderNodeMath')
    inv.operation = 'SUBTRACT'
    inv.inputs[0].default_value = 1.0
    inv.location = (50, 80)
    nt.links.new(sep.outputs['Blue'], inv.inputs[1])
    nt.links.new(inv.outputs[0], bsdf.inputs['Roughness'])
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.location = (50, -80)
    mr.inputs['From Min'].default_value = 0.2
    mr.inputs['From Max'].default_value = 0.7
    nt.links.new(sep.outputs['Green'], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], bsdf.inputs['Metallic'])
    return mat


def make_object(model, name, mat):
    verts = [tuple(v) for v in model.verts]
    faces = [list(f['vi']) for f in model.faces]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new(name='UVMap')
    flat = np.array([c for f in model.faces for uv in f['uv'] for c in uv], dtype=np.float32)
    uvl.data.foreach_set('uv', flat)
    me.polygons.foreach_set('use_smooth', [bool(f['smooth']) for f in model.faces])
    me.update()
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_collision(model, name):
    verts, faces = [], []
    for c, size, R in model.collision:
        hs = size / 2
        base = len(verts)
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    verts.append(tuple(c + R[:, 0] * hs[0] * sx + R[:, 1] * hs[1] * sy + R[:, 2] * hs[2] * sz))
        # index = (sx>0)*4 + (sy>0)*2 + (sz>0)
        q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        for f in q:
            faces.append([base + i for i in f])
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    # make outward normals consistent
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    return obj


def export(objs, outdir, base, log=print):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    fbx = os.path.join(outdir, base + '.fbx')
    bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={'MESH'}, mesh_smooth_type='FACE',
                             path_mode='RELATIVE', axis_forward='-Z', axis_up='Y', apply_unit_scale=True,
                             apply_scale_options='FBX_SCALE_ALL', use_mesh_modifiers=True, add_leaf_bones=False)
    obj = os.path.join(outdir, base + '.obj')
    bpy.ops.wm.obj_export(filepath=obj, export_selected_objects=True, forward_axis='NEGATIVE_Z', up_axis='Y',
                          export_materials=True, path_mode='RELATIVE', export_normals=True, export_uv=True,
                          export_triangulated_mesh=False, export_smooth_groups=True)
    log('  exported %s, %s' % (os.path.basename(fbx), os.path.basename(obj)))


def save_blend(path):
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)


def setup_render_scene(target_obj, samples=96):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    sc.render.resolution_x = 1600
    sc.render.resolution_y = 1000
    sc.render.film_transparent = False
    try:
        sc.view_settings.view_transform = 'AgX'
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    sc.view_settings.exposure = -0.6
    world = bpy.data.worlds.new('World')
    sc.world = world
    world.use_nodes = True
    wn = world.node_tree
    bg = wn.nodes['Background']
    sky = wn.nodes.new('ShaderNodeTexSky')
    ok = False
    for t in ('MULTIPLE_SCATTERING', 'NISHITA', 'SINGLE_SCATTERING', 'HOSEK_WILKIE'):
        try:
            sky.sky_type = t
            ok = True
            break
        except Exception:
            continue
    try:
        sky.sun_elevation = math.radians(32)
        sky.sun_rotation = math.radians(215)
    except Exception:
        pass
    wn.links.new(sky.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 0.22
    sun = bpy.data.lights.new('Sun', 'SUN')
    sun.energy = 2.4
    sun.angle = math.radians(1.5)
    so = bpy.data.objects.new('Sun', sun)
    so.rotation_euler = (math.radians(55), 0, math.radians(215 - 180 + 20))
    sc.collection.objects.link(so)
    # ground
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, -0.002))
    g = bpy.context.active_object
    g.name = 'PreviewGround'
    m = bpy.data.materials.new('Ground')
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    n1 = nt.nodes.new('ShaderNodeTexNoise')
    n1.inputs['Scale'].default_value = 0.6
    n1.inputs['Detail'].default_value = 8
    n2 = nt.nodes.new('ShaderNodeTexNoise')
    n2.inputs['Scale'].default_value = 25
    n2.inputs['Detail'].default_value = 10
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (0.035, 0.028, 0.018, 1)
    ramp.color_ramp.elements[1].position = 0.65
    ramp.color_ramp.elements[1].color = (0.035, 0.05, 0.015, 1)
    mixn = nt.nodes.new('ShaderNodeMath')
    mixn.operation = 'MULTIPLY_ADD'
    nt.links.new(n1.outputs['Fac'], mixn.inputs[0])
    mixn.inputs[1].default_value = 0.8
    nt.links.new(n2.outputs['Fac'], mixn.inputs[2])
    nt.links.new(mixn.outputs[0], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.95
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.4
    nt.links.new(n2.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    g.data.materials.append(m)
    return g


def render_view(path, target, cam_loc, look_at, lens=32):
    sc = bpy.context.scene
    cam = bpy.data.cameras.new('Cam')
    cam.lens = lens
    co = bpy.data.objects.new('Cam', cam)
    sc.collection.objects.link(co)
    co.location = cam_loc
    import mathutils
    d = mathutils.Vector(look_at) - mathutils.Vector(cam_loc)
    co.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = co
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(co)


def make_proxy_helpers(model, size, depth=0.03, pitch=0.085):
    """Placeholder corrugated sheets (sheet plane = Y/Z) in their own collection; not exported."""
    import bmesh
    coll = bpy.data.collections.new('Proxy_Helper_Bleche')
    bpy.context.scene.collection.children.link(coll)
    mat = bpy.data.materials.new('ProxyHelper_Blech')
    mat.use_nodes = True
    b = mat.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.42, 0.40, 0.38, 1)
    b.inputs['Metallic'].default_value = 0.8
    b.inputs['Roughness'].default_value = 0.45
    sx, sy, sz = size
    ny = int(sy / pitch * 8)
    objs = []
    for name, c in model.proxies:
        verts, faces = [], []
        for i in range(ny + 1):
            y = -sy / 2 + sy * i / ny
            x = depth / 2 * math.sin(2 * math.pi * (y + sy / 2) / pitch)
            verts.append((x, y, -sz / 2))
            verts.append((x, y, sz / 2))
        for i in range(ny):
            a = 2 * i
            faces.append((a, a + 2, a + 3, a + 1))
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        me.polygons.foreach_set('use_smooth', [True] * len(faces))
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me)
        o.location = c
        sol = o.modifiers.new('Dicke', 'SOLIDIFY')
        sol.thickness = 0.002
        coll.objects.link(o)
        objs.append(o)
    return coll, objs


def make_log_helpers(model, L, D):
    """Placeholder logs (axis along X) in their own collection; not exported."""
    coll = bpy.data.collections.new('Proxy_Helper_Staemme')
    bpy.context.scene.collection.children.link(coll)
    mat = bpy.data.materials.new('ProxyHelper_Stamm')
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes['Principled BSDF']
    nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 18
    nz.inputs['Detail'].default_value = 8
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (0.05, 0.035, 0.025, 1)
    ramp.color_ramp.elements[1].color = (0.22, 0.17, 0.12, 1)
    nt.links.new(nz.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], b.inputs['Base Color'])
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.8
    nt.links.new(nz.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = 0.9
    end = bpy.data.materials.new('ProxyHelper_Stamm_Hirnholz')
    end.use_nodes = True
    end.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.55, 0.42, 0.27, 1)
    objs = []
    for name, c in model.proxies:
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=D / 2, depth=L, location=c, rotation=(0, math.pi / 2, 0))
        o = bpy.context.active_object
        o.name = name
        o.data.materials.append(mat)
        o.data.materials.append(end)
        for p in o.data.polygons:
            p.use_smooth = len(p.vertices) == 4
            p.material_index = 0 if len(p.vertices) == 4 else 1
        for cl in list(o.users_collection):
            cl.objects.unlink(o)
        coll.objects.link(o)
        objs.append(o)
    return coll, objs
