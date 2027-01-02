#!/usr/bin/env python3
import os, sys, json, shutil, struct, tarfile, datetime

W = "/workspace/starsim-99/wrecks"
CKPT_PATH = "/workspace/starsim-99/wrecks_refine_checkpoint.json"

winners = [
    {
        "unit": "xenovir_vesper",
        "faction": "xenovir",
        "tag": "v10p",
        "wrapper_mod": "build_vesper_v10_final",
        "wrapper_dir": f"{W}/xenovir_vesper_wreck/v10_work",
        "wrapper_args": [
            "--out-glb", f"{W}/xenovir_vesper_wreck/final_v10/xenovir_vesper_wreck.glb",
            "--fwd-start", "-0.02", "--len-scale", "0.36", "--narrow-perp", "0.92",
            "--blend", "0.22", "--scale-rgb", "0.90,0.96,1.02", "--gamma", "1.03",
        ],
        "old_iou": 0.7540,
        "old_l1_fg": 48.83,
        "old_grade": 84,
        "new_grade": 89,
    },
    {
        "unit": "axiom_weaver",
        "faction": "axiom",
        "tag": "v10o",
        "wrapper_mod": "build_weaver_shift",
        "wrapper_dir": f"{W}/axiom_weaver_wreck/v10_work",
        "wrapper_args": [
            "--out-glb", f"{W}/axiom_weaver_wreck/final_v10/axiom_weaver_wreck.glb",
            "--tx", "0.0", "--ty", "0.0", "--sz", "1.015",
        ],
        "old_iou": 0.6923,
        "old_l1_fg": 46.06,
        "old_grade": 87,
        "new_grade": 90,
    },
    {
        "unit": "xenovir_nyx",
        "faction": "xenovir",
        "tag": "v10e",
        "wrapper_mod": "build_nyx_v10_clean",
        "wrapper_dir": f"{W}/xenovir_nyx_wreck/v10_work",
        "wrapper_args": [
            "--out-glb", f"{W}/xenovir_nyx_wreck/final_v10/xenovir_nyx_wreck.glb",
            "--blend", "0.10", "--scale-rgb", "1.04,0.99,1.07", "--gamma", "0.97", "--pool-r", "0.26",
        ],
        "old_iou": 0.6577,
        "old_l1_fg": 34.33,
        "old_grade": 89,
        "new_grade": 93,
    },
    {
        "unit": "xenovir_maw",
        "faction": "xenovir",
        "tag": "v10b",
        "wrapper_mod": "regrade_plate_r9",
        "wrapper_dir": W,
        "wrapper_args": [
            "--in-glb", f"{W}/xenovir_maw_wreck/final_v9/xenovir_maw_wreck.glb",
            "--out-glb", f"{W}/xenovir_maw_wreck/final_v10/xenovir_maw_wreck.glb",
            "--concept", f"{W}/xenovir_maw_wreck/concept_crop.png",
            "--cmask", f"{W}/xenovir_maw_wreck/concept_mask_v4.png",
            "--blend", "0.0", "--scale-rgb", "1.00,0.99,1.02", "--sat", "1.04",
            "--gamma", "1.00", "--scale-xyz", "1.02,1.0,1.02",
        ],
        "old_iou": 0.7355,
        "old_l1_fg": 36.84,
        "old_grade": 90,
        "new_grade": 91,
    },
]

def verify_glb(glb_path):
    with open(glb_path, "rb") as f:
        magic, ver, _ = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF" and ver == 2, f"Bad glTF header: {magic} v{ver}"
        clen, _ = struct.unpack("<II", f.read(8))
        j = json.loads(f.read(clen))
    mins = [1e9, 1e9, 1e9]; maxs = [-1e9, -1e9, -1e9]; tris = 0
    for m in j.get("meshes", []):
        for prim in m.get("primitives", []):
            if "POSITION" in prim.get("attributes", {}):
                acc = j["accessors"][prim["attributes"]["POSITION"]]
                for k in range(3):
                    mins[k] = min(mins[k], acc["min"][k])
                    maxs[k] = max(maxs[k], acc["max"][k])
            if "indices" in prim:
                tris += j["accessors"][prim["indices"]]["count"] // 3
    skins = len(j.get("skins", []))
    anims = len(j.get("animations", []))
    assert tris < 15000, f"Too many tris: {tris}"
    assert skins == 0 and anims == 0, f"Unexpected skins={skins} anims={anims}"
    assert abs(mins[1]) < 1e-4, f"Y-min not 0.0: {mins[1]}"
    return {
        "tris": tris,
        "y_min": round(mins[1], 5),
        "skins": skins,
        "anims": anims,
        "size_mib": round(os.path.getsize(glb_path) / (1024 * 1024), 3),
    }

