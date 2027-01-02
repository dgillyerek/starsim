import os, json, struct, shutil, subprocess, tarfile
from datetime import datetime, timezone

ROOT = "/workspace/starsim-99/building_states"
STUDIO = "/workspace/starsim-99/_studio"
CKPT_PATH = "/workspace/starsim-99/building_states_checkpoint.json"

# Re-center Xenovir S1, S2, Ruin camera target Y to each mesh's actual vertical midpoint so framing matches concept crop!
xeno_recenter = [
    ("xenovir_t12_gestation_polyp_construct_s1", 0.34, 4.30),
    ("xenovir_t12_gestation_polyp_construct_s2", 0.48, 4.35),
    ("xenovir_t12_gestation_polyp_ruin",         0.42, 4.45),
]
for aid, ty, dist in xeno_recenter:
    adir = f"{ROOT}/xenovir/{aid}/renders/v2_cam"
    os.makedirs(adir, exist_ok=True)
    with open(f"{adir}/best_camera.json", "w") as f:
        json.dump({"iou_512": 0.0, "camera": {"az": 16.0, "el": 34.0, "dist": dist, "fov": 26.0, "target": [-0.02, ty, 0.08]}}, f, indent=2)
    subprocess.run([
        "/workspace/starsim-99/.venv/bin/python", f"{ROOT}/eval_asset.py",
        "xenovir", aid, f"{ROOT}/xenovir/final/{aid}.glb", "v3", "NONE", "NONE", adir
    ], check=True)

# Map each asset to its best evaluation tag
BEST_TAGS = {
    "vanguard": [
        ("vanguard_t12_drop_armory_construct_s1", "v2", "Stage 1: foundation pad, entry ramp, X-braced steel perimeter frame, rear drop-pod support gantry, 4 corner beacons + HologramVolume", 78),
        ("vanguard_t12_drop_armory_construct_s2", "v2", "Stage 2: lower armored walls, exposed steel roof truss cage, 3 yellow robotic weld arms, yellow lattice tower crane + HologramVolume", 80),
        ("vanguard_t12_drop_armory_damaged",      "v2", "Damaged: standing Drop Armory with battle-scorched hull, recessed blast craters, interior doorway & rear-bay fire glows", 84),
        ("vanguard_t12_drop_armory_ruin",         "v3", "Ruin (PR #77 replacement): collapsed center bay, half-sheared rear drop-pod tower, twisted steel girders, fiery ember pit, concrete & armor debris", 80),
    ],
    "axiom": [
        ("axiom_t12_chassis_compiler_construct_s1", "v2", "Stage 1: circular black-and-gold base platform, entry ramp, recessed cyan rings + HologramVolume for 3 pylons & crystal", 88),
        ("axiom_t12_chassis_compiler_construct_s2", "v2", "Stage 2: base platform, lower solid halves of 3 obsidian-and-gold pylons, 3 interlocking golden armillary rings + HologramVolume", 87),
        ("axiom_t12_chassis_compiler_damaged",      "v2", "Damaged: standing Chassis Compiler with sheared & inward-bent right pylon, exposed cables/arcs, central crystal, left-pylon crater & base fires", 86),
        ("axiom_t12_chassis_compiler_ruin",         "v3", "Ruin (PR #77 replacement): 3 jagged snapped pylon stumps with rebar, toppled severed pylon across center, shattered front-right obsidian slabs & residual arcs", 82),
    ],
    "xenovir": [
        ("xenovir_t12_gestation_polyp_construct_s1", "v3", "Stage 1: low bio-sac egg mound with translucent teal-cyan dome, dark purple chitin webbing & spikes, basalt rocks & mycelium roots", 76),
        ("xenovir_t12_gestation_polyp_construct_s2", "v3", "Stage 2: mid-growth Gestation Polyp with enlarged glowing bio-sac dome, formed toothed maw with cyan glow, 68%-height arching dorsal spine", 78),
        ("xenovir_t12_gestation_polyp_damaged",      "v2", "Damaged: standing Gestation Polyp with burst/ruptured outer bio-sacs (jagged torn rims) and leaked glowing ichor", 85),
        ("xenovir_t12_gestation_polyp_ruin",         "v3", "Ruin (PR #77 replacement): collapsed & fractured dorsal spine arch, deflated dry papery husks, dead dark maw, desiccated chitin & shards", 81),
    ],
}

with open(CKPT_PATH) as f:
    ck = json.load(f)

summary = {}
for fac, items in BEST_TAGS.items():
    fdir = f"{ROOT}/{fac}/final"
    fac_metrics = {}
    bundle_path = f"{fdir}/{fac}_building_states_bundle.tar.gz"
    with tarfile.open(bundle_path, "w:gz") as tar:
        for aid, tag, desc, honest_grade in items:
            glb = f"{fdir}/{aid}.glb"
            script = f"{fdir}/build_{aid}.py"
            sbs_src = f"{ROOT}/{fac}/{aid}/renders/{tag}_compare.png"
            sbs_dst = f"{fdir}/{aid}_side_by_side.png"
            m_src = f"{ROOT}/{fac}/{aid}/renders/{tag}_metrics.json"
            shutil.copy2(sbs_src, sbs_dst)
            with open(m_src) as f:
                m = json.load(f)
            m["asset_id"] = aid
            m["faction"] = fac
            m["description"] = desc
            m["honest_grade_out_of_100"] = honest_grade
            m["glb_path"] = glb
            m["script_path"] = script
            m["side_by_side_path"] = sbs_dst
            m["valid_under_8mib"] = m["size_mib"] <= 8.0
            fac_metrics[aid] = m
            tar.add(glb, arcname=os.path.basename(glb))
            tar.add(script, arcname=os.path.basename(script))
            # Update checkpoint
            ck["factions"][fac]["assets"][aid].update({
                "stage": "final",
                "final_glb": glb,
                "iou": m["iou"],
                "l1_fg": m["l1_fg"],
                "tris": m["tris"],
                "size_mib": m["size_mib"],
                "grade": honest_grade,
            })
    with open(f"{fdir}/metrics.json", "w") as f:
        json.dump(fac_metrics, f, indent=2)
    summary[fac] = {
        "bundle": bundle_path,
        "bundle_mib": round(os.path.getsize(bundle_path) / (1024 * 1024), 2),
        "assets": {k: {"iou": v["iou"], "l1_fg": v["l1_fg"], "tris": v["tris"], "mib": v["size_mib"], "y_min": v["bbox_min"][1], "grade": v["honest_grade_out_of_100"]} for k, v in fac_metrics.items()}
    }

ck["updated_at"] = datetime.now(timezone.utc).isoformat()
ck["progress"] = "12/12 assets final (HF ZeroGPU quota exhausted at 0s; built from intact GLBs + Blender 4.2.3 kitbash/sculpt)"
with open(CKPT_PATH + ".tmp", "w") as f:
    json.dump(ck, f, indent=2)
os.replace(CKPT_PATH + ".tmp", CKPT_PATH)

print("=== FINAL SUMMARY ===")
print(json.dumps(summary, indent=2))
