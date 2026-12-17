"""
VBI Small Safe - step 5: bake the tangent-space normal map (Cycles).

    python 05_bake_normal.py <work_dir> <out_dir>

Normal = rounded hard edges (Cycles Bevel node, 2.5 mm, baked per loose piece)
       + detail relief from the step-4 height map (scratches, paint chips, powder structure, dents, screws,
         holes, engravings, felt fibres), converted to tangent space here: the gradient of the height along
         the UV axes, measured in metres via the baked position map (MikkTSpace T = dP/du, B = dP/dv),
         blended onto the baked normals (whiteout blend).
Writes <out>/textures/VBI_SmallSafe_Normal.png (OpenGL / Blender, +Y) and work/normal_gl.npy
"""
import os
import sys
import time

import bpy  # noqa: E402
import numpy as np
from PIL import Image
from scipy import ndimage

TEX = 2048
PARTS = ("SmallSafe_Body", "SmallSafe_Door", "SmallSafe_Handle")


def combine_detail(base, cov, work):
    """tangent-space detail normal from the height map (Blender row order: row index grows with v)"""
    h = np.load(os.path.join(work, "height_mm.npy")).astype(np.float64) * 0.001      # metres
    pos = np.load(os.path.join(work, "bake_pos.npy"))[..., :3].astype(np.float64)
    slopes = []
    for axis in (1, 0):                           # 1 = along u (tangent), 0 = along v (bitangent)
        hp, hm = np.roll(h, -1, axis), np.roll(h, 1, axis)
        pp, pm = np.roll(pos, -1, axis), np.roll(pos, 1, axis)
        cp, cm = np.roll(cov, -1, axis), np.roll(cov, 1, axis)
        dpp = np.linalg.norm(pp - pos, axis=2)
        dpm = np.linalg.norm(pos - pm, axis=2)
        okp = cp & (dpp < 0.004) & (dpp > 1e-6)
        okm = cm & (dpm < 0.004) & (dpm > 1e-6)
        both = okp & okm
        sl = np.zeros_like(h)
        sl[both] = (hp - hm)[both] / (dpp + dpm)[both]
        only_p = okp & ~okm
        sl[only_p] = (hp - h)[only_p] / dpp[only_p]
        only_m = okm & ~okp
        sl[only_m] = (h - hm)[only_m] / dpm[only_m]
        sl[~cov] = 0
        slopes.append(np.clip(sl, -1.5, 1.5))
    d = np.stack([-slopes[0], -slopes[1], np.ones_like(h)], axis=2)
    d /= np.linalg.norm(d, axis=2, keepdims=True)
    n = np.stack([base[..., 0] + d[..., 0], base[..., 1] + d[..., 1], base[..., 2] * d[..., 2]], axis=2)
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-9)
    n[~cov] = (0, 0, 1)
    return n


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    work, outdir = args[0], args[1]
    cached = os.path.join(work, "normal_base_bevel.npy")
    if os.environ.get("VBI_REUSE_BEVEL") == "1" and os.path.exists(cached):
        arr = np.load(cached)
        cov = arr[..., 3] > 0.5
        finish(arr, cov, work, outdir)
        return
    bpy.ops.wm.open_mainfile(filepath=os.path.join(work, "stage2_uv_lod1.blend"))
    scn = bpy.context.scene
    scn.render.engine = 'CYCLES'
    scn.cycles.device = 'CPU'
    scn.cycles.samples = int(os.environ.get("VBI_SAMPLES", "24"))
    scn.cycles.use_denoising = False

    target = bpy.data.images.new("normal", TEX, TEX, alpha=True, float_buffer=True)
    target.colorspace_settings.name = 'Non-Color'
    target.generated_color = (0.5, 0.5, 1.0, 0.0)

    mat = bpy.data.materials.new("VBI_NormalBake")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    bev = nt.nodes.new("ShaderNodeBevel")
    bev.samples = 16
    bev.inputs["Radius"].default_value = 0.0025
    nt.links.new(bev.outputs["Normal"], bsdf.inputs["Normal"])
    tgt = nt.nodes.new("ShaderNodeTexImage")
    tgt.image = target
    nt.nodes.active = tgt

    for n in PARTS:
        ob = bpy.data.objects[n]
        ob.data.materials.clear()
        ob.data.materials.append(mat)
    # split every part into its loose pieces: the Bevel node only rounds edges of the same object, so
    # attached pieces (keypad, rosette, hinge leaves, shelf lip) do not create false fillets on the door/body
    bake_objs = []
    for n in PARTS:
        ob = bpy.data.objects[n]
        for o in bpy.data.objects:
            o.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.separate(type='LOOSE')
        bpy.ops.object.mode_set(mode='OBJECT')
        bake_objs += [o for o in bpy.context.selected_objects]
    names = {o.name for o in bake_objs}
    print("bake pieces:", len(names))
    for ob in bpy.data.objects:
        ob.select_set(ob.name in names)
    bpy.context.view_layer.objects.active = bake_objs[0]

    t = time.time()
    bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT', normal_r='POS_X', normal_g='POS_Y',
                        normal_b='POS_Z', margin=0, use_clear=True, target='IMAGE_TEXTURES')
    arr = np.empty(TEX * TEX * 4, np.float32)
    target.pixels.foreach_get(arr)
    arr = arr.reshape(TEX, TEX, 4)
    cov = arr[..., 3] > 0.5
    print(f"normal bake {time.time() - t:.1f}s coverage {cov.mean():.3f}")
    np.save(cached, arr.astype(np.float32))
    finish(arr, cov, work, outdir)


def finish(arr, cov, work, outdir):
    base = arr[..., :3].astype(np.float64) * 2 - 1
    n = combine_detail(base, cov, work)
    # pad every empty texel with its nearest baked texel (protects mip maps / DXT blocks)
    _, (iy, ix) = ndimage.distance_transform_edt(~cov, return_indices=True)
    n = n[iy, ix] * 0.5 + 0.5
    np.save(os.path.join(work, "normal_gl.npy"), np.flipud(n).astype(np.float32))
    img8 = np.clip(np.rint(np.flipud(n) * 255), 0, 255).astype(np.uint8)
    os.makedirs(os.path.join(outdir, "textures"), exist_ok=True)
    Image.fromarray(img8, "RGB").save(os.path.join(outdir, "textures", "VBI_SmallSafe_Normal.png"), optimize=True)
    print("saved normal map")


if __name__ == "__main__":
    main()
