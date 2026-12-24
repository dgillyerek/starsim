import math
import os
import sys
import bpy

# Parse target path after "--"
argv = sys.argv
if "--" in argv:
    target_glb = argv[argv.index("--") + 1]
else:
    target_glb = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "models", "vanguard_hq_ares_lander.glb")
    )

print(f"[sharpen] Loading {target_glb}")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=target_glb)

mesh_objs = [o for o in bpy.data.objects if o.type == "MESH"]
print(f"[sharpen] Found {len(mesh_objs)} mesh object(s)")

for obj in mesh_objs:
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Clean degenerate/duplicate verts and ensure consistent normals
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.0004)
    bpy.ops.mesh.dissolve_degenerate(threshold=0.0001)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Apply hard-surface Edge Split (34 deg) so armor faces stay flat and edges crisp
    mod = obj.modifiers.new(name="EdgeSplit_HardSurface", type="EDGE_SPLIT")
    mod.use_edge_angle = True
    mod.split_angle = math.radians(34.0)
    mod.use_edge_sharp = True
    bpy.ops.object.modifier_apply(modifier=mod.name)

    mesh = obj.data
    print(f"[sharpen] {obj.name}: {len(mesh.vertices)} verts, {len(mesh.polygons)} polys")

print(f"[sharpen] Exporting {target_glb}")
bpy.ops.export_scene.gltf(
    filepath=target_glb,
    export_format="GLB",
    export_apply=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
    export_yup=True,
)
print("[sharpen] Done!")
