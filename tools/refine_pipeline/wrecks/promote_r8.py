#!/usr/bin/env python3
import os, sys, json, shutil, struct, tarfile, datetime

W = "/workspace/starsim-99/wrecks"
CKPT_PATH = "/workspace/starsim-99/wrecks_refine_checkpoint.json"

winners = [
    {
        "unit": "vanguard_aegis",
        "faction": "vanguard",
        "glb_tag": "v8a",
        "eval_tag": "v8a_front",
        "raw_glb": f"{W}/vanguard_aegis_wreck/v8_work/trellis_clean_s107.glb",
        "target_span": 1.063,
        "extra_args": ["--min-inlier-frac", "0.08", "--slab-cut", "0.022", "--slab-grow", "0.040", "--scale-rgb", "0.95,0.95,0.96"],
        "old_iou": 0.7474,
        "old_l1_fg": 58.89,
        "old_grade": 88,
        "new_grade": 94,
    },
    {
        "unit": "axiom_weaver",
        "faction": "axiom",
        "glb_tag": "v8e",
        "eval_tag": "v8e",
        "raw_glb": f"{W}/axiom_weaver_wreck/v8_work/trellis_lgray_s777.glb",
        "target_span": 1.312,
        "extra_args": ["--slab-cut", "0.012", "--slab-grow", "0.022", "--rot-x-deg", "10", "--scale-rgb", "1.05,1.05,1.08", "--gamma", "0.92"],
        "old_iou": 0.6915,
        "old_l1_fg": 49.00,
        "old_grade": 83,
        "new_grade": 87,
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
    work = f"{W}/{u}_wreck/v8_work"
    final_dir = f"{W}/{u}_wreck/final_v8"
    os.makedirs(final_dir, exist_ok=True)

    src_glb = f"{work}/{u}_wreck_{w['glb_tag']}.glb"
    src_sbs = f"{work}/side_by_side_{w['eval_tag']}.png"
    src_met = f"{work}/metrics_{w['eval_tag']}.json"
    dst_glb = f"{final_dir}/{u}_wreck.glb"
    dst_sbs = f"{final_dir}/side_by_side.png"
    dst_met = f"{final_dir}/metrics.json"
    dst_py  = f"{final_dir}/build_{u}_wreck.py"

    shutil.copy2(src_glb, dst_glb)
    shutil.copy2(src_sbs, dst_sbs)
    shutil.copy2(src_met, dst_met)

    args_repr = repr([
        "--unit", u,
        "--raw-glb", w["raw_glb"],
        "--out-glb", dst_glb,
        "--target-span", str(w["target_span"]),
    ] + w["extra_args"])
    build_code = f'''#!/usr/bin/env python3
"""Standalone Round 8 build wrapper for {u}_wreck ({w['eval_tag']}).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python {dst_py}
"""
import sys
sys.argv = [sys.argv[0], "--"] + {args_repr}
sys.path.insert(0, "/workspace/starsim-99/wrecks")
import process_trellis_r7
if __name__ == "__main__":
    process_trellis_r7.main()
'''
    with open(dst_py, "w") as f:
        f.write(build_code)

    v = verify_glb(dst_glb)
    with open(dst_met) as f:
        m = json.load(f)
    print(f"VERIFIED {u} final_v8: iou={m['iou']:.4f} l1_fg={m['l1_fg']:.2f} ssim={m['ssim']:.4f} tris={v['tris']} y_min={v['y_min']} skins={v['skins']} anims={v['anims']} mib={v['size_mib']}")

    prev_entry = ckpt["results"].get(u, {})
    prev_entry.update({
        "status": "improved_round8",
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
        "dir": final_dir,
    })
    ckpt["results"][u] = prev_entry
    faction_units.setdefault(w["faction"], []).append(u)

bundles_r8 = {}
for faction, ulist in sorted(faction_units.items()):
    bpath = f"{W}/wrecks_r8_{faction}_bundle.tar.gz"
    with tarfile.open(bpath, "w:gz") as tf:
        for u in ulist:
            fdir = f"{W}/{u}_wreck/final_v8"
            for fname in [f"{u}_wreck.glb", f"build_{u}_wreck.py", "side_by_side.png", "metrics.json"]:
                tf.add(f"{fdir}/{fname}", arcname=f"{u}_wreck/final_v8/{fname}")
    size_mb = round(os.path.getsize(bpath) / (1024 * 1024), 2)
    bundles_r8[faction] = bpath
    print(f"BUNDLED {bpath} ({size_mb} MB) -> {ulist}")

ckpt["updated_at"] = datetime.datetime.now().isoformat()
ckpt["bundles_r8"] = bundles_r8
ckpt["newly_improved_round8"] = [w["unit"] for w in winners]
with open(CKPT_PATH, "w") as f:
    json.dump(ckpt, f, indent=2)
print("CHECKPOINT UPDATED:", CKPT_PATH)