with open(CKPT_PATH) as f:
    ckpt = json.load(f)

faction_units = {}
for w in winners:
    u = w["unit"]
    tag = w["tag"]
    work = f"{W}/{u}_wreck/v10_work"
    final_dir = f"{W}/{u}_wreck/final_v10"
    os.makedirs(final_dir, exist_ok=True)

    src_glb = f"{work}/{u}_wreck_{tag}.glb"
    src_sbs = f"{work}/side_by_side_{tag}.png"
    src_met = f"{work}/metrics_{tag}.json"
    dst_glb = f"{final_dir}/{u}_wreck.glb"
    dst_sbs = f"{final_dir}/side_by_side.png"
    dst_met = f"{final_dir}/metrics.json"
    dst_py  = f"{final_dir}/build_{u}_wreck.py"

    shutil.copy2(src_glb, dst_glb)
    shutil.copy2(src_sbs, dst_sbs)
    shutil.copy2(src_met, dst_met)

    args_repr = repr(w["wrapper_args"])
    mod_path = f"{w['wrapper_dir']}/{w['wrapper_mod']}.py"
    build_code = f'''#!/usr/bin/env python3
"""Standalone Round 10 build wrapper for {u}_wreck ({tag}, locked-camera eval).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python {dst_py}
"""
import sys, runpy
sys.argv = [sys.argv[0], "--"] + {args_repr}
runpy.run_path({mod_path!r}, run_name="__main__")
'''
    with open(dst_py, "w") as df:
        df.write(build_code)

    v = verify_glb(dst_glb)
    with open(dst_met) as f:
        m = json.load(f)
    assert m["iou"] > w["old_iou"], f"{u}: IoU did not improve ({m['iou']} <= {w['old_iou']})"
    assert m["l1_fg"] <= w["old_l1_fg"] + 1.0, f"{u}: L1_fg rose > 1.0 ({m['l1_fg']} vs {w['old_l1_fg']})"
    print(f"VERIFIED {u} final_v10: iou={m['iou']:.4f} l1_fg={m['l1_fg']:.2f} ssim={m['ssim']:.4f} tris={v['tris']} y_min={v['y_min']} skins={v['skins']} anims={v['anims']} mib={v['size_mib']}")

    prev_entry = ckpt["results"].get(u, {})
    prev_entry.update({
        "status": "improved_round10",
        "prev_iou": w["old_iou"],
        "prev_honest_iou": w["old_iou"],
        "new_iou": round(m["iou"], 4),
        "prev_l1_fg": w["old_l1_fg"],
        "new_l1_fg": round(m["l1_fg"], 2),
        "new_ssim": round(m["ssim"], 4),
        "prev_grade": w["old_grade"],
        "new_grade": w["new_grade"],
        "tris": v["tris"],
        "size_mib": v["size_mib"],
        "y_min": 0,
        "camera_locked": True,
        "dir": final_dir,
    })
    ckpt["results"][u] = prev_entry
    faction_units.setdefault(w["faction"], []).append(u)

bundles_r10 = {}
for faction, ulist in sorted(faction_units.items()):
    bpath = f"{W}/wrecks_r10_{faction}_bundle.tar.gz"
    with tarfile.open(bpath, "w:gz") as tf:
        for u in ulist:
            fdir = f"{W}/{u}_wreck/final_v10"
            for fname in [f"{u}_wreck.glb", f"build_{u}_wreck.py", "side_by_side.png", "metrics.json"]:
                tf.add(f"{fdir}/{fname}", arcname=f"{u}_wreck/final_v10/{fname}")
    size_mb = round(os.path.getsize(bpath) / (1024 * 1024), 2)
    bundles_r10[faction] = bpath
    print(f"BUNDLED {bpath} ({size_mb} MB) -> {ulist}")

ckpt["updated_at"] = datetime.datetime.now().isoformat()
ckpt["locked_cameras_file"] = f"{W}/locked_cameras_r10.json"
ckpt["bundles_r10"] = bundles_r10
ckpt["newly_improved_round10"] = [w["unit"] for w in winners]
with open(CKPT_PATH, "w") as f:
    json.dump(ckpt, f, indent=2)
print("CHECKPOINT UPDATED:", CKPT_PATH)
