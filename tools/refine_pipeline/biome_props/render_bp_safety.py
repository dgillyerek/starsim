#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
BP = f"{ROOT}/biome_props/round_r1"
SDIR = f"{BP}/safety_4angle"
os.makedirs(SDIR, exist_ok=True)

with open(f"{BP}/locked_cameras_r1.json") as f:
    CAMS = json.load(f)

PROPS = [
    "env_preserve_dome_and_gate",
    "env_preserve_axiom_spire",
    "env_trench_chitin_ribs",
    "env_mars_launch_gantry",
    "env_trench_spore_pillar",
    "env_mars_airlock_dome",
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
for prop in PROPS:
    meta = CAMS[prop]
    glb = f"{BP}/{prop}/work/{prop}_c2.glb"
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
        cfg_path = f"{SDIR}/{prop}_{ang_name}_cfg.json"
        out_png = f"{SDIR}/{prop}_{ang_name}.png"
        with open(cfg_path, "w") as f:
            json.dump(cfg, f)
        TASKS.append((prop, ang_name, cfg_path, out_png))

def render_one(t):
    prop, ang_name, cfg_path, out_png = t
    cfg_rel = "/" + os.path.relpath(cfg_path, ROOT)
    subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", out_png, "--config", cfg_rel],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_png

with ThreadPoolExecutor(max_workers=8) as ex:
    list(ex.map(render_one, TASKS))

# Build 6x4 safety contact sheet
tw, th, hdr = 256, 256, 24
im = Image.new("RGB", (4 * tw, len(PROPS) * (th + hdr)), (18, 20, 26))
dr = ImageDraw.Draw(im)
for r, prop in enumerate(PROPS):
    with open(f"{BP}/{prop}/work/metrics_c2.json") as f: m = json.load(f)
    y0 = r * (th + hdr)
    dr.text((8, y0 + 5), f"{prop} [c2] | IoU={m['iou']:.4f} L1_fg={m['l1_fg']:.2f} SSIM={m['ssim']:.4f} tris={m['tris']}", fill=(230, 238, 248))
    for c, ang_name in enumerate(["front", "side_p90", "rear_180", "side_m90"]):
        tile = Image.open(f"{SDIR}/{prop}_{ang_name}.png").convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        im.paste(tile, (c * tw, y0 + hdr))
        dr.text((c * tw + 6, y0 + hdr + 4), ang_name, fill=(180, 210, 255))
out_sheet = f"{BP}/r1_safety_all6.png"
im.save(out_sheet)
print("SAVED_SAFETY_SHEET:", out_sheet)
