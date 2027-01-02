
import bpy, json
REPO = "/workspace/starsim-99/repo"
for u in ["axiom_tessera", "vanguard_ranger", "vanguard_aegis", "vanguard_valkyrie", "xenovir_nyx", "xenovir_vesper", "xenovir_maw"]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f"{REPO}/assets/models/{u}.glb")
    arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
    m0 = [o for o in bpy.data.objects if o.type == 'MESH'][0]
    b_info = {}
    for b in arm.data.bones:
        wh = arm.matrix_world @ b.head_local
        wt = arm.matrix_world @ b.tail_local
        b_info[b.name] = ([round(x,2) for x in wh], [round(x,2) for x in wt], b.parent.name if b.parent else None)
    print(f"PROBE {u}: arm_rot={[round(x,2) for x in arm.rotation_euler]} arm_scale={[round(x,2) for x in arm.scale]} mesh_verts={len(m0.data.vertices)} vgroups={len(m0.vertex_groups)}")
    for k in ["Pelvis", "Torso", "Thigh_L", "Shin_L", "UpperArm_L", "Bell", "Tendril_Upper"]:
        if k in b_info:
            print(f"   {k:14s} head={b_info[k][0]} tail={b_info[k][1]} parent={b_info[k][2]}")
