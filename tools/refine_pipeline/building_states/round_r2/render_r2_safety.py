#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
R2 = f"{ROOT}/building_states/round_r2"
SDIR = f"{R2}/safety_4angle"
os.makedirs(SDIR, exist_ok=True)

with open(f"{R1}/locked_cameras_r1.json") as f:
    CAMS = json.load(f)

WINNERS = [
    ("xenovir_t12_gestation_polyp_construct_early", "r2p3"),
    ("xenovir_t12_gestation_polyp_construct_mid",   "r2p4"),
    ("xenovir_t12_gestation_polyp_damaged",         "r2p4"),
    ("xenovir_t12_gestation_polyp_ruin",            "r2p5"),
    ("axiom_t12_chassis_compiler_construct_early",  "r2p3"),
    ("axiom_t12_chassis_compiler_construct_mid",    "r2p3"),
    ("axiom_t12_chassis_compiler_damaged",          "r2p1"),
    ("axiom_t12_chassis_compiler_ruin",             "r2p4"),
    ("vanguard_t12_drop_armory_damaged",            "r2p3"),
    ("vanguard_t12_drop_armory_ruin",               "r2p4"),
]

INGAME_LIGHTS = {
    "hemiSky": "#7f9ad0",
    "hemiGround": "#10141e",
    "hemiIntensity": 0.30,
    "keyColor": "#d4e4ff",
    "keyIntensity": 1.58,
    "keyPos": [30, 38, 24],
    "rimColor": "#78a4ee",
    "rimIntensity": 0.84,
    "rimPos": [-48, 22, -38],
    "fillIntensity": 0.0,
    "envIntensity": 0.0,
}

with open(f"{ROOT}/building_states/studio_base_cfg.json") as f:
    BASE_CFG = json.load(f)

TASKS = []
for asset, tag in WINNERS:
    meta = CAMS[asset]
    glb = f"{R2}/{asset}/work/{asset}_{tag}.glb"
    glb_rel = "/" + os.path.relpath(glb, ROOT)
    for ang_name, daz in [("front", 0), ("side_p90", 90), ("rear_180", 180), ("side_m90", 270)]:
        cfg = json.loads(json.dumps(BASE_CFG))
        cfg["glbPath"] = glb_rel
        cfg["background"] = {"solid": "#141821"}
        cfg["renderer"] = {"toneMapping": "ACESFilmic", "exposure": 1.08}
        cfg["lights"] = INGAME_LIGHTS
        cfg["bloom"] = {"enabled": False}
        cfg["size"] = 512
        cfg["camera"] = {
            "fov": meta["fov"],
            "azimuthDeg": (meta["az"] + daz) % 360,
            "elevationDeg": meta["el"],
            "distance": meta["dist"],
            "target": meta["target"],
        }
        cfg_path = f"{SDIR}/{asset}_{ang_name}_cfg.json"
        out_png = f"{SDIR}/{asset}_{ang_name}.png"
        with open(cfg_path, "w") as f:
            json.dump(cfg, f)
        TASKS.append((asset, ang_name, cfg_path, out_png))

def render_one(t):
    asset, ang_name, cfg_path, out_png = t
    cfg_rel = "/" + os.path.relpath(cfg_path, ROOT)
    subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", out_png, "--config", cfg_rel],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_png

with ThreadPoolExecutor(max_workers=8) as ex:
    list(ex.map(render_one, TASKS))

# 1. Build 5x2 side-by-side sheet of all 10 R2 winners
cols, rows = 2, 5
tile_w, tile_h = 740, 260
sbs_sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (24, 26, 30))
dr_s = ImageDraw.Draw(sbs_sheet)
for idx, (asset, tag) in enumerate(WINNERS):
    with open(f"{R1}/{asset}/metrics.json") as f: m1 = json.load(f)
    with open(f"{R2}/{asset}/work/metrics_{tag}.json") as f: m2 = json.load(f)
    r, c = divmod(idx, cols)
    im = Image.open(f"{R2}/{asset}/work/side_by_side_{tag}.png").convert("RGB").resize((tile_w - 8, tile_h - 26), Image.Resampling.LANCZOS)
    sbs_sheet.paste(im, (c * tile_w + 4, r * tile_h + 22))
    lbl = f"{asset} [{tag}] | IoU {m1['iou']:.3f}->{m2['iou']:.3f} | L1 {m1['l1_fg']:.1f}->{m2['l1_fg']:.1f} | SSIM {m2['ssim']:.3f}"
    dr_s.text((c * tile_w + 8, r * tile_h + 4), lbl, fill=(235, 240, 245))
sbs_path = f"{R2}/r2_all10_side_by_side_sheet.png"
sbs_sheet.save(sbs_path)

# 2. Build 4-angle safety contact sheets
def make_safety_sheet(items, out_path):
    tw, th, hdr = 256, 256, 24
    im = Image.new("RGB", (4 * tw, len(items) * (th + hdr)), (18, 20, 26))
    dr = ImageDraw.Draw(im)
    for r, (asset, tag) in enumerate(items):
        with open(f"{R2}/{asset}/work/metrics_{tag}.json") as f: m = json.load(f)
        y0 = r * (th + hdr)
        dr.text((8, y0 + 5), f"{asset} [{tag}] | IoU={m['iou']:.4f} L1_fg={m['l1_fg']:.2f} SSIM={m['ssim']:.4f} tris={m['tris']}", fill=(230, 238, 248))
        for c, ang_name in enumerate(["front", "side_p90", "rear_180", "side_m90"]):
            tile = Image.open(f"{SDIR}/{asset}_{ang_name}.png").convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            im.paste(tile, (c * tw, y0 + hdr))
            dr.text((c * tw + 6, y0 + hdr + 4), ang_name, fill=(180, 210, 255))
    im.save(out_path)
    print("SAVED:", out_path)

make_safety_sheet(WINNERS[:4] + WINNERS[8:], f"{R2}/r2_safety_xenovir_vanguard.png")
make_safety_sheet(WINNERS[4:8], f"{R2}/r2_safety_axiom.png")
print("SAVED:", sbs_path)
