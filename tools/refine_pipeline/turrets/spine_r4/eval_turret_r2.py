#!/usr/bin/env python3
"""
Unified Round R1 turret evaluator:
1. Hero plate evaluation via shared _studio/capture.mjs + _studio/compare.py (honest rembg mask, locked camera)
2. 4-view turnaround evaluation (front, side, back, top) using the exact earlier turnaround configs & concept masks
3. 4-angle in-game ACESFilmic lighting check (az 35/125/215/305, el 25) -> ingame_4angle.png + floater check
4. Geometry & rig audit: node hierarchy, animations (Idle/Attack), tris, bytes
"""
import os, sys, json, struct, subprocess
import numpy as np
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/turrets/round_r1"
STUDIO_CAPTURE = f"{ROOT}/_studio/capture.mjs"
STUDIO_COMPARE = f"{ROOT}/_studio/compare.py"
PY = f"{ROOT}/.venv/bin/python"

TURNAROUND_DIRS = {
    "vanguard_turret_bastion": f"{ROOT}/vanguard_turret_bastion/eval_turnaround",
    "axiom_turret_sentinel":   f"{ROOT}/axiom_turret_sentinel/eval_turnaround",
    "xenovir_turret_spine":    f"{ROOT}/xenovir_turret_spine/eval_s137",
}

HERO_BASE_CFGS = {
    "vanguard_turret_bastion": f"{ROOT}/vanguard_turret_bastion/renders/v5_cfg.json",
    "axiom_turret_sentinel":   f"{ROOT}/axiom_turret_sentinel/renders/v7_cfg.json",
    "xenovir_turret_spine":    f"{R1}/xenovir_turret_spine/hero_base_cfg.json",
}

