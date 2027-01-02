#!/usr/bin/env python3
import os, glob
import numpy as np
from PIL import Image

W = "/workspace/starsim-99/wrecks"
units = ["xenovir_vesper", "vanguard_ranger", "axiom_tessera", "axiom_weaver", "xenovir_maw"]
for u in units:
    udir = f"{W}/{u}_wreck"
    cands = [f"{udir}/concept_crop.png", f"{udir}/concept_plate.png", f"{udir}/concept.png", f"{udir}/{u}_wreck.png"]
    cpath = next((p for p in cands if os.path.exists(p)), None)
    if not cpath:
        cpath = glob.glob(f"/workspace/starsim-99/repo/**/{u}*wreck*.png", recursive=True)[0]
    mpath = f"{udir}/concept_mask_v4.png"
    img = np.array(Image.open(cpath).convert("RGB"), dtype=np.float32) / 255.0
    m = np.array(Image.open(mpath).convert("L")) > 127
    fg = img[m]
    mean = fg.mean(axis=0); std = fg.std(axis=0)
    p50 = np.percentile(fg, 50, axis=0); p90 = np.percentile(fg, 90, axis=0)
    print(f"{u:16s} [{os.path.basename(cpath)}] mean=({mean[0]:.3f},{mean[1]:.3f},{mean[2]:.3f}) std=({std[0]:.3f},{std[1]:.3f},{std[2]:.3f}) p50=({p50[0]:.3f},{p50[1]:.3f},{p50[2]:.3f}) p90=({p90[0]:.3f},{p90[1]:.3f},{p90[2]:.3f})")

for u in ["axiom_tessera", "axiom_weaver"]:
    v9 = f"{W}/{u}_wreck/v9_work"
    os.makedirs(v9, exist_ok=True)
    cands = [
        f"{W}/{u}_wreck/v8_work/prep_clean.png",
        f"{W}/{u}_wreck/v7_work/prep_clean.png",
        f"{W}/{u}_wreck/v7_work/prep_clean_cutout.png",
        f"{W}/{u}_wreck/v8_work/prep_clean_cutout.png",
        f"{W}/{u}_wreck/v8_work/prep_lgray.png",
    ]
    rgba_src = next((p for p in cands if os.path.exists(p)), None)
    if rgba_src:
        im = Image.open(rgba_src).convert("RGBA")
        bg = Image.new("RGBA", im.size, (218, 222, 228, 255))
        comp = Image.alpha_composite(bg, im).convert("RGB")
        outp = f"{v9}/prep_lgray.png"
        comp.save(outp)
        print(f"SAVED {outp} from {rgba_src}")
    else:
        print(f"MISSING rgba_src for {u}")
