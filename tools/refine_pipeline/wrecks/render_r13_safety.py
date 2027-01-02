
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
W = f"{ROOT}/wrecks"
OUT = f"{W}/r13_safety_renders"
os.makedirs(OUT, exist_ok=True)

CANDIDATES = [
    ("axiom_weaver",      f"{W}/axiom_weaver_wreck/v13_work/axiom_weaver_wreck_v13j.glb"),
    ("vanguard_ranger",   f"{W}/vanguard_ranger_wreck/v13_work/vanguard_ranger_wreck_v13j.glb"),
    ("axiom_tessera",     f"{W}/axiom_tessera_wreck/v13_work/axiom_tessera_wreck_v13j.glb"),
    ("xenovir_maw",       f"{W}/xenovir_maw_wreck/v13_work/xenovir_maw_wreck_v13j.glb"),
    ("xenovir_vesper",    f"{W}/xenovir_vesper_wreck/v13_work/xenovir_vesper_wreck_v13j.glb"),
    ("xenovir_nyx",       f"{W}/xenovir_nyx_wreck/v13_work/xenovir_nyx_wreck_v13k1.glb"),
    ("vanguard_aegis",    f"{W}/vanguard_aegis_wreck/v13_work/vanguard_aegis_wreck_v13j.glb"),
    ("axiom_vector",      f"{W}/axiom_vector_wreck/v13_work/axiom_vector_wreck_v13j.glb"),
    ("vanguard_valkyrie", f"{W}/vanguard_valkyrie_wreck/v13_work/vanguard_valkyrie_wreck_v13j.glb"),
]

with open(f"{W}/locked_cameras_r10.json") as f:
    cams = json.load(f)
with open(f"{ROOT}/building_states/studio_base_cfg.json") as f:
    base = json.load(f)

ANGLES = [
    ("front", 0, None),
    ("right", 90, None),
    ("back", 180, None),
    ("top_left", 270, 48),
]

jobs = []
for unit, glb in CANDIDATES:
    c = cams[unit]
    for label, daz, el_ov in ANGLES:
        cfg = json.loads(json.dumps(base))
        cfg["glbPath"] = "/" + os.path.relpath(glb, ROOT)
        cfg["background"] = {"solid": "#1b2029"}
        cfg["renderer"] = {"exposure": 1.08, "toneMapping": "ACESFilmic"}
        # Exact web-client/src/renderer/environment.ts + RtsRenderer.ts lighting!
        cfg["lighting"] = {
            "envIntensity": 0.0,
            "hemiSky": "#7f9ad0",
            "hemiGround": "#10141e",
            "hemiIntensity": 0.30,
            "keyColor": "#d4e4ff",
            "keyIntensity": 1.58,
            "keyPos": [30, 38, 24],
            "fillColor": "#000000",
            "fillIntensity": 0.0,
            "fillPos": [0, 10, 0],
            "rimColor": "#78a4ee",
            "rimIntensity": 0.84,
            "rimPos": [-48, 22, -38],
        }
        cfg["bloom"] = {"enabled": False, "strength": 0.0, "radius": 0.0, "threshold": 1.0}
        cfg["camera"] = {
            "fov": c["fov"],
            "azimuthDeg": (c["az"] + daz) % 360,
            "elevationDeg": el_ov if el_ov is not None else c["el"],
            "distance": c["dist"] * 1.05,
            "target": c["target"],
        }
        cfg_p = f"{OUT}/{unit}_{label}_ingame_cfg.json"
        out_p = f"{OUT}/{unit}_{label}_ingame.png"
        with open(cfg_p, "w") as f:
            json.dump(cfg, f)
        jobs.append((unit, label, cfg_p, out_p))

def run_job(j):
    unit, label, cfg_p, out_p = j
    cfg_rel = "/" + os.path.relpath(cfg_p, ROOT)
    subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", out_p, "--config", cfg_rel], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_p

with ThreadPoolExecutor(max_workers=6) as ex:
    list(ex.map(run_job, jobs))

S = 320
sheet = Image.new("RGB", (S * 4, S * len(CANDIDATES)), (18, 22, 30))
draw = ImageDraw.Draw(sheet)
for r, (unit, _) in enumerate(CANDIDATES):
    for c_i, (label, _, _) in enumerate(ANGLES):
        im = Image.open(f"{OUT}/{unit}_{label}_ingame.png").convert("RGB").resize((S, S), Image.LANCZOS)
        sheet.paste(im, (c_i * S, r * S))
        draw.rectangle([c_i * S + 4, r * S + 4, c_i * S + 185, r * S + 22], fill=(10, 14, 22))
        draw.text((c_i * S + 8, r * S + 6), f"{unit} [{label}]", fill=(230, 240, 255))

sheet.save(f"{W}/r13_ingame_safety_contact_sheet.png")
sheet.crop((0, 0, S * 4, S * 5)).save(f"{OUT}/sheet_top5_ingame.png")
sheet.crop((0, S * 5, S * 4, S * 9)).save(f"{OUT}/sheet_bot4_ingame.png")
print("SAVED EXACT environment.ts r13_ingame_safety_contact_sheet.png")