def capture_and_compare(cfg_path, render_png, concept_img, concept_mask, out_json, out_sbs):
    cfg_rel = "/" + os.path.relpath(cfg_path, ROOT)
    subprocess.run(["node", STUDIO_CAPTURE, "--config", cfg_rel, "--out", render_png],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run([PY, STUDIO_COMPARE, concept_img, render_png, out_sbs, out_json, concept_mask],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return json.load(open(out_json))

def compute_shared_grade(m):
    iou = m["iou"]
    l1_fg = m["l1_fg"]
    ssim = m["ssim"]
    cr = m.get("coverage_ratio", m.get("cov_ratio", m.get("render_cov", 1.0) / max(m.get("concept_cov", 1.0), 1e-6)))
    harsh = 100.0 * (0.35 * iou + 0.35 * max(0.0, 1.0 - l1_fg / 255.0) + 0.30 * ssim)
    s_iou = min(1.0, iou / 0.93)
    s_l1  = min(1.0, max(0.0, (55.0 - l1_fg) / 30.0))
    s_ss  = min(1.0, ssim / 0.76)
    s_cr  = max(0.0, 1.0 - abs(1.0 - cr) * 2.5)
    headline = 100.0 * (0.35 * s_iou + 0.35 * s_l1 + 0.25 * s_ss + 0.05 * s_cr)
    return round(headline, 2), round(harsh, 2)

def inspect_glb_rig(glb_path):
    with open(glb_path, "rb") as f:
        f.read(12)
        clen, _ = struct.unpack("<II", f.read(8))
        j = json.loads(f.read(clen))
    nodes = [n.get("name", f"node_{i}") for i, n in enumerate(j.get("nodes", []))]
    anims = [a.get("name", f"anim_{i}") for i, a in enumerate(j.get("animations", []))]
    mats = [m.get("name", f"mat_{i}") for i, m in enumerate(j.get("materials", []))]
    tris = 0
    for m in j.get("meshes", []):
        for p in m.get("primitives", []):
            if "indices" in p:
                tris += j["accessors"][p["indices"]]["count"] // 3
            elif "POSITION" in p.get("attributes", {}):
                tris += j["accessors"][p["attributes"]["POSITION"]]["count"] // 3
    return {
        "bytes": os.path.getsize(glb_path),
        "tris": tris,
        "nodes": nodes,
        "animations": anims,
        "materials": mats,
    }

def render_ingame_4angle(glb_rel, hero_cfg, out_png, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    imgs = []
    cam0 = hero_cfg["camera"]
    for az in [35, 125, 215, 305]:
        cfg = {
            "glbPath": glb_rel,
            "renderer": {"exposure": 1.05, "toneMapping": "ACESFilmic"},
            "background": {"topColor": "#2a3038", "midColor": "#232830", "bottomColor": "#1c2026"},
            "lighting": {
                "envIntensity": 0.85,
                "hemiSky": "#dce4f0", "hemiGround": "#24262a", "hemiIntensity": 0.65,
                "keyColor": "#fff8ee", "keyIntensity": 2.1, "keyPos": [4.5, 6.0, 3.0],
                "fillColor": "#b8cce4", "fillIntensity": 1.0, "fillPos": [-3.0, 3.0, 3.5],
                "rimColor": "#d0e0f4", "rimIntensity": 0.85, "rimPos": [-3.0, 4.0, -3.5],
            },
            "groundShadow": True,
            "groundShadowOpacity": 0.42,
            "camera": {
                "fov": cam0["fov"],
                "azimuthDeg": az,
                "elevationDeg": 25.0,
                "distance": cam0["distance"],
                "target": cam0["target"],
            },
        }
        cp = f"{tmp_dir}/ig_{az}_cfg.json"
        rp = f"{tmp_dir}/ig_{az}.png"
        mp = f"{tmp_dir}/ig_{az}_mask.png"
        json.dump(cfg, open(cp, "w"), indent=2)
        cfg_rel = "/" + os.path.relpath(cp, ROOT)
        subprocess.run(["node", STUDIO_CAPTURE, "--config", cfg_rel, "--out", rp],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        im = Image.open(rp).convert("RGB").resize((512, 512), Image.LANCZOS)
        ms = np.array(Image.open(mp).convert("RGBA").resize((256, 256), Image.NEAREST))[:, :, 3] > 16
        visited = np.zeros_like(ms, dtype=bool)
        comps = []
        H, W = ms.shape
        for y in range(H):
            for x in range(W):
                if ms[y, x] and not visited[y, x]:
                    stack = [(y, x)]
                    visited[y, x] = True
                    cnt = 0
                    while stack:
                        cy, cx = stack.pop()
                        cnt += 1
                        for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
                            ny, nx = cy+dy, cx+dx
                            if 0 <= ny < H and 0 <= nx < W and ms[ny, nx] and not visited[ny, nx]:
                                visited[ny, nx] = True
                                stack.append((ny, nx))
                    comps.append(cnt)
        comps.sort(reverse=True)
        d = ImageDraw.Draw(im)
        d.text((10, 10), f"az={az} el=25 comps={comps[:4]}", fill=(255, 255, 180))
        imgs.append((az, im, comps))
    sheet = Image.new("RGB", (1024, 1024))
    sheet.paste(imgs[0][1], (0, 0))
    sheet.paste(imgs[1][1], (512, 0))
    sheet.paste(imgs[2][1], (0, 512))
    sheet.paste(imgs[3][1], (512, 512))
    sheet.save(out_png)
    return {str(az): comps[:5] for az, _, comps in imgs}

def eval_asset(asset, glb_path, out_dir, do_turnaround=True, do_ingame=True):
    os.makedirs(out_dir, exist_ok=True)
    glb_rel = "/" + os.path.relpath(glb_path, ROOT)
    hero_cfg = json.load(open(HERO_BASE_CFGS[asset]))
    hero_cfg["glbPath"] = glb_rel
    cfg_path = f"{out_dir}/hero_cfg.json"
    json.dump(hero_cfg, open(cfg_path, "w"), indent=2)

    concept_img = f"{ROOT}/repo/assets/concept/buildings/{asset}.png"
    concept_mask = f"{R1}/{asset}/concept_mask_rembg.png"

    hero_m = capture_and_compare(
        cfg_path,
        f"{out_dir}/hero_render.png",
        concept_img,
        concept_mask,
        f"{out_dir}/hero_metrics.json",
        f"{out_dir}/side_by_side.png",
    )
    headline, harsh = compute_shared_grade(hero_m)
    hero_m["headline_grade"] = headline
    hero_m["harsh_grade"] = harsh

    turn_m = {}
    if do_turnaround:
        sys.path.insert(0, f"{ROOT}/night_rerun")
        import eval_turnaround as ev_t
        sheet = f"{ROOT}/repo/assets/concept/buildings/turnarounds/{asset}_turnaround.jpg"
        t_out = f"{out_dir}/turnaround"
        os.makedirs(t_out, exist_ok=True)
        if asset == "xenovir_turret_spine":
            orig_r4 = ev_t.render_4views
            def _r4_sp(glb_abs, od, side_az=0, top_up=None, base_views_json=None, dist_scale=1.0):
                res = orig_r4(glb_abs, od, side_az=0, top_up=None, base_views_json=None, dist_scale=1.0)
                for pp in res["top"]:
                    Image.open(pp).rotate(180).save(pp)
                return res
            ev_t.render_4views = _r4_sp
            m_t, _ = ev_t.evaluate_asset(asset, sheet, glb_path, t_out, side_az=0, use_views_json=False)
            ev_t.render_4views = orig_r4
        else:
            m_t, _ = ev_t.evaluate_asset(asset, sheet, glb_path, t_out, side_az=0, use_views_json=False)
        turn_m = {
            "mean_iou": m_t["mean_iou"],
            "mean_l1_fg": m_t["mean_l1_fg"],
            "mean_ssim": 0.0,
            **m_t["views"],
        }

    floater_comps = {}
    if do_ingame:
        floater_comps = render_ingame_4angle(glb_rel, hero_cfg, f"{out_dir}/ingame_4angle.png", f"{out_dir}/ingame_tmp")

    rig = inspect_glb_rig(glb_path)
    summary = {
        "asset": asset,
        "glb": glb_path,
        "hero": hero_m,
        "turnaround": turn_m,
        "rig": rig,
        "ingame_mask_components": floater_comps,
    }
    json.dump(summary, open(f"{out_dir}/metrics.json", "w"), indent=2)
    print(f"[{asset}] HERO: IoU={hero_m['iou']:.4f} L1_fg={hero_m['l1_fg']:.2f} L1_all={hero_m['l1_all']:.2f} SSIM={hero_m['ssim']:.4f} c/r={hero_m.get('coverage_ratio', hero_m.get('render_cov', 1.0)/max(hero_m.get('concept_cov', 1.0), 1e-6)):.3f} | headline={headline:.2f} harsh={harsh:.2f}")
    if turn_m:
        print(f"[{asset}] TURN4: mean_IoU={turn_m['mean_iou']:.4f} mean_L1_fg={turn_m['mean_l1_fg']:.2f} mean_SSIM={turn_m['mean_ssim']:.4f} (F={turn_m['front']['iou']:.3f} S={turn_m['side']['iou']:.3f} B={turn_m['back']['iou']:.3f} T={turn_m['top']['iou']:.3f})")
    print(f"[{asset}] RIG: tris={rig['tris']} bytes={rig['bytes']/1e6:.2f}MB nodes={len(rig['nodes'])} anims={rig['animations']} floaters={floater_comps}")
    return summary

if __name__ == "__main__":
    asset = sys.argv[1]
    glb_path = sys.argv[2]
    out_dir = sys.argv[3]
    do_turn = ("--no-turn" not in sys.argv)
    do_ig = ("--no-ingame" not in sys.argv)
    eval_asset(asset, glb_path, out_dir, do_turnaround=do_turn, do_ingame=do_ig)
