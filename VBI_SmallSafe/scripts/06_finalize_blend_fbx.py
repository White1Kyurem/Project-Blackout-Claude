"""
VBI Small Safe - step 6: final material, editable .blend, FBX export, preview renders.

    python 06_finalize_blend_fbx.py <work_dir> <out_dir> [--no-render]

<out>/blender/VBI_SmallSafe.blend   (textures linked relative: ../textures/*.png)
<out>/fbx/VBI_SmallSafe.fbx          (closed door, collision meshes included, textures referenced relative)
<out>/preview/*.png
"""
import math
import os
import sys

import bpy  # noqa: E402
from mathutils import Vector

PARTS = ("SmallSafe_Body", "SmallSafe_Door", "SmallSafe_Handle")
OPEN_ANGLE = 105.0


def build_material(tex_dir):
    mat = bpy.data.materials.new("VBI_SmallSafe")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (550, 0)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])

    def img(name, colorspace, y):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(os.path.join(tex_dir, f"VBI_SmallSafe_{name}.png"), check_existing=True)
        n.image.colorspace_settings.name = colorspace
        n.label = name
        n.location = (-500, y)
        return n

    bc = img("BaseColor", "sRGB", 300)
    ao = img("AO", "Non-Color", 50)
    ro = img("Roughness", "Non-Color", -200)
    me = img("Metallic", "Non-Color", -450)
    no = img("Normal", "Non-Color", -700)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs["Factor"].default_value = 0.5
    mix.label = "AO (x0.5, preview only)"
    mix.location = (150, 250)
    nt.links.new(bc.outputs["Color"], mix.inputs["A"])
    nt.links.new(ao.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(ro.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(me.outputs["Color"], bsdf.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.space = 'TANGENT'
    nm.location = (150, -650)
    nt.links.new(no.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def organize():
    scn = bpy.context.scene
    cols = {}
    for name in ("SmallSafe", "Collision", "Helpers"):
        c = bpy.data.collections.new(name)
        scn.collection.children.link(c)
        cols[name] = c
    for ob in list(scn.collection.objects):
        target = cols["Collision"] if ob.name.startswith("SmallSafe_Collision") else \
            cols["SmallSafe"] if ob.name in PARTS else cols["Helpers"]
        target.objects.link(ob)
        scn.collection.objects.unlink(ob)
    cols["Collision"].hide_render = True
    return cols


def door_animation():
    """demo action: handle turns, then the door swings open (frames 1-60)"""
    scn = bpy.context.scene
    door = bpy.data.objects["SmallSafe_Door"]
    handle = bpy.data.objects["SmallSafe_Handle"]
    scn.frame_start, scn.frame_end = 1, 60
    for f, a in ((1, 0.0), (12, 0.0), (55, -OPEN_ANGLE)):
        door.rotation_euler.z = math.radians(a)
        door.keyframe_insert("rotation_euler", index=2, frame=f)
    for f, a in ((1, 0.0), (12, -80.0), (55, -80.0)):
        handle.rotation_euler.y = math.radians(a)
        handle.keyframe_insert("rotation_euler", index=1, frame=f)
    door.rotation_euler.z = 0
    handle.rotation_euler.y = 0
    scn.frame_set(1)


def setup_render(scn, samples):
    scn.render.engine = 'CYCLES'
    scn.cycles.device = 'CPU'
    scn.cycles.samples = samples
    scn.cycles.use_denoising = True
    try:
        scn.cycles.denoiser = 'OPENIMAGEDENOISE'
    except TypeError:
        pass
    scn.render.resolution_x, scn.render.resolution_y = 1600, 1200
    scn.render.resolution_percentage = int(os.environ.get("VBI_RES_PCT", "100"))
    scn.render.image_settings.file_format = 'PNG'
    scn.view_settings.view_transform = 'AgX'
    scn.view_settings.look = 'AgX - Base Contrast'
    scn.view_settings.exposure = float(os.environ.get("VBI_EXPOSURE", "0.0"))
    scn.render.film_transparent = False


def studio(scn):
    world = bpy.data.worlds.new("Studio")
    scn.world = world
    nt = world.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexGradient")
    grad_map = nt.nodes.new("ShaderNodeMapping")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.10, 0.105, 0.11, 1)
    ramp.color_ramp.elements[1].color = (0.55, 0.56, 0.58, 1)
    grad_map.inputs["Rotation"].default_value = (0, math.radians(-90), 0)
    nt.links.new(coord.outputs["Generated"], grad_map.inputs["Vector"])
    nt.links.new(grad_map.outputs["Vector"], sky.inputs["Vector"])
    nt.links.new(sky.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.35
    col = bpy.data.collections.new("PreviewStage")
    scn.collection.children.link(col)
    # floor
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.name = "Preview_Floor"
    fm = bpy.data.materials.new("Preview_Floor")
    fm.use_nodes = True
    fb = fm.node_tree.nodes["Principled BSDF"]
    fb.inputs["Base Color"].default_value = (0.16, 0.16, 0.165, 1)
    fb.inputs["Roughness"].default_value = 0.7
    floor.data.materials.append(fm)
    # backdrop curve
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 2.0, 3.0), rotation=(math.radians(90), 0, 0))
    wall = bpy.context.active_object
    wall.name = "Preview_Backdrop"
    wall.data.materials.append(fm)
    for ob in (floor, wall):
        for c in ob.users_collection:
            c.objects.unlink(ob)
        col.objects.link(ob)

    def area(name, loc, energy, size, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        d = Vector((0, 0, 0.19)) - Vector(loc)
        lo.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        col.objects.link(lo)
        return lo

    area("Key", (1.1, -1.3, 1.4), 90, 1.0, (1.0, 0.97, 0.92))
    area("Fill", (-1.4, -0.9, 0.7), 30, 1.5, (0.9, 0.95, 1.0))
    area("Rim", (-0.6, 1.4, 1.2), 60, 0.8)
    area("Interior", (0.25, -1.2, 0.35), 12, 0.5)
    return col


def camera(scn, loc, target, lens=55):
    cd = bpy.data.cameras.new("PreviewCam")
    cd.lens = lens
    cam = bpy.data.objects.new("PreviewCam", cd)
    scn.collection.objects.link(cam)
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    scn.camera = cam
    return cam


def render(scn, path, door_angle, handle_angle, cam_loc, target, lens=55):
    door = bpy.data.objects["SmallSafe_Door"]
    handle = bpy.data.objects["SmallSafe_Handle"]
    door.animation_data_clear() if door.animation_data else None
    handle.animation_data_clear() if handle.animation_data else None
    door.rotation_euler.z = math.radians(-door_angle)
    handle.rotation_euler.y = math.radians(-handle_angle)
    cam = camera(scn, cam_loc, target, lens)
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam)
    print("rendered", path)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    work, outdir = args[0], args[1]
    do_render = "--no-render" not in args
    tex_dir = os.path.join(outdir, "textures")
    for d in ("blender", "fbx", "preview"):
        os.makedirs(os.path.join(outdir, d), exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=os.path.join(work, "stage2_uv_lod1.blend"))
    scn = bpy.context.scene
    mat = build_material(tex_dir)
    for n in PARTS:
        me = bpy.data.objects[n].data
        me.materials.clear()
        me.materials.append(mat)
        me.uv_layers[0].name = "UVMap"
    cols = organize()
    scn.render.engine = 'CYCLES'

    # ---------------- FBX (closed door, static) ----------------------------------------------------
    fbx = os.path.join(outdir, "fbx", "VBI_SmallSafe.fbx")
    for ob in bpy.data.objects:
        ob.select_set(ob.type == 'MESH' or ob.type == 'EMPTY')
    # n-gons are triangulated for the export only (FBX tangent space needs tris/quads)
    tri_mods = []
    for ob in bpy.data.objects:
        if ob.type == 'MESH' and any(len(p.vertices) > 4 for p in ob.data.polygons):
            mod = ob.modifiers.new("FBX_Triangulate", 'TRIANGULATE')
            mod.min_vertices = 5
            mod.ngon_method = 'BEAUTY'
            tri_mods.append((ob, mod))
    # FBX can only carry an image that is linked straight to Base Color -> bypass the AO preview mix
    mat = bpy.data.materials["VBI_SmallSafe"]
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    bc_node = next(n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.label == "BaseColor")
    mix_link = bsdf.inputs["Base Color"].links[0]
    mix_out = mix_link.from_socket
    nt.links.remove(mix_link)
    nt.links.new(bc_node.outputs["Color"], bsdf.inputs["Base Color"])
    bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={'MESH', 'EMPTY'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS', axis_forward='-Z',
                             axis_up='Y', use_space_transform=True, mesh_smooth_type='FACE', use_tspace=True,
                             use_mesh_modifiers=True, add_leaf_bones=False, bake_anim=False,
                             path_mode='RELATIVE', embed_textures=False, use_custom_props=True)
    for ob, mod in tri_mods:
        ob.modifiers.remove(mod)
    nt.links.new(mix_out, bsdf.inputs["Base Color"])
    print("fbx", fbx)

    # ---------------- editable blend ---------------------------------------------------------------
    door_animation()
    blend = os.path.join(outdir, "blender", "VBI_SmallSafe.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, relative_remap=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile()
    print("blend", blend)

    if not do_render:
        return
    # ---------------- previews (not saved into the .blend) ------------------------------------------
    setup_render(scn, int(os.environ.get("VBI_RENDER_SAMPLES", "96")))
    studio(scn)
    pv = os.path.join(outdir, "preview")
    render(scn, os.path.join(pv, "VBI_SmallSafe_closed.png"), 0, 0, (0.95, -1.35, 0.78), (0.0, 0.0, 0.17))
    render(scn, os.path.join(pv, "VBI_SmallSafe_open.png"), OPEN_ANGLE, 80, (0.95, -1.55, 0.75), (-0.12, -0.05, 0.17),
           lens=45)
    render(scn, os.path.join(pv, "VBI_SmallSafe_detail_interior.png"), OPEN_ANGLE, 80, (0.33, -0.72, 0.36),
           (-0.02, 0.05, 0.16), lens=40)
    render(scn, os.path.join(pv, "VBI_SmallSafe_detail_handle.png"), 0, 0, (0.30, -0.52, 0.30),
           (0.085, -0.2, 0.19), lens=70)


if __name__ == "__main__":
    main()
