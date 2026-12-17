"""
VBI Small Safe - step 3: bake data maps (Cycles) that drive the texture generation.

    python 03_bake_data_maps.py <work_dir>

Writes float32 .npy arrays (2048x2048x4, row 0 = bottom of the texture, Blender convention):
  pos   world position in the CLOSED state (+0.5 offset)
  nrm   world shading normal in the closed state (*0.5+0.5)
  id    R = zone id / 32, G = part index / 8, A = coverage
  mask  R = edge mask (bevel normal vs. true normal), G = local AO 1.5 cm, B = local AO 6 cm
  ao    ambient occlusion 15 cm, door swung far away (open-door look, no self-occlusion of the cavity)
"""
import os
import sys
import time

import bpy  # noqa: E402
import numpy as np

TEX = 2048
PARTS = ("SmallSafe_Body", "SmallSafe_Door", "SmallSafe_Handle")


def setup_scene():
    scn = bpy.context.scene
    scn.render.engine = 'CYCLES'
    scn.cycles.device = 'CPU'
    scn.render.threads_mode = 'AUTO'
    scn.cycles.use_denoising = False
    scn.render.bake.margin = 0
    scn.render.bake.use_clear = True
    return scn


def make_material():
    mat = bpy.data.materials.new("VBI_Bake")
    mat.use_nodes = True
    for ob_name in PARTS:
        ob = bpy.data.objects[ob_name]
        ob.data.materials.clear()
        ob.data.materials.append(mat)
    return mat


def reset_tree(mat, img):
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emi = nt.nodes.new("ShaderNodeEmission")
    emi.inputs["Strength"].default_value = 1.0
    nt.links.new(emi.outputs[0], out.inputs["Surface"])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.nodes.active = tex
    tex.select = True
    return nt, emi


def new_image(name):
    img = bpy.data.images.new(name, TEX, TEX, alpha=True, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    img.generated_color = (0, 0, 0, 0)
    return img


def bake(scn, samples, name, work):
    scn.cycles.samples = samples
    for ob in bpy.data.objects:
        ob.select_set(ob.name in PARTS)
    bpy.context.view_layer.objects.active = bpy.data.objects[PARTS[0]]
    t = time.time()
    bpy.ops.object.bake(type='EMIT', margin=0, use_clear=True, target='IMAGE_TEXTURES')
    img = bpy.data.images[name]
    arr = np.empty(TEX * TEX * 4, np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape(TEX, TEX, 4)
    np.save(os.path.join(work, f"bake_{name}.npy"), arr)
    print(f"baked {name}: {time.time() - t:.1f}s coverage={(arr[..., 3] > 0.5).mean():.3f}")
    return arr


def vec_combine(nt, a, b, c):
    n = nt.nodes.new("ShaderNodeCombineXYZ")
    for i, s in enumerate((a, b, c)):
        if s is not None:
            nt.links.new(s, n.inputs[i])
    return n.outputs[0]


def main():
    work = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else ".")
    only = os.environ.get("VBI_ONLY", "")
    bpy.ops.wm.open_mainfile(filepath=os.path.join(work, "stage2_uv_lod1.blend"))
    scn = setup_scene()
    mat = make_material()
    for i, n in enumerate(PARTS):
        bpy.data.objects[n].pass_index = i + 1

    def want(n):
        return not only or n in only.split(",")

    # --- position ------------------------------------------------------------------------------
    if want("pos"):
        img = new_image("pos")
        nt, emi = reset_tree(mat, img)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        add = nt.nodes.new("ShaderNodeVectorMath")
        add.operation = 'ADD'
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        nt.links.new(geo.outputs["Position"], add.inputs[0])
        nt.links.new(add.outputs[0], emi.inputs["Color"])
        bake(scn, 1, "pos", work)

    # --- normal --------------------------------------------------------------------------------
    if want("nrm"):
        img = new_image("nrm")
        nt, emi = reset_tree(mat, img)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        ma = nt.nodes.new("ShaderNodeVectorMath")
        ma.operation = 'MULTIPLY_ADD'
        ma.inputs[1].default_value = (0.5, 0.5, 0.5)
        ma.inputs[2].default_value = (0.5, 0.5, 0.5)
        nt.links.new(geo.outputs["Normal"], ma.inputs[0])
        nt.links.new(ma.outputs[0], emi.inputs["Color"])
        bake(scn, 1, "nrm", work)

    # --- ids -----------------------------------------------------------------------------------
    if want("id"):
        img = new_image("id")
        nt, emi = reset_tree(mat, img)
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_type = 'GEOMETRY'
        at.attribute_name = "zone"
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        m1 = nt.nodes.new("ShaderNodeMath")
        m1.operation = 'MULTIPLY'
        m1.inputs[1].default_value = 1 / 32
        m2 = nt.nodes.new("ShaderNodeMath")
        m2.operation = 'MULTIPLY'
        m2.inputs[1].default_value = 1 / 8
        nt.links.new(at.outputs["Fac"], m1.inputs[0])
        nt.links.new(oi.outputs["Object Index"], m2.inputs[0])
        nt.links.new(vec_combine(nt, m1.outputs[0], m2.outputs[0], None), emi.inputs["Color"])
        bake(scn, 1, "id", work)

    # --- edge + local AO masks -----------------------------------------------------------------
    if want("mask"):
        img = new_image("mask")
        nt, emi = reset_tree(mat, img)
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.samples = 16
        bev.inputs["Radius"].default_value = 0.004
        dot = nt.nodes.new("ShaderNodeVectorMath")
        dot.operation = 'DOT_PRODUCT'
        nt.links.new(bev.outputs["Normal"], dot.inputs[0])
        nt.links.new(geo.outputs["True Normal"], dot.inputs[1])
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = 'SUBTRACT'
        inv.inputs[0].default_value = 1.0
        nt.links.new(dot.outputs["Value"], inv.inputs[1])
        sc = nt.nodes.new("ShaderNodeMath")
        sc.operation = 'MULTIPLY'
        sc.use_clamp = True
        sc.inputs[1].default_value = 4.0
        nt.links.new(inv.outputs[0], sc.inputs[0])
        ao1 = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao1.samples = 16
        ao1.only_local = True
        ao1.inputs["Distance"].default_value = 0.015
        ao2 = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao2.samples = 16
        ao2.only_local = True
        ao2.inputs["Distance"].default_value = 0.06
        nt.links.new(vec_combine(nt, sc.outputs[0], ao1.outputs["AO"], ao2.outputs["AO"]), emi.inputs["Color"])
        bake(scn, int(os.environ.get("VBI_SAMPLES", "32")), "mask", work)

    # --- ambient occlusion with the door moved away --------------------------------------------
    if want("ao"):
        door = bpy.data.objects["SmallSafe_Door"]
        door.location.x += 1.5
        bpy.context.view_layer.update()
        img = new_image("ao")
        nt, emi = reset_tree(mat, img)
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 16
        ao.only_local = False
        ao.inputs["Distance"].default_value = 0.15
        nt.links.new(ao.outputs["AO"], emi.inputs["Color"])
        bake(scn, int(os.environ.get("VBI_SAMPLES", "32")), "ao", work)
        door.location.x -= 1.5


if __name__ == "__main__":
    main()
