import os, sys, shutil, time, json, threading
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from gradio_client import Client, handle_file

FACTION = sys.argv[1]
ONLY_ASSET = sys.argv[2] if len(sys.argv) > 2 else None
ROOT = "/workspace/starsim-99/building_states"
CKPT_PATH = "/workspace/starsim-99/building_states_checkpoint.json"
TOKEN = open("/workspace/starsim-99/.hf_token").read().strip()
CKPT_LOCK = threading.Lock()

def update_ckpt(faction, asset_id, patch):
    with CKPT_LOCK:
        with open(CKPT_PATH) as f:
            ck = json.load(f)
        ck["factions"][faction]["assets"][asset_id].update(patch)
        ck["updated_at"] = datetime.now(timezone.utc).isoformat()
        done_gen = sum(
            1 for fac in ck["factions"].values()
            for a in fac["assets"].values()
            if a.get("stage") in ("generated", "aligned", "refined", "final")
        )
        done_final = sum(
            1 for fac in ck["factions"].values()
            for a in fac["assets"].values()
            if a.get("stage") == "final"
        )
        ck["progress"] = f"gen={done_gen}/12, final={done_final}/12"
        tmp = CKPT_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(ck, f, indent=2)
        os.replace(tmp, CKPT_PATH)

def extract_path(val):
    if isinstance(val, str) and os.path.isfile(val):
        return val
    if isinstance(val, dict):
        p = val.get("path") or val.get("value")
        if isinstance(p, str) and os.path.isfile(p):
            return p
    if isinstance(val, (list, tuple)):
        for x in reversed(val):
            p = extract_path(x)
            if p:
                return p
    return None

def run_trellis2(asset_id, concept, out_dir, seed=42, res="1536", tag="trellis2_1536_s42"):
    t0 = time.time()
    out_glb = os.path.join(out_dir, f"{tag}.glb")
    if os.path.isfile(out_glb) and os.path.getsize(out_glb) > 100000:
        print(f"[{asset_id}/{tag}] Cached ({os.path.getsize(out_glb):,} B)", flush=True)
        return out_glb
    c = Client("microsoft/TRELLIS.2", token=TOKEN, verbose=False)
    try:
        c.predict(api_name="/start_session")
    except Exception:
        pass
    prep = c.predict(input=handle_file(concept), api_name="/preprocess_image")
    prep_path = extract_path(prep) or concept
    if prep_path != concept:
        shutil.copy2(prep_path, os.path.join(out_dir, f"{tag}_prep.png"))
    glb = c.predict(
        image=handle_file(prep_path),
        seed=seed,
        resolution=res,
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
    p = extract_path(glb)
    if not p:
        raise RuntimeError(f"No GLB returned: {glb}")
    tmp = out_glb + ".tmp"
    shutil.copy2(p, tmp)
    os.replace(tmp, out_glb)
    print(f"[{asset_id}/{tag}] OK ({os.path.getsize(out_glb):,} B) in {time.time()-t0:.1f}s", flush=True)
    return out_glb

def run_hunyuan21(asset_id, concept, out_dir, seed=1234, octree=384, tag="hunyuan21_384"):
    t0 = time.time()
    out_glb = os.path.join(out_dir, f"{tag}.glb")
    if os.path.isfile(out_glb) and os.path.getsize(out_glb) > 100000:
        print(f"[{asset_id}/{tag}] Cached ({os.path.getsize(out_glb):,} B)", flush=True)
        return out_glb
    c = Client("tencent/Hunyuan3D-2.1", token=TOKEN, verbose=False)
    res = c.predict(
        image=handle_file(concept),
        steps=30,
        guidance_scale=5.0,
        seed=seed,
        octree_resolution=octree,
        check_box_rembg=True,
        num_chunks=8000,
        randomize_seed=False,
        api_name="/generation_all",
    )
    cands = []
    if isinstance(res, (list, tuple)) and len(res) >= 2:
        for idx in (1, 0):
            p = extract_path(res[idx])
            if p:
                cands.append(p)
    glb_p = next((p for p in cands if p.lower().endswith(".glb")), None)
    if not glb_p and len(cands) >= 1:
        f0 = extract_path(res[0])
        f1 = extract_path(res[1]) or f0
        exp = c.predict(
            file_out=handle_file(f0),
            file_out2=handle_file(f1),
            file_type="glb",
            reduce_face=True,
            export_texture=True,
            target_face_num=80000,
            api_name="/on_export_click",
        )
        glb_p = extract_path(exp)
    if not glb_p:
        raise RuntimeError(f"No GLB returned: {res}")
    tmp = out_glb + ".tmp"
    shutil.copy2(glb_p, tmp)
    os.replace(tmp, out_glb)
    print(f"[{asset_id}/{tag}] OK ({os.path.getsize(out_glb):,} B) in {time.time()-t0:.1f}s", flush=True)
    return out_glb

def gen_one_asset(faction, asset_id):
    work_dir = os.path.join(ROOT, faction, asset_id)
    concept = os.path.join(work_dir, "concept_crop.png")
    out_dir = os.path.join(work_dir, "raw")
    os.makedirs(out_dir, exist_ok=True)
    tasks = [
        ("trellis2_1536_s42",  lambda: run_trellis2(asset_id, concept, out_dir, seed=42,  res="1536", tag="trellis2_1536_s42")),
        ("trellis2_1536_s137", lambda: run_trellis2(asset_id, concept, out_dir, seed=137, res="1536", tag="trellis2_1536_s137")),
        ("hunyuan21_384",      lambda: run_hunyuan21(asset_id, concept, out_dir, seed=1234, octree=384, tag="hunyuan21_384")),
    ]
    results = {}
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = {ex.submit(fn): name for name, fn in tasks}
        for fut in as_completed(futs):
            name = futs[fut]
            try:
                results[name] = {"status": "ok", "path": fut.result()}
            except Exception as e:
                print(f"[FAIL] {asset_id}/{name}: {e}", flush=True)
                results[name] = {"status": "fail", "error": str(e)}
    with open(os.path.join(out_dir, "gen_results.json"), "w") as f:
        json.dump(results, f, indent=2)
    ok_count = sum(1 for v in results.values() if v["status"] == "ok")
    update_ckpt(faction, asset_id, {"stage": "generated" if ok_count > 0 else "gen_failed", "gen": results})
    print(f"=== {asset_id} DONE ({ok_count}/3 ok) ===", flush=True)

with open(CKPT_PATH) as f:
    ck = json.load(f)
assets = list(ck["factions"][FACTION]["assets"].keys())
if ONLY_ASSET:
    assets = [a for a in assets if a == ONLY_ASSET]

print(f"Starting HF generation chunk for faction={FACTION}, assets={assets}", flush=True)
for asset_id in assets:
    gen_one_asset(FACTION, asset_id)
print(f"CHUNK COMPLETE: {FACTION}", flush=True)
