
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw
import numpy as np

ROOT = "/workspace/starsim-99"
W = f"{ROOT}/wrecks"
OUT = f"{W}/r15_web_sanity"
os.makedirs(OUT, exist_ok=True)
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

TOP3 = [
    ("axiom_vector",      f"{W}/axiom_vector_wreck/final_v14/axiom_vector_wreck.glb",      13000),
    ("vanguard_aegis",    f"{W}/vanguard_aegis_wreck/final_v14/vanguard_aegis_wreck.glb",  13000),
    ("vanguard_valkyrie", f"{W}/vanguard_valkyrie_wreck/final_v14/vanguard_valkyrie_wreck.glb", 13000),
]

# 1. Create exact 8k-tri + 512px web versions in r15_web_sanity/ (never touching final_v14!)
dec_code = r'''
import sys, bpy
src, dst, target_tris = sys.argv[-3], sys.argv[-2], int(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.data and len(o.data.polygons) > 0]
total = 0
for o in mesh_objs:
    o.data.calc_loop_triangles()
    total += len(o.data.loop_triangles)
ratio = min(1.0, target_tris / max(total, 1))
for o in mesh_objs:
    mod = o.modifiers.new("Decimate", "DECIMATE")
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
# Downscale all packed textures to 512x512
for img in bpy.data.images:
    if img.size[0] > 512 or img.size[1] > 512:
        img.scale(512, 512)
        img.pack()
after = 0
for o in mesh_objs:
    o.data.calc_loop_triangles()
    after += len(o.data.loop_triangles)
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", export_texcoords=True, export_normals=True, export_materials="EXPORT")
print(f"WEB_DEC {dst}: {total} -> {after} tris, 512px textures")
'''
dec_py = f"{OUT}/make_web512.py"
with open(dec_py, "w") as f:
    f.write(dec_code)

web_glbs = {}
for unit, master_glb, _ in TOP3:
    wglb = f"{OUT}/{unit}_wreck_web512.glb"
    res = subprocess.run([BLENDER, "-b", "--python-exit-code", "1", "--python", dec_py, "--", master_glb, wglb, "8000"], capture_output=True, text=True, check=True)
    for line in res.stdout.splitlines():
        if "WEB_DEC" in line:
            print(line)
    web_glbs[unit] = wglb

# 2. Render Top-Down RTS Distance (el=58, dist=2.2x plate dist & close RTS el=55, dist=1.35x plate dist) for BOTH Master & Web512 under exact environment.ts lighting!
with open(f"{W}/locked_cameras_r10.json") as f:
    cams = json.load(f)
with open(f"{ROOT}/building_states/studio_base_cfg.json") as f:
    base = json.load(f)

VIEWS = [
    ("rts_med",  35, 56, 1.35),
    ("rts_far",  35, 60, 2.35),
]

jobs = []
for unit, master_glb, _ in TOP3:
    c = cams[unit]
    for kind, glb in [("master", master_glb), ("web512", web_glbs[unit])]:
        for vname, az, el, dmul in VIEWS:
            cfg = json.loads(json.dumps(base))
            cfg["glbPath"] = "/" + os.path.relpath(glb, ROOT)
            cfg["background"] = {"solid": "#1b2029"}
            cfg["renderer"] = {"exposure": 1.08, "toneMapping": "ACESFilmic"}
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
                "fov": 35,
                "azimuthDeg": az,
                "elevationDeg": el,
                "distance": c["dist"] * dmul,
                "target": c["target"],
            }
            cfg_p = f"{OUT}/{unit}_{kind}_{vname}_cfg.json"
            out_p = f"{OUT}/{unit}_{kind}_{vname}.png"
            with open(cfg_p, "w") as f:
                json.dump(cfg, f)
            jobs.append((unit, kind, vname, cfg_p, out_p))

def run_job(j):
    unit, kind, vname, cfg_p, out_p = j
    cfg_rel = "/" + os.path.relpath(cfg_p, ROOT)
    subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", out_p, "--config", cfg_rel], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_p

with ThreadPoolExecutor(max_workers=6) as ex:
    list(ex.map(run_job, jobs))

# Measure exact pixel L1 delta between Master vs Web512 at RTS distances AND build 3x4 contact sheet!
S = 360
sheet = Image.new("RGB", (S * 4, S * 3), (18, 22, 30))
draw = ImageDraw.Draw(sheet)
cols = [("master", "rts_med"), ("web512", "rts_med"), ("master", "rts_far"), ("web512", "rts_far")]
for r, (unit, master_glb, _) in enumerate(TOP3):
    m_sz = os.path.getsize(master_glb) / 1024
    w_sz = os.path.getsize(web_glbs[unit]) / 1024
    diffs = {}
    for vname in ["rts_med", "rts_far"]:
        a = np.array(Image.open(f"{OUT}/{unit}_master_{vname}.png").convert("RGB"), dtype=np.float32)
        b = np.array(Image.open(f"{OUT}/{unit}_web512_{vname}.png").convert("RGB"), dtype=np.float32)
        diffs[vname] = float(np.abs(a - b).mean())
    print(f"RTS_SANITY {unit:18s}: master={m_sz:.0f}KB web512={w_sz:.0f}KB | L1(master vs web512) rts_med={diffs['rts_med']:.2f} rts_far={diffs['rts_far']:.2f}")
    for c_i, (kind, vname) in enumerate(cols):
        im = Image.open(f"{OUT}/{unit}_{kind}_{vname}.png").convert("RGB").resize((S, S), Image.LANCZOS)
        sheet.paste(im, (c_i * S, r * S))
        draw.rectangle([c_i * S + 4, r * S + 4, c_i * S + 260, r * S + 22], fill=(10, 14, 22))
        lbl = f"{unit} [{kind} {vname}]"
        if kind == "web512":
            lbl += f" dL1={diffs[vname]:.2f}"
        draw.text((c_i * S + 8, r * S + 6), lbl, fill=(230, 240, 255))

sheet.save(f"{W}/r15_top3_rts_web512_sanity.png")
print("SAVED r15_top3_rts_web512_sanity.png")
