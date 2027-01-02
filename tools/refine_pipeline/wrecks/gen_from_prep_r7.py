#!/usr/bin/env python3
import os, sys, time, shutil
from gradio_client import Client, handle_file
sys.path.insert(0, "/workspace/starsim-99/night_gen")
import run as ng_run

unit, prep_path, out_glb, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
tok = open("/workspace/starsim-99/.hf_token").read().strip()
q0 = ng_run.quota()
print(f"[TRELLIS CLEAN] {unit} s{seed} quota_before={q0.get('current')}", flush=True)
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
if not p: raise RuntimeError(f"No GLB in response: {res}")
shutil.copy2(p, out_glb + ".tmp")
os.replace(out_glb + ".tmp", out_glb)
try: c.predict(api_name="/end_session")
except Exception: pass
q1 = ng_run.quota()
print(f"[TRELLIS CLEAN DONE] {unit} s{seed} wall={round(time.time()-t0,1)}s quota_after={q1.get('current')} bytes={os.path.getsize(out_glb)}", flush=True)
