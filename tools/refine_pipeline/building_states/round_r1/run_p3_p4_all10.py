#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

# (asset, p3_max, p3_sig, p4_max, p4_sig, fg_gain, reproj_alpha, proj_sacs, delight)
JOBS = [
    ("xenovir_t12_gestation_polyp_construct_early", 24, 7, 16, 6, 1.48, 0.85, True,  0.38),
    ("xenovir_t12_gestation_polyp_construct_mid",   22, 7, 14, 6, 1.42, 0.85, True,  0.38),
    ("xenovir_t12_gestation_polyp_ruin",            18, 6, 12, 5, 1.28, 0.80, False, 0.35),
    ("xenovir_t12_gestation_polyp_damaged",         18, 6, 12, 5, 1.32, 0.80, True,  0.35),
    ("axiom_t12_chassis_compiler_ruin",             24, 7, 16, 6, 1.36, 0.84, False, 0.35),
    ("vanguard_t12_drop_armory_ruin",               14, 6, 10, 5, 1.28, 0.82, False, 0.35),
    ("vanguard_t12_drop_armory_damaged",            14, 6, 10, 5, 1.18, 0.84, False, 0.35),
    ("axiom_t12_chassis_compiler_damaged",          16, 6, 10, 5, 1.15, 0.80, False, 0.35),
    ("axiom_t12_chassis_compiler_construct_early",  10, 6,  0, 5, 1.06, 0.78, False, 0.32),
    ("axiom_t12_chassis_compiler_construct_mid",    12, 6,  0, 5, 1.05, 0.78, False, 0.32),
]

def run_job(job):
    asset, p3_max, p3_sig, p4_max, p4_sig, fg_gain, reproj_alpha, proj_sacs, delight = job
    wdir = f"{R1}/{asset}/work"
    in_glb = f"{wdir}/{asset}_p2.glb"
    in_render = f"{wdir}/renders/p2_render.png"

    # Pass 3
    sdf3 = f"{wdir}/sdf_p3.npz"
    glb3 = f"{wdir}/{asset}_p3.glb"
    subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, in_render, sdf3, str(p3_max), str(p3_sig)], check=True, stdout=subprocess.DEVNULL)
    cmd3 = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R1}/sculpt_and_reproject_bs.py", "--",
        "--in-glb", in_glb, "--out-glb", glb3, "--asset", asset,
        "--sdf-npz", sdf3, "--sdf-strength", "0.95",
        "--reproject", "--reproj-alpha", str(reproj_alpha),
        "--fg-gain", str(fg_gain), "--delight", str(delight),
        "--max-res", "1024",
    ]
    if proj_sacs:
        cmd3.extend(["--project-untextured", "--project-blend-sacs"])
    subprocess.run(cmd3, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r3 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, glb3, wdir, "p3"], capture_output=True, text=True, check=True)
    outs = [r3.stdout.strip()]

    # Pass 4 (when requested)
    if p4_max > 0:
        with open(f"{wdir}/metrics_p3.json") as f:
            m3 = json.load(f)
        fg4 = max(0.86, min(1.32, round(1.0 + 0.72 * (m3["c_over_r"] - 1.0), 3)))
        sdf4 = f"{wdir}/sdf_p4.npz"
        glb4 = f"{wdir}/{asset}_p4.glb"
        subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, f"{wdir}/renders/p3_render.png", sdf4, str(p4_max), str(p4_sig)], check=True, stdout=subprocess.DEVNULL)
        cmd4 = [
            BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R1}/sculpt_and_reproject_bs.py", "--",
            "--in-glb", glb3, "--out-glb", glb4, "--asset", asset,
            "--sdf-npz", sdf4, "--sdf-strength", "0.90",
            "--reproject", "--reproj-alpha", "0.65",
            "--fg-gain", str(fg4), "--delight", "0.30",
            "--max-res", "1024",
        ]
        subprocess.run(cmd4, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        r4 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, glb4, wdir, "p4"], capture_output=True, text=True, check=True)
        outs.append(r4.stdout.strip())
    return outs

with ThreadPoolExecutor(max_workers=5) as ex:
    res = list(ex.map(run_job, JOBS))
for outs in res:
    for line in outs:
        print(line)

# Build 5x2 contact sheet of the best pass per asset!
cols, rows = 2, 5
tile_w, tile_h = 740, 260
sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (24, 26, 30))
draw = ImageDraw.Draw(sheet)
for idx, job in enumerate(JOBS):
    asset = job[0]
    wdir = f"{R1}/{asset}/work"
    with open(f"{wdir}/metrics_base.json") as f: mb = json.load(f)
    # Pick best pass among p1..p4 strictly maximizing IoU while keeping L1_fg <= base + 1.0
    best_tag, best_m = "base", mb
    for tag in ("p1", "p2", "p3", "p4"):
        mp = f"{wdir}/metrics_{tag}.json"
        if not os.path.exists(mp): continue
        with open(mp) as f: m = json.load(f)
        if m["l1_fg"] <= mb["l1_fg"] + 1.0:
            # Combined score favoring both IoU gain and L1_fg reduction
            score = m["iou"] * 100.0 - m["l1_fg"] * 0.45
            bscore = best_m["iou"] * 100.0 - best_m["l1_fg"] * 0.45
            if score > bscore:
                best_tag, best_m = tag, m
    r, c = divmod(idx, cols)
    im = Image.open(f"{wdir}/side_by_side_{best_tag}.png").convert("RGB").resize((tile_w - 8, tile_h - 26), Image.Resampling.LANCZOS)
    sheet.paste(im, (c * tile_w + 4, r * tile_h + 22))
    lbl = f"{asset} [{best_tag}] | IoU {mb['iou']:.3f}->{best_m['iou']:.3f} | L1 {mb['l1_fg']:.1f}->{best_m['l1_fg']:.1f} | c/r={best_m['c_over_r']:.2f}"
    draw.text((c * tile_w + 8, r * tile_h + 4), lbl, fill=(235, 240, 245))
sp = f"{R1}/all10_best_contact_sheet.png"
sheet.save(sp)
print("SAVED_BEST_SHEET:", sp)
