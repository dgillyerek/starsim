
import bpy, mathutils
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath="/workspace/starsim-99/repo/assets/models/axiom_t12_chassis_compiler.glb")
for obj in bpy.data.objects:
    if obj.type == "MESH":
        me = obj.data
        verts = [obj.matrix_world @ v.co for v in me.vertices]
        xs = [v.x for v in verts]; ys = [v.y for v in verts]; zs = [v.z for v in verts]
        print(f"OBJ {obj.name}: verts={len(verts)}, faces={len(me.polygons)}, X=[{min(xs):.3f},{max(xs):.3f}] Y=[{min(ys):.3f},{max(ys):.3f}] Z=[{min(zs):.3f},{max(zs):.3f}]")
        # In Blender Z is up! Find connected islands or pylon angular clusters above Z=0.28
        hi = [v for v in verts if v.z > 0.30]
        if hi:
            import math
            angs = [math.degrees(math.atan2(v.y, v.x)) for v in hi]
            print(f"   above Z=0.30: count={len(hi)}, z_max={max(v.z for v in hi):.3f}")
            # Bucket angles every 30 deg
            buckets = {}
            for a in angs:
                b = int(round(a / 30.0)) * 30
                buckets[b] = buckets.get(b, 0) + 1
            print("   angle buckets (deg):", sorted(buckets.items()))
