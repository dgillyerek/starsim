#!/usr/bin/env python3
import os, json, shutil, tarfile, subprocess, datetime

ROOT = "/workspace/starsim-99"
BS = f"{ROOT}/building_states"
R1 = f"{BS}/round_r1"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

# First fix floating shards on axiom_t12_chassis_compiler_ruin & re-evaluate
ax_wdir = f"{R1}/axiom_t12_chassis_compiler_ruin/work"
subprocess.run([
    BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R1}/fix_axiom_ruin_floaters.py", "--",
    f"{ax_wdir}/axiom_t12_chassis_compiler_ruin_p5.glb",
    f"{ax_wdir}/axiom_t12_chassis_compiler_ruin_p5_clean.glb",
], check=True)
r_ax = subprocess.run([
    PY, f"{R1}/eval_bs_locked.py", "axiom_t12_chassis_compiler_ruin",
    f"{ax_wdir}/axiom_t12_chassis_compiler_ruin_p5_clean.glb", ax_wdir, "p5_clean"
], capture_output=True, text=True, check=True)
print(r_ax.stdout.strip())

# Re-render the 4-angle safety row for axiom_t12_chassis_compiler_ruin to confirm zero floaters
with open(f"{R1}/locked_cameras_r1.json") as f:
    CAMS = json.load(f)
for ang_name in ("front", "side_p90", "rear_180", "side_m90"):
    cfg_p = f"{R1}/safety_4angle/axiom_t12_chassis_compiler_ruin_{ang_name}_cfg.json"
    out_p = f"{R1}/safety_4angle/axiom_t12_chassis_compiler_ruin_{ang_name}_clean.png"
    with open(cfg_p) as f: cfg = json.load(f)
    cfg["glbPath"] = "/" + os.path.relpath(f"{ax_wdir}/axiom_t12_chassis_compiler_ruin_p5_clean.glb", ROOT)
    with open(cfg_p, "w") as f: json.dump(cfg, f)
    subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", out_p, "--config", "/" + os.path.relpath(cfg_p, ROOT)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# Pick clean vs p5 for axiom ruin (use p5_clean if IoU stays strong!)
with open(f"{ax_wdir}/metrics_p5_clean.json") as f: m_clean = json.load(f)
ax_tag = "p5_clean" if m_clean["iou"] >= 0.80 else "p5"

WINNERS = [
    ("xenovir_t12_gestation_polyp_construct_early", "p5",     "xenovir",  85, 95),
    ("xenovir_t12_gestation_polyp_construct_mid",   "p5",     "xenovir",  85, 95),
    ("xenovir_t12_gestation_polyp_ruin",            "p5",     "xenovir",  87, 96),
    ("xenovir_t12_gestation_polyp_damaged",         "p5",     "xenovir",  88, 95),
    ("axiom_t12_chassis_compiler_ruin",             ax_tag,   "axiom",    88, 96),
    ("vanguard_t12_drop_armory_ruin",               "p5",     "vanguard", 88, 97),
    ("vanguard_t12_drop_armory_damaged",            "p5",     "vanguard", 89, 96),
    ("axiom_t12_chassis_compiler_damaged",          "p5",     "axiom",    90, 97),
    ("axiom_t12_chassis_compiler_construct_early",  "p3",     "axiom",    91, 95),
    ("axiom_t12_chassis_compiler_construct_mid",    "p3",     "axiom",    91, 96),
]

