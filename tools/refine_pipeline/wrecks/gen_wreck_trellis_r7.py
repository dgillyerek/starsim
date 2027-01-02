#!/usr/bin/env python3
import os, sys, time, shutil
import numpy as np
from PIL import Image
from gradio_client import Client, handle_file

sys.path.insert(0, "/workspace/starsim-99/night_gen")
import run as ng_run

unit = sys.argv[1]
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 42
pad_frac = float(sys.argv[3]) if len(sys.argv) > 3 else 0.14
ROOT = "/workspace/starsim-99/wrecks"
WORK = f"{ROOT}/{unit}_wreck"
OUT_DIR = f"{WORK}/v7_work"
os.makedirs(OUT_DIR, exist_ok=True)

rgb = np.array(Image.open(f"{WORK}/concept_crop.png").convert("RGB"))
mask = np.array(Image.open(f"{WORK}/concept_mask_v4.png").convert("RGBA"))[:, :, 3]
ys, xs = np.where(mask > 48)
y0, y1 = int(ys.min()), int(ys.max()) + 1
x0, x1 = int(xs.min()), int(xs.max()) + 1
rgba = np.dstack([rgb[y0:y1, x0:x1], np.where(mask[y0:y1, x0:x1] > 48, 255, 0).astype(np.uint8)])
im = Image.fromarray(rgba, "RGBA")
max_dim = max(im.size)
pad = int(round(max_dim * pad_frac))
side = max_dim + 2 * pad
canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
canvas = canvas.resize((1024, 1024), Image.Resampling.LANCZOS)
prep_path = f"{OUT_DIR}/trellis_prep_s{seed}.png"
canvas.save(prep_path)

tok = open("/workspace/starsim-99/.hf_token").read().strip()
q0 = ng_run.quota()
print(f"[TRELLIS R7] {unit} s{seed} pad={pad_frac} quota_before={q0.get('current')}", flush=True)
t0 = time.time()
c = Client("microsoft/TRELLIS.2", token=tok)
c.predict(api_name="/start_session")
res = c.predict(
    image=handle_file(prep_path),
    seed=seed,
    resolution="1024",
    ss_guidance_strength=7.5,
    ss_guidance_rescale=0.7,
    ss_sampling_steps=12,
    ss_rescale_t=5.0,
    shape_slat_guidance_strength=7.5,
    shape_slat_guidance_rescale=0.5,
    shape_slat_sampling_steps=12,
    shape_slat_rescale_t=3.0,
    tex_slat_guidance_strength=1.0,
    tex_slat_guidance_rescale=0.0,
    tex_slat_sampling_steps=12,
    tex_slat_rescale_t=3.0,
    decimation_target=100000,
    texture_size=2048,
    api_name="/generate_glb",
)

def extract_path(obj):
    if isinstance(obj, str) and os.path.exists(obj): return obj
    if isinstance(obj, (list, tuple)):
        for x in obj:
            p = extract_path(x)
            if p: return p
    if isinstance(obj, dict):
        for v in obj.values():
            p = extract_path(v)
            if p: return p
    return None

p = extract_path(res)
if not p:
    raise RuntimeError(f"No GLB path in response: {res}")
out_glb = f"{OUT_DIR}/trellis_raw_s{seed}.glb"
shutil.copy2(p, out_glb + ".tmp")
os.replace(out_glb + ".tmp", out_glb)
try: c.predict(api_name="/end_session")
except Exception: pass
q1 = ng_run.quota()
gpu_used = round(max(0.0, float(q0.get("current", 0)) - float(q1.get("current", 0))), 2)
wall = round(time.time() - t0, 1)
print(f"[TRELLIS R7 DONE] {unit} s{seed} wall={wall}s gpu={gpu_used}s quota_after={q1.get('current')} bytes={os.path.getsize(out_glb)}", flush=True)
