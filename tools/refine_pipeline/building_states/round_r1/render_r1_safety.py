#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
SDIR = f"{R1}/safety_4angle"
os.makedirs(SDIR, exist_ok=True)

with open(f"{R1}/locked_cameras_r1.json") as f:
    CAMS = json.load(f)

WINNERS = [
    ("xenovir_t12_gestation_polyp_construct_early", "p5"),
    ("xenovir_t12_gestation_polyp_construct_mid",   "p5"),
    ("xenovir_t12_gestation_polyp_damaged",         "p5"),
    ("xenovir_t12_gestation_polyp_ruin",            "p5"),
    ("axiom_t12_chassis_compiler_construct_early",  "p3"),
    ("axiom_t12_chassis_compiler_construct_mid",    "p3"),
    ("axiom_t12_chassis_compiler_damaged",          "p5"),
    ("axiom_t12_chassis_compiler_ruin",             "p5"),
    ("vanguard_t12_drop_armory_damaged",            "p5"),
    ("vanguard_t12_drop_armory_ruin",               "p5"),
]

# Exact StarSim environment.ts in-game lighting config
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
    glb = f"{R1}/{asset}/work/{asset}_{tag}.glb"
    glb_rel = "/" + os.path.relpath(glb, ROOT)
    for ang_idx, (ang_name, daz) in enumerate([("front", 0), ("side_p90", 90), ("rear_180", 180), ("side_m90", 270)]):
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

# Build 2 clean 5x4 contact sheets (sheet 1: Xenovir 4 + Vanguard 2; sheet 2: Axiom 4) so every view is crisp & inspectable!
def make_sheet(items, out_path, title):
    tw, th = 256, 256
    hdr = 24
    W_im = 4 * tw
    H_im = len(items) * (th + hdr)
    im = Image.new("RGB", (W_im, H_im), (18, 20, 26))
    dr = ImageDraw.Draw(im)
    for r, (asset, tag) in enumerate(items):
        with open(f"{R1}/{asset}/work/metrics_{tag}.json") as f:
            m = json.load(f)
        y0 = r * (th + hdr)
        dr.text((8, y0 + 5), f"{asset} [{tag}] | IoU={m['iou']:.4f} L1_fg={m['l1_fg']:.2f} SSIM={m['ssim']:.4f} tris={m['tris']}", fill=(230, 238, 248))
        for c, ang_name in enumerate(["front", "side_p90", "rear_180", "side_m90"]):
            tile = Image.open(f"{SDIR}/{asset}_{ang_name}.png").convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            im.paste(tile, (c * tw, y0 + hdr))
            dr.text((c * tw + 6, y0 + hdr + 4), ang_name, fill=(180, 210, 255))
    im.save(out_path)
    print("SAVED_SAFETY:", out_path)

make_sheet(WINNERS[:4] + WINNERS[8:], f"{R1}/r1_safety_xenovir_vanguard.png", "Xenovir & Vanguard 4-Angle In-Game Safety")
make_sheet(WINNERS[4:8], f"{R1}/r1_safety_axiom.png", "Axiom 4-Angle In-Game Safety")
