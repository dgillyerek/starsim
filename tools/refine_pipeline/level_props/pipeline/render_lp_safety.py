#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
LP = f"{ROOT}/level_props/round_r1"
SDIR = f"{LP}/safety_4angle"
os.makedirs(SDIR, exist_ok=True)

with open(f"{LP}/locked_cameras_r1.json") as f:
    CAMS = json.load(f)

PROPS = [
    "env_rift_chitin_arch",
    "env_rift_chasm_bridge",
    "env_rift_bio_spire",
    "env_cryo_bridge_and_cliff",
    "env_cryo_dish_ruin",
    "env_cryo_outpost_bunker",
]

INGAME_LIGHTS = {
    "hemiSky": "#7f9ad0", "hemiGround": "#10141e", "hemiIntensity": 0.30,
    "keyColor": "#d4e4ff", "keyIntensity": 1.58, "keyPos": [30, 38, 24],
    "rimColor": "#78a4ee", "rimIntensity": 0.84, "rimPos": [-48, 22, -38],
    "fillIntensity": 0.0, "envIntensity": 0.0,
}

with open(f"{ROOT}/building_states/studio_base_cfg.json") as f:
    BASE_CFG = json.load(f)

TASKS = []
for prop in PROPS:
    meta = CAMS[prop]
    glb = f"{LP}/{prop}/work/{prop}_c2.glb"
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
            "fov": meta["fov"], "azimuthDeg": (meta["az"] + daz) % 360,
            "elevationDeg": meta["el"], "distance": meta["dist"], "target": meta["target"],
        }
        cp = f"{SDIR}/{prop}_{ang_name}_cfg.json"
        op = f"{SDIR}/{prop}_{ang_name}.png"
        with open(cp, "w") as f: json.dump(cfg, f)
        TASKS.append((prop, ang_name, cp, op))

def r_one(t):
    _, _, cp, op = t
    subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", op, "--config", "/" + os.path.relpath(cp, ROOT)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

with ThreadPoolExecutor(max_workers=8) as ex:
    list(ex.map(r_one, TASKS))

tw, th, hdr = 256, 256, 24
im = Image.new("RGB", (4 * tw, len(PROPS) * (th + hdr)), (18, 20, 26))
dr = ImageDraw.Draw(im)
for r, prop in enumerate(PROPS):
    with open(f"{LP}/{prop}/work/metrics_c2.json") as f: m = json.load(f)
    y0 = r * (th + hdr)
    dr.text((8, y0 + 5), f"{prop} [c2] | IoU={m['iou']:.4f} L1_fg={m['l1_fg']:.2f} SSIM={m['ssim']:.4f} tris={m['tris']}", fill=(230, 238, 248))
    for c, ang_name in enumerate(["front", "side_p90", "rear_180", "side_m90"]):
        tile = Image.open(f"{SDIR}/{prop}_{ang_name}.png").convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        im.paste(tile, (c * tw, y0 + hdr))
        dr.text((c * tw + 6, y0 + hdr + 4), ang_name, fill=(180, 210, 255))
out_sheet = f"{LP}/r1_safety_all6.png"
im.save(out_sheet)
print("SAVED_LP_SAFETY:", out_sheet)
