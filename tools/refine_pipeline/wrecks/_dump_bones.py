
import bpy, os, json
REPO = "/workspace/starsim-99/repo"
units = [
  "axiom_vector", "axiom_tessera", "axiom_weaver",
  "vanguard_ranger", "vanguard_aegis", "vanguard_valkyrie",
  "xenovir_nyx", "xenovir_vesper", "xenovir_maw"
]
out = {}
for u in units:
  bpy.ops.wm.read_factory_settings(use_empty=True)
  bpy.ops.import_scene.gltf(filepath=f"{REPO}/assets/models/{u}.glb")
  arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
  meshes = [o for o in bpy.data.objects if o.type == 'MESH']
  bones = [b.name for b in arms[0].data.bones] if arms else []
  m_info = [(m.name, len(m.data.polygons), [ms.material.name if ms.material else None for ms in m.material_slots]) for m in meshes]
  imgs = [(im.name, im.size[0], im.size[1]) for im in bpy.data.images]
  out[u] = {"bones": bones, "meshes": m_info, "imgs": imgs}
print("BONE_DUMP_JSON:" + json.dumps(out))
