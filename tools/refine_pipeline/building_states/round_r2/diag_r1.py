import os, json, struct
import numpy as np
from PIL import Image

R1 = "/workspace/starsim-99/building_states/round_r1"
with open(f"{R1}/locked_cameras_r1.json") as f:
    CAMS = json.load(f)

for asset, meta in CAMS.items():
    with open(f"{R1}/{asset}/metrics.json") as f:
        m = json.load(f)
    tag = m["winning_pass"]
    r_png = f"{R1}/{asset}/work/renders/{tag}_render.png"
    c_im = np.array(Image.open(meta["concept_crop"]).convert("RGB"), dtype=np.float32)
    r_im = np.array(Image.open(r_png).convert("RGB").resize((c_im.shape[1], c_im.shape[0])), dtype=np.float32)
    cm = np.array(Image.open(meta["concept_mask"]).convert("RGBA"))[:,:,3] > 32
    rm = np.array(Image.open(r_png).convert("RGBA").resize((c_im.shape[1], c_im.shape[0])))[:,:,3] > 16
    inter = cm & rm
    diff = np.abs(c_im - r_im).mean(axis=2)
    ys, xs = np.where(inter)
    y0, y1 = ys.min(), ys.max()
    t1, t2 = y0 + (y1-y0)//3, y0 + 2*(y1-y0)//3
    ymap = np.arange(c_im.shape[0])[:,None]
    l_top = diff[inter & (ymap < t1)].mean()
    l_mid = diff[inter & (ymap >= t1) & (ymap < t2)].mean()
    l_bot = diff[inter & (ymap >= t2)].mean()
    cm_rgb = c_im[inter].mean(axis=0)
    rm_rgb = r_im[inter].mean(axis=0)
    with open(f"{R1}/{asset}/{asset}.glb", "rb") as f:
        f.read(12)
        clen, _ = struct.unpack("<II", f.read(8))
        j = json.loads(f.read(clen))
    mats_summary = []
    for mt in j.get("materials", []):
        pbr = mt.get("pbrMetallicRoughness", {})
        mats_summary.append((
            mt.get("name"),
            "TEX" if pbr.get("baseColorTexture") else "COL",
            mt.get("alphaMode","OPQ"),
            round(pbr.get("metallicFactor", 1.0 if pbr.get("metallicRoughnessTexture") else 0.0), 2),
            "MRtex" if pbr.get("metallicRoughnessTexture") else round(pbr.get("roughnessFactor", 1.0), 2),
            "EM" if (mt.get("emissiveFactor") and max(mt.get("emissiveFactor")) > 0.01) or mt.get("emissiveTexture") else "-"
        ))
    iou, l1 = m["iou"], m["l1_fg"]
    print(f"{asset:45s} | IoU={iou:.4f} L1={l1:5.2f} (T:{l_top:4.1f} M:{l_mid:4.1f} B:{l_bot:4.1f}) | C=({cm_rgb[0]:3.0f},{cm_rgb[1]:3.0f},{cm_rgb[2]:3.0f}) R=({rm_rgb[0]:3.0f},{rm_rgb[1]:3.0f},{rm_rgb[2]:3.0f})")
    print("   mats:", mats_summary)
