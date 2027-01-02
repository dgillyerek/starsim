#!/usr/bin/env python3
import bpy, json

def audit(glb):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    bpy.context.view_layer.update()
    mins = [1e9]*3; maxs = [-1e9]*3
    node_info = {}
    for o in bpy.data.objects:
        if o.type == "MESH":
            mw = o.matrix_world
            nmin = [1e9]*3; nmax = [-1e9]*3
            for v in o.data.vertices:
                w = mw @ v.co
                t = (w.x, w.z, -w.y)
                for k in range(3):
                    mins[k] = min(mins[k], t[k]); maxs[k] = max(maxs[k], t[k])
                    nmin[k] = min(nmin[k], t[k]); nmax[k] = max(nmax[k], t[k])
            node_info[o.name] = {
                "parent": o.parent.name if o.parent else None,
                "min": [round(x, 3) for x in nmin],
                "max": [round(x, 3) for x in nmax],
            }
    return {
        "bbox_min": [round(x, 3) for x in mins],
        "bbox_max": [round(x, 3) for x in maxs],
        "height_y": round(maxs[1] - mins[1], 3),
        "footprint_xz": [round(maxs[0] - mins[0], 3), round(maxs[2] - mins[2], 3)],
        "y_min": round(mins[1], 3),
        "x_max_muzzle": round(maxs[0], 3),
        "nodes": node_info,
    }

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/turrets/round_r1"
report = {}
for asset in ["vanguard_turret_bastion", "axiom_turret_sentinel", "xenovir_turret_spine"]:
    b = audit(f"{ROOT}/repo/assets/models/{asset}.glb")
    n = audit(f"{R1}/{asset}/{asset}.glb")
    report[asset] = {"baseline": b, "round_r1": n}
    dh = round(n["height_y"] - b["height_y"], 3)
    dy = round(n["y_min"] - b["y_min"], 3)
    dx = round(n["x_max_muzzle"] - b["x_max_muzzle"], 3)
    bh, nh = b["height_y"], n["height_y"]
    by, ny = b["y_min"], n["y_min"]
    bx, nx = b["x_max_muzzle"], n["x_max_muzzle"]
    bf, nf = b["footprint_xz"], n["footprint_xz"]
    print(f"AUDIT {asset}: height {bh} -> {nh} (d={dh}) | y_min {by} -> {ny} (d={dy}) | x_max {bx} -> {nx} (d={dx}) | footprint {bf} -> {nf}")
json.dump(report, open(f"{R1}/rig_and_bounds_audit.json", "w"), indent=2)
