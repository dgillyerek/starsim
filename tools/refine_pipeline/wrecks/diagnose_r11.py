#!/usr/bin/env python3
import os, json
import numpy as np
from PIL import Image

W = "/workspace/starsim-99/wrecks"
with open("/workspace/starsim-99/wrecks_refine_checkpoint.json") as f:
    ckpt = json.load(f)

units = sorted(ckpt["results"].keys(), key=lambda u: (ckpt["results"][u].get("new_grade", 0), u))
for u in units:
    r = ckpt["results"][u]
    udir = f"{W}/{u}_wreck"
    c = np.array(Image.open(f"{udir}/concept_crop.png").convert("RGB").resize((1024, 1024), Image.LANCZOS), dtype=np.float32)
    cm = np.array(Image.open(f"{udir}/concept_mask_v4.png").convert("RGBA").resize((1024, 1024), Image.NEAREST))[:, :, 3] > 32

    cands = [f"{udir}/v10_work/renders/baseline_locked_render.png"]
    if r["dir"].endswith("final_v10"):
        m_json = json.load(open(f"{r['dir']}/metrics.json"))
        tag = m_json.get("tag", "")
        cands.insert(0, f"{udir}/v10_work/renders/{tag}_render.png")
    rpath = next((p for p in cands if os.path.exists(p)), None)
    ren = np.array(Image.open(rpath).convert("RGB").resize((1024, 1024), Image.LANCZOS), dtype=np.float32)
    rm = np.array(Image.open(rpath.replace(".png", "_mask.png")).convert("RGBA").resize((1024, 1024), Image.NEAREST))[:, :, 3] > 16

    inter = cm & rm; union = cm | rm; fn = cm & (~rm); fp = (~cm) & rm
    iou = inter.sum() / max(1, union.sum())
    fn_pct = 100.0 * fn.sum() / max(1, union.sum())
    fp_pct = 100.0 * fp.sum() / max(1, union.sum())

    ys, xs = np.mgrid[0:1024, 0:1024]
    cy_c, cx_c = ys[cm].mean(), xs[cm].mean()
    quads = {
        "TL": (ys < cy_c) & (xs < cx_c),
        "TR": (ys < cy_c) & (xs >= cx_c),
        "BL": (ys >= cy_c) & (xs < cx_c),
        "BR": (ys >= cy_c) & (xs >= cx_c),
    }
    top_fn = max(quads.items(), key=lambda kv: (fn & kv[1]).sum())[0]
    top_fp = max(quads.items(), key=lambda kv: (fp & kv[1]).sum())[0]

    diff = np.abs(ren - c).mean(axis=2)
    l1_fg = diff[union].mean()
    l1_in = diff[inter].mean() if inter.any() else 0.0
    rgb_bias = (ren[inter] - c[inter]).mean(axis=0) if inter.any() else np.zeros(3)
    top_col = max(quads.items(), key=lambda kv: (diff * (inter & kv[1])).sum())[0]
    dom = "COLOR" if (l1_in > 34 and iou >= 0.72) else ("SILHOUETTE+COLOR" if (iou < 0.72 and l1_in > 34) else "SILHOUETTE")
    print(f"{u:18s} G={r.get('new_grade'):2d} IoU={iou:.4f} FN={fn_pct:4.1f}%({top_fn}) FP={fp_pct:4.1f}%({top_fp}) | L1fg={l1_fg:4.1f} L1in={l1_in:4.1f}({top_col}) bias=({rgb_bias[0]:+5.1f},{rgb_bias[1]:+5.1f},{rgb_bias[2]:+5.1f}) | {dom}")
