import os, shutil, json, zipfile, glob, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rvmat

SRC = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(SRC, 'out')
DST = sys.argv[1]           # repo folder
ZIPS = sys.argv[2]          # zip output dir
MODELS = {
    'bp_bretterlager': dict(sub='bretterlager', spec='0.6', power=60, fresnel='1.3,0.7'),
    'bp_blechlager': dict(sub='blechlager', spec='1', power=90, fresnel='2.2,0.8'),
    'bp_baumstammlager': dict(sub='baumstammlager', spec='0.8', power=70, fresnel='1.5,0.7'),
}
os.makedirs(DST, exist_ok=True)
os.makedirs(ZIPS, exist_ok=True)
for name, cfg in MODELS.items():
    src = os.path.join(OUT, name)
    dst = os.path.join(DST, name)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(os.path.join(dst, 'data'))
    for ext in ('.fbx', '.obj', '.mtl', '.blend'):
        shutil.copy2(os.path.join(src, name + ext), dst)
    for suf in ('_co', '_nohq', '_smdi'):
        shutil.copy2(os.path.join(src, 'data', name + suf + '.png'), os.path.join(dst, 'data'))
    rvmat.write(os.path.join(dst, 'data', name + '.rvmat'), name, 'BP_Lager\\%s\\data' % cfg['sub'],
                spec=cfg['spec'], power=cfg['power'], fresnel=cfg['fresnel'])
    for i in (1, 2, 3):
        p = os.path.join(OUT, 'preview_%s_%d.png' % (name, i))
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(dst, 'preview_%d.png' % i))
    csv = os.path.join(src, name + '_proxy_positionen.csv')
    if os.path.exists(csv):
        shutil.copy2(csv, dst)
    shutil.copy2(os.path.join(src, 'stats.json'), dst)
    z = os.path.join(ZIPS, name + '.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(glob.glob(os.path.join(dst, '**', '*'), recursive=True)):
            if os.path.isfile(f):
                zf.write(f, os.path.relpath(f, DST))
        readme = os.path.join(DST, 'README.md')
        if os.path.exists(readme):
            zf.write(readme, os.path.join(name, 'README.md'))
    print(name, 'zip %.1f MB' % (os.path.getsize(z) / 1e6))
