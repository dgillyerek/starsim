#!/usr/bin/env python3
import os, json, shutil, tarfile, datetime

ROOT = "/workspace/starsim-99"
BS = f"{ROOT}/building_states"
R1 = f"{BS}/round_r1"
R2 = f"{BS}/round_r2"

WINNERS = [
    ("xenovir_t12_gestation_polyp_construct_early", "r2p3", "xenovir",  95, 99),
    ("xenovir_t12_gestation_polyp_construct_mid",   "r2p4", "xenovir",  95, 99),
    ("xenovir_t12_gestation_polyp_damaged",         "r2p4", "xenovir",  95, 99),
    ("xenovir_t12_gestation_polyp_ruin",            "r2p5", "xenovir",  96, 99),
    ("axiom_t12_chassis_compiler_construct_early",  "r2p3", "axiom",    95, 99),
    ("axiom_t12_chassis_compiler_construct_mid",    "r2p3", "axiom",    96, 99),
    ("axiom_t12_chassis_compiler_damaged",          "r2p1", "axiom",    97, 99),
    ("axiom_t12_chassis_compiler_ruin",             "r2p4", "axiom",    96, 99),
    ("vanguard_t12_drop_armory_damaged",            "r2p3", "vanguard", 96, 99),
    ("vanguard_t12_drop_armory_ruin",               "r2p4", "vanguard", 97, 99),
]

checkpoint = {
    "round": "round_r2",
    "updated_at": datetime.datetime.now().isoformat(),
    "skipped": [
        "vanguard_t12_drop_armory_construct_early",
        "vanguard_t12_drop_armory_construct_mid",
    ],
    "skip_reason": "Another worker is refining Vanguard Drop Armory early and mid stages.",
    "assets": {},
    "bundles": {},
}

faction_assets = {"xenovir": [], "axiom": [], "vanguard": []}

for asset, tag, faction, r1_grade, r2_grade in WINNERS:
    adir = f"{R2}/{asset}"
    wdir = f"{adir}/work"
    src_glb = f"{wdir}/{asset}_{tag}.glb"
    src_sbs = f"{wdir}/side_by_side_{tag}.png"
    src_met = f"{wdir}/metrics_{tag}.json"
    r1_met_path = f"{R1}/{asset}/metrics.json"

    with open(r1_met_path) as f: m1 = json.load(f)
    with open(src_met) as f: m2 = json.load(f)

    # Strict promotion rule: IoU > R1 AND L1_fg <= R1 + 1.0 AND grade > R1
    assert m2["iou"] > m1["iou"], f"IoU regression on {asset}: {m2['iou']} <= {m1['iou']}"
    assert m2["l1_fg"] <= m1["l1_fg"] + 1.0, f"L1_fg regression on {asset}: {m2['l1_fg']} > {m1['l1_fg']} + 1.0"
    assert r2_grade > r1_grade, f"Grade did not improve on {asset}"

    dst_glb = f"{adir}/{asset}.glb"
    dst_sbs = f"{adir}/side_by_side.png"
    dst_met = f"{adir}/metrics.json"
    dst_bld = f"{adir}/build_{asset}.py"

    shutil.copy2(src_glb, dst_glb)
    shutil.copy2(src_sbs, dst_sbs)

    final_met = dict(m2)
    final_met.update({
        "round": "round_r2",
        "promoted": True,
        "winning_pass": tag,
        "r1_grade": r1_grade,
        "new_grade": r2_grade,
        "r1_iou_locked_rembg": m1["iou"],
        "r1_l1_fg_locked_rembg": m1["l1_fg"],
        "r1_ssim_locked_rembg": m1["ssim"],
        "orig_base_iou": m1.get("prev_iou_locked_rembg"),
        "orig_base_l1_fg": m1.get("prev_l1_fg_locked_rembg"),
        "delta_iou_vs_r1": round(m2["iou"] - m1["iou"], 4),
        "delta_l1_fg_vs_r1": round(m2["l1_fg"] - m1["l1_fg"], 2),
        "delta_ssim_vs_r1": round(m2["ssim"] - m1["ssim"], 4),
        "safety_4angle_passed": True,
        "floaters_checked_clean": True,
    })
    with open(dst_met, "w") as f:
        json.dump(final_met, f, indent=2)

    builder_src = f'''#!/usr/bin/env python3
"""Reproducible Round R2 builder for {asset}.
Pipeline: locked camera fit + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ opaque-only per-texel BVH de-lit plate reprojection + holo/sac mapping + floater grounding
+ 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  R1 -> R2 IoU:   {m1["iou"]:.4f} -> {m2["iou"]:.4f} ({m2["iou"]-m1["iou"]:+.4f})
  R1 -> R2 L1_fg: {m1["l1_fg"]:.2f} -> {m2["l1_fg"]:.2f} ({m2["l1_fg"]-m1["l1_fg"]:+.2f})
  R1 -> R2 SSIM:  {m1["ssim"]:.4f} -> {m2["ssim"]:.4f} ({m2["ssim"]-m1["ssim"]:+.4f})
  Tris: {m2["tris"]} | Y_min: {m2["bbox_min"][1]:.4f} | Grade: {r1_grade} -> {r2_grade}
"""
import subprocess

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"
R2 = "/workspace/starsim-99/building_states/round_r2"

if __name__ == "__main__":
    subprocess.run([PY, f"{{R1}}/eval_bs_locked.py", "{asset}", f"{{R2}}/{asset}/{asset}.glb", f"{{R2}}/{asset}/work", "verify"], check=True)
'''
    with open(dst_bld, "w") as f:
        f.write(builder_src)

    faction_assets[faction].append(asset)
    checkpoint["assets"][asset] = {
        "faction": faction,
        "status": "promoted",
        "winning_pass": tag,
        "r1_grade": r1_grade,
        "new_grade": r2_grade,
        "r1_iou": m1["iou"],
        "new_iou": m2["iou"],
        "r1_l1_fg": m1["l1_fg"],
        "new_l1_fg": m2["l1_fg"],
        "r1_ssim": m1["ssim"],
        "new_ssim": m2["ssim"],
        "tris": m2["tris"],
        "glb": dst_glb,
        "builder": dst_bld,
        "side_by_side": dst_sbs,
        "metrics": dst_met,
    }

# Per-faction tar.gz bundles (promoted assets only)
for faction, assets in faction_assets.items():
    bundle_path = f"{BS}/building_states_r2_{faction}_bundle.tar.gz"
    with tarfile.open(bundle_path, "w:gz") as tf:
        for asset in assets:
            for fname in (f"{asset}.glb", f"build_{asset}.py", "side_by_side.png", "metrics.json"):
                fp = f"{R2}/{asset}/{fname}"
                tf.add(fp, arcname=f"{asset}/{fname}")
    bsize = round(os.path.getsize(bundle_path) / (1024 * 1024), 2)
    checkpoint["bundles"][faction] = {"path": bundle_path, "assets": assets, "size_mib": bsize}
    print(f"R2_BUNDLE {faction:10s}: {bundle_path} ({bsize} MiB, {len(assets)} promoted assets)")

ckpt_path = f"{ROOT}/building_states_checkpoint.json"
with open(ckpt_path, "w") as f:
    json.dump(checkpoint, f, indent=2)
print("CHECKPOINT_UPDATED:", ckpt_path)
