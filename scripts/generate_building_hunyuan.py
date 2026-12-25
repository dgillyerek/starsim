"""Generate a high-detail PBR building GLB from a concept image using
Tencent Hunyuan3D-2.1 (fallback: Hunyuan3D-2) via Hugging Face Spaces.

Uses HF_TOKEN from env, huggingface_hub.get_token(), or ~/.cache/huggingface/token.
"""

import argparse
import os
import shutil
import sys
from gradio_client import Client, handle_file

try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except Exception:
    pass

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PNG = os.path.join(REPO_ROOT, "assets", "concept", "buildings", "vanguard_hq_ares_lander.png")
DEFAULT_GLB = os.path.join(REPO_ROOT, "assets", "models", "highpoly", "vanguard_hq_ares_lander_hunyuan.glb")


def resolve_token():
    tok = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_HUB_TOKEN")
    if tok:
        return tok.strip()
    try:
        from huggingface_hub import get_token
        t = get_token()
        if t:
            return t.strip()
    except Exception:
        pass
    cache_path = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "token")
    if os.path.isfile(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            t = f.read().strip()
            if t:
                return t
    return None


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


def try_space(space_id, token, img_path, out_glb):
    print(f"[hunyuan] Connecting to {space_id}...")
    client = Client(space_id, token=token)
    print(f"[hunyuan] Submitting /generation_all for {os.path.basename(img_path)}...")
    res = client.predict(
        image=handle_file(img_path),
        steps=30,
        guidance_scale=5.0,
        seed=1234,
        octree_resolution=384,
        check_box_rembg=True,
        num_chunks=8000,
        randomize_seed=False,
        api_name="/generation_all",
    )
    print(f"[hunyuan] /generation_all returned: {type(res).__name__}")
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
        print("[hunyuan] Exporting textured GLB via /on_export_click...")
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
        raise RuntimeError(f"{space_id} did not return a valid GLB file: {res}")
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    shutil.copy2(glb_candidate, out_glb)
    print(f"[hunyuan] Saved {out_glb} ({os.path.getsize(out_glb)} bytes)")
    return True


def main():
    parser = argparse.ArgumentParser(description="Generate building GLB via Hunyuan3D-2.1")
    parser.add_argument("--input", default=DEFAULT_PNG, help="Input concept image path")
    parser.add_argument("--output", default=DEFAULT_GLB, help="Output GLB path")
    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f"ERROR: Concept image not found: {args.input}")
        return 1

    token = resolve_token()
    if token:
        print(f"[hunyuan] Found HF token (length {len(token)})")
    else:
        print("[hunyuan] ERROR: No HF_TOKEN or cached Hugging Face token found.")
        return 2

    last_err = None
    for space_id in ("tencent/Hunyuan3D-2.1", "tencent/Hunyuan3D-2"):
        try:
            if try_space(space_id, token, args.input, args.output):
                return 0
        except Exception as exc:
            last_err = exc
            print(f"[hunyuan] WARN: {space_id} failed: {exc}")

    print(f"[hunyuan] ERROR: All Hunyuan3D spaces failed. Last error: {last_err}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
