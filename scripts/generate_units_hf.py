import os
import shutil
import sys
from gradio_client import Client, handle_file

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNITS_DIR = os.path.join(REPO_ROOT, "assets", "concept", "units")
HIGHPOLY_DIR = os.path.join(REPO_ROOT, "assets", "models", "highpoly")
os.makedirs(HIGHPOLY_DIR, exist_ok=True)


def extract_filepath(val):
    if isinstance(val, str) and os.path.isfile(val):
        return val
    if isinstance(val, dict):
        p = val.get("path") or val.get("value")
        if isinstance(p, str) and os.path.isfile(p):
            return p
    if isinstance(val, (list, tuple)):
        for item in reversed(val):
            p = extract_filepath(item)
            if p:
                return p
    return None


def try_trellis2(client, img_path, out_glb):
    try:
        client.predict(api_name="/start_session")
    except Exception:
        pass
    prep = client.predict(input=handle_file(img_path), api_name="/preprocess_image")
    image_arg = prep if isinstance(prep, dict) else handle_file(img_path)
    res = client.predict(
        image=image_arg,
        seed=42,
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
    glb_path = extract_filepath(res)
    if not glb_path:
        raise RuntimeError(f"TRELLIS.2 did not return a valid GLB file: {res}")
    shutil.copy2(glb_path, out_glb)
    return out_glb


def try_hunyuan(client, img_path, out_glb):
    res = client.predict(
        image=handle_file(img_path),
        steps=30,
        guidance_scale=5.0,
        seed=1234,
        octree_resolution=320,
        check_box_rembg=True,
        num_chunks=8000,
        randomize_seed=False,
        api_name="/generation_all",
    )
    # /generation_all returns (mesh_file, textured_mesh_file, html, stats, seed)
    candidates = []
    if isinstance(res, (list, tuple)) and len(res) >= 2:
        for idx in (1, 0):
            p = extract_filepath(res[idx])
            if p:
                candidates.append(p)
    glb_candidate = next((p for p in candidates if p.lower().endswith(".glb")), None)
    if not glb_candidate and len(candidates) >= 1:
        f0 = extract_filepath(res[0])
        f1 = extract_filepath(res[1]) or f0
        exported = client.predict(
            file_out=handle_file(f0),
            file_out2=handle_file(f1),
            file_type="glb",
            reduce_face=True,
            export_texture=True,
            target_face_num=60000,
            api_name="/on_export_click",
        )
        glb_candidate = extract_filepath(exported)
    if not glb_candidate:
        raise RuntimeError(f"Hunyuan3D did not return a valid GLB file: {res}")
    shutil.copy2(glb_candidate, out_glb)
    return out_glb


def main():
    token = os.environ.get("HF_TOKEN")
    pngs = sorted(f for f in os.listdir(UNITS_DIR) if f.lower().endswith(".png"))
    if not pngs:
        print(f"No PNGs found in {UNITS_DIR}")
        return 1

    clients = {}
    space_Order = [
        ("microsoft/TRELLIS.2", try_trellis2),
        ("tencent/Hunyuan3D-2.1", try_hunyuan),
        ("tencent/Hunyuan3D-2", try_hunyuan),
    ]
    disabled_spaces = set()
    succeeded = []
    failed = []

    for fname in pngs:
        slug = os.path.splitext(fname)[0]
        img_path = os.path.join(UNITS_DIR, fname)
        out_glb = os.path.join(HIGHPOLY_DIR, f"{slug}.glb")
        if os.path.isfile(out_glb) and os.path.getsize(out_glb) > 10000:
            print(f"[SKIP] {slug}.glb already exists ({os.path.getsize(out_glb)} bytes)")
            succeeded.append(slug)
            continue

        generated = False
        for space_id, runner in space_Order:
            if space_id in disabled_spaces:
                continue
            try:
                if space_id not in clients:
                    print(f"[CONNECT] {space_id}...")
                    clients[space_id] = Client(space_id, token=token)
                print(f"[GEN] {slug} via {space_id}...")
                runner(clients[space_id], img_path, out_glb)
                size = os.path.getsize(out_glb)
                print(f"[OK] {slug}.glb -> {size} bytes (via {space_id})")
                succeeded.append(slug)
                generated = True
                break
            except Exception as exc:
                msg = str(exc)
                print(f"[WARN] {slug} on {space_id} failed: {msg}")
                if any(k in msg.lower() for k in ("quota", "zerogpu", "exceeded", "429", "sign in")):
                    print(f"[QUOTA] Disabling {space_id} for remaining units.")
                    disabled_spaces.add(space_id)

        if not generated:
            failed.append(slug)

    print("\n=== SUMMARY ===")
    print(f"Succeeded ({len(succeeded)}): {succeeded}")
    print(f"Remaining ({len(failed)}): {failed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
