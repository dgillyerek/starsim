#!/usr/bin/env python3
import os, sys, time, shutil
from PIL import Image
from gradio_client import Client, handle_file
sys.path.insert(0, "/workspace/starsim-99/night_gen")
import run as ng_run

unit = sys.argv[1]
prep_path = sys.argv[2]
out_glb = sys.argv[3]
seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1234
out_dir = os.path.dirname(out_glb)
os.makedirs(out_dir, exist_ok=True)

im = Image.open(prep_path).convert("RGBA")
front_p = f"{out_dir}/mv_front.png"
back_p  = f"{out_dir}/mv_back.png"
left_p  = f"{out_dir}/mv_left.png"
right_p = f"{out_dir}/mv_right.png"
im.save(front_p)
im.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(back_p)
# Synthesize side views by mild horizontal squeeze (0.88x) centered on transparent canvas
w, h = im.size
sw = int(w * 0.88)
sq = im.resize((sw, h), Image.Resampling.LANCZOS)
side_l = Image.new("RGBA", (w, h), (0, 0, 0, 0))
side_l.paste(sq, ((w - sw) // 2, 0))
side_l.save(left_p)
side_l.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(right_p)

tok = open("/workspace/starsim-99/.hf_token").read().strip()
q0 = ng_run.quota()
print(f"[HUNYUAN-MV] {unit} s{seed} quota_before={q0.get('current')}", flush=True)
t0 = time.time()
c = Client("tencent/Hunyuan3D-2mv", token=tok)
res = c.predict(
    caption=None,
    image=None,
    mv_image_front=handle_file(front_p),
    mv_image_back=handle_file(back_p),
    mv_image_left=handle_file(left_p),
    mv_image_right=handle_file(right_p),
    steps=15,
    guidance_scale=5.5,
    seed=seed,
    octree_resolution=256,
    check_box_rembg=False,
    num_chunks=8000,
    randomize_seed=False,
    api_name="/generation_all",
)

def find_glb(obj):
    if isinstance(obj, str) and os.path.exists(obj) and obj.lower().endswith((".glb", ".gltf")):
        return obj
    if isinstance(obj, (list, tuple)):
        # Prefer textured glb (often second file in tuple)
        hits = [find_glb(x) for x in obj]
        hits = [h for h in hits if h]
        return hits[-1] if hits else None
    if isinstance(obj, dict):
        for k in ("value", "path", "url"):
            if k in obj:
                h = find_glb(obj[k])
                if h: return h
        for v in obj.values():
            h = find_glb(v)
            if h: return h
    return None

p = find_glb(res)
if not p:
    raise RuntimeError(f"No GLB in Hunyuan response: {res}")
shutil.copy2(p, out_glb + ".tmp")
os.replace(out_glb + ".tmp", out_glb)
q1 = ng_run.quota()
print(f"[HUNYUAN-MV DONE] {unit} s{seed} wall={round(time.time()-t0,1)}s quota_after={q1.get('current')} bytes={os.path.getsize(out_glb)} src={p}", flush=True)
