import sys, os, time, importlib, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import blender_io as bio

def main(modname, outroot, render=True, samples=48, views=None):
    t0 = time.time()
    mod = importlib.import_module(modname)
    m = mod.build()
    m.build_atlas(S=2048, pad=5)
    st = m.stats()
    print('stats', st, 'build+atlas %.1fs' % (time.time() - t0))
    outdir = os.path.abspath(os.path.join(outroot, m.name))
    texdir = os.path.join(outdir, 'data')
    os.makedirs(texdir, exist_ok=True)
    bio.save_textures(m, texdir, m.name)
    bio.reset()
    mat = bio.make_material(m.name, texdir, m.name)
    obj = bio.make_object(m, m.name + '_LOD0', mat)
    col = bio.make_collision(m, m.name + '_Geometry')
    print('collision components', len(m.collision))
    bio.export([obj, col], outdir, m.name)
    helpers = None
    if getattr(m, 'proxies', None):
        if getattr(m, 'proxy_kind', 'sheet') == 'log':
            hcoll, helpers = bio.make_log_helpers(m, *m.proxy_size)
        else:
            hcoll, helpers = bio.make_proxy_helpers(m, m.proxy_size)
        with open(os.path.join(outdir, m.name + '_proxy_positionen.csv'), 'w') as f:
            f.write('name;blender_x;blender_y;blender_z;objectbuilder_x;objectbuilder_y;objectbuilder_z\n')
            for n, c in m.proxies:
                f.write('%s;%.3f;%.3f;%.3f;%.3f;%.3f;%.3f\n' % (n, c[0], c[1], c[2], c[0], c[2], c[1]))
    bio.save_blend(os.path.join(outdir, m.name + '.blend'))
    json.dump(dict(st, ppm=m.ppm, collision=len(m.collision)), open(os.path.join(outdir, 'stats.json'), 'w'), indent=1)
    if render:
        col.hide_render = True
        bio.setup_render_scene(obj, samples)
        if helpers:
            for h in helpers:
                h.hide_render = True
        vlist = list(views or mod.VIEWS)
        for i, (loc, at, lens) in enumerate(vlist):
            bio.render_view(os.path.join(os.path.abspath(outroot), 'preview_%s_%d.png' % (m.name, i + 1)), obj, loc, at, lens)
        if helpers and hasattr(mod, 'VIEW_PROXY'):
            for h in helpers:
                h.hide_render = False
            loc, at, lens = mod.VIEW_PROXY
            bio.render_view(os.path.join(os.path.abspath(outroot), 'preview_%s_%d.png' % (m.name, len(vlist) + 1)), obj, loc, at, lens)
    print('done %.1fs' % (time.time() - t0))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], render=(len(sys.argv) < 4 or sys.argv[3] != 'norender'))