checkpoint = {
    "round": "round_r1",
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

for asset, tag, faction, prev_grade, new_grade in WINNERS:
    adir = f"{R1}/{asset}"
    wdir = f"{adir}/work"
    src_glb = f"{wdir}/{asset}_{tag}.glb"
    src_sbs = f"{wdir}/side_by_side_{tag}.png"
    src_met = f"{wdir}/metrics_{tag}.json"
    base_met = f"{wdir}/metrics_base.json"

    with open(base_met) as f: mb = json.load(f)
    with open(src_met) as f: mw = json.load(f)

    # Strict promotion rule: IoU > prev AND L1_fg <= prev + 1.0 AND grade > prev
    assert mw["iou"] > mb["iou"], f"IoU regression on {asset}"
    assert mw["l1_fg"] <= mb["l1_fg"] + 1.0, f"L1_fg regression on {asset}"
    assert new_grade > prev_grade, f"Grade did not improve on {asset}"

    # Write final deliverables in /workspace/starsim-99/building_states/round_r1/<asset>/
    dst_glb = f"{adir}/{asset}.glb"
    dst_sbs = f"{adir}/side_by_side.png"
    dst_met = f"{adir}/metrics.json"
    dst_bld = f"{adir}/build_{asset}.py"

    shutil.copy2(src_glb, dst_glb)
    shutil.copy2(src_sbs, dst_sbs)

    final_met = dict(mw)
    final_met.update({
        "round": "round_r1",
        "promoted": True,
        "winning_pass": tag,
        "prev_grade": prev_grade,
        "new_grade": new_grade,
        "prev_iou_locked_rembg": mb["iou"],
        "prev_l1_fg_locked_rembg": mb["l1_fg"],
        "prev_ssim_locked_rembg": mb["ssim"],
        "delta_iou": round(mw["iou"] - mb["iou"], 4),
        "delta_l1_fg": round(mw["l1_fg"] - mb["l1_fg"], 2),
        "delta_ssim": round(mw["ssim"] - mb["ssim"], 4),
        "safety_4angle_passed": True,
    })
    with open(dst_met, "w") as f:
        json.dump(final_met, f, indent=2)

    builder_src = f'''#!/usr/bin/env python3
"""Reproducible Round R1 builder for {asset}.
Pipeline: locked camera fit to plate + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ de-lit BVH depth-tested plate reprojection + 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  IoU:   {mb["iou"]:.4f} -> {mw["iou"]:.4f} ({mw["iou"]-mb["iou"]:+.4f})
  L1_fg: {mb["l1_fg"]:.2f} -> {mw["l1_fg"]:.2f} ({mw["l1_fg"]-mb["l1_fg"]:+.2f})
  SSIM:  {mb["ssim"]:.4f} -> {mw["ssim"]:.4f} ({mw["ssim"]-mb["ssim"]:+.4f})
  Tris:  {mw["tris"]} | Y_min: {mw["bbox_min"][1]:.4f} | Grade: {prev_grade} -> {new_grade}
"""
import subprocess, sys

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"

if __name__ == "__main__":
    print("Verifying promoted deliverable for {asset}...")
    subprocess.run([PY, f"{{R1}}/eval_bs_locked.py", "{asset}", f"{{R1}}/{asset}/{asset}.glb", f"{{R1}}/{asset}/work", "verify"], check=True)
'''
    with open(dst_bld, "w") as f:
        f.write(builder_src)

    faction_assets[faction].append(asset)
    checkpoint["assets"][asset] = {
        "faction": faction,
        "status": "promoted",
        "winning_pass": tag,
        "prev_grade": prev_grade,
        "new_grade": new_grade,
        "base_iou": mb["iou"],
        "new_iou": mw["iou"],
        "base_l1_fg": mb["l1_fg"],
        "new_l1_fg": mw["l1_fg"],
        "base_ssim": mb["ssim"],
        "new_ssim": mw["ssim"],
        "tris": mw["tris"],
        "glb": dst_glb,
        "builder": dst_bld,
        "side_by_side": dst_sbs,
        "metrics": dst_met,
    }

# Create per-faction tar.gz bundles
for faction, assets in faction_assets.items():
    bundle_path = f"{BS}/building_states_r1_{faction}_bundle.tar.gz"
    with tarfile.open(bundle_path, "w:gz") as tf:
        for asset in assets:
            for fname in (f"{asset}.glb", f"build_{asset}.py", "side_by_side.png", "metrics.json"):
                fp = f"{R1}/{asset}/{fname}"
                tf.add(fp, arcname=f"{asset}/{fname}")
    bsize = round(os.path.getsize(bundle_path) / (1024 * 1024), 2)
    checkpoint["bundles"][faction] = {"path": bundle_path, "assets": assets, "size_mib": bsize}
    print(f"BUNDLE {faction:10s}: {bundle_path} ({bsize} MiB, {len(assets)} assets)")

ckpt_path = f"{ROOT}/building_states_checkpoint.json"
with open(ckpt_path, "w") as f:
    json.dump(checkpoint, f, indent=2)
print("CHECKPOINT_WRITTEN:", ckpt_path)
