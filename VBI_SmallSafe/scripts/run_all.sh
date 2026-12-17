#!/usr/bin/env bash
# Rebuilds the complete VBI_SmallSafe asset: model, UVs, textures, .blend, FBX, previews, DayZ files.
#
#   PY=/path/to/python ./run_all.sh [work_dir]
#
# PY must be a Python that can "import bpy" (pip install bpy==5.3.* numpy scipy pillow).
# With a normal Blender install, run the steps one by one with
#   blender -b -P <script> -- <args>      (04 needs only numpy/scipy/pillow).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(dirname "$HERE")"
WORK="${1:-${TMPDIR:-/tmp}/vbi_smallsafe_work}"
PY="${PY:-python}"
mkdir -p "$WORK/lods" "$OUT/preview"

"$PY" "$HERE/01_build_model.py" "$WORK"                       # LOD1 geometry
VBI_LOD=2 "$PY" "$HERE/01_build_model.py" "$WORK/lods"        # reduced geometry for DayZ LOD 2
VBI_LOD=3 "$PY" "$HERE/01_build_model.py" "$WORK/lods"        # reduced geometry for DayZ LOD 3
"$PY" "$HERE/02_uv_layout.py" "$WORK"                          # shared UV layout
"$PY" "$HERE/check_uv.py" "$WORK/stage2_uv_lod1.blend" "$OUT/preview/VBI_SmallSafe_uv_layout.png"
"$PY" "$HERE/03_bake_data_maps.py" "$WORK"                     # position/normal/id/mask/AO bakes (~6 min)
"$PY" "$HERE/04_compose_textures.py" "$WORK" "$OUT"            # BaseColor/Roughness/Metallic/AO
"$PY" "$HERE/05_bake_normal.py" "$WORK" "$OUT"                 # Normal map (~2.5 min)
"$PY" "$HERE/06_finalize_blend_fbx.py" "$WORK" "$OUT"          # .blend, FBX, previews
"$PY" "$HERE/07_dayz_export.py" "$WORK"                        # p3d, rvmat, model.cfg, paa
