#!/usr/bin/env python3
import bpy, bmesh, math, os, sys
from mathutils import Vector, Euler, Matrix
from pathlib import Path

# First run process_trellis_r7 to get clean floor-stripped, decimated s42 pitched -28 deg
sys.path.insert(0, "/workspace/starsim-99/wrecks")
import process_trellis_r7

TMP_GLB = "/tmp/axiom_tessera_wreck_r9_tmp.glb"
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_tessera_wreck.glb")
RAW_GLB = "/workspace/starsim-99/wrecks/axiom_tessera_wreck/v9_work/trellis_lgray_s42.glb"

sys.argv = [sys.argv[0], "--",
    "--unit", "axiom_tessera",
    "--raw-glb", RAW_GLB,
    "--out-glb", TMP_GLB,
    "--target-span", "1.48",
    "--slab-cut", "0.015",
    "--slab-grow", "0.028",
    "--rot-x-deg", "-22",
    "--scale-rgb", "1.02,1.02,1.04",
    "--gamma", "0.96",
    "--target-tris", "12800",
]
process_trellis_r7.main()

# Now import TMP_GLB and add the fallen glowing translucent cyan energy cube on the floor!
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=TMP_GLB)
for o in list(bpy.data.objects):
    if o.type != 'MESH': bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
for o in meshes:
    mw = o.matrix_world.copy(); o.parent = None; o.data.transform(mw); o.matrix_world = Matrix.Identity(4)

pts = [v.co for o in meshes for v in o.data.vertices]
min_x, max_x = min(p.x for p in pts), max(p.x for p in pts)
min_y, max_y = min(p.y for p in pts), max(p.y for p in pts)
print(f"TESSERA BBOX X=[{min_x:.3f},{max_x:.3f}] Y=[{min_y:.3f},{max_y:.3f}]")

# In v9f (az=0.7, el=70), camera is at +X looking toward -X, so screen-right is +Y, screen-down is +X!
# The concept cube sits at lower-right (around +0.26*span in X, +0.22*span in Y), size ~0.16m
mat_cube = bpy.data.materials.new("TesseraEnergyCube")
mat_cube.use_nodes = True
nt = mat_cube.node_tree; nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial')
bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
bsdf.inputs['Base Color'].default_value = (0.28, 0.62, 0.82, 1.0)
bsdf.inputs['Roughness'].default_value = 0.22
bsdf.inputs['Metallic'].default_value = 0.15
if 'Emission Color' in bsdf.inputs:
    bsdf.inputs['Emission Color'].default_value = (0.22, 0.58, 0.82, 1.0)
    bsdf.inputs['Emission Strength'].default_value = 0.55
nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

bm = bmesh.new()
bmesh.ops.create_cube(bm, size=0.165)
bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.012, segments=2, affect='EDGES')
me = bpy.data.meshes.new("EnergyCube")
bm.to_mesh(me); bm.free()
co = bpy.data.objects.new("EnergyCube", me)
bpy.context.collection.objects.link(co)
co.data.materials.append(mat_cube)
R_c = Euler((math.radians(8), math.radians(-6), math.radians(28)), 'XYZ').to_matrix().to_4x4()
co.data.transform(R_c)
# Place cube at lower-right on floor (z_min = 0.0)
cpts = [v.co for v in co.data.vertices]
cmz = min(p.z for p in cpts)
co.data.transform(Matrix.Translation((0.34, -0.26, -cmz)))
co.data.update()

# Re-ground strictly Y-min == 0.0 (Blender Z-min == 0.0)
all_m = [o for o in bpy.data.objects if o.type == 'MESH']
all_pts = [v.co for o in all_m for v in o.data.vertices]
mz = min(p.z for p in all_pts)
for o in all_m:
    for v in o.data.vertices:
        v.co.z = max(0.0, v.co.z - mz)
    o.data.update()

bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
print("BUILT TESSERA v9g:", OUT_GLB)
