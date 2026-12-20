"""Batch generate sculpted high-poly 3D environment prop GLBs via Hugging Face Spaces
(microsoft/TRELLIS.2@1024 with fallback to @512 and tencent/Hunyuan3D-2.1).
Mirrors scripts/generate_units_hf.py for assets/concept/env/*.png -> assets/models/env/highpoly/*.glb.
"""

import argparse
import os
import shutil
import sys

# Reuse proven TRELLIS.2 / Hunyuan3D helpers directly from generate_units_hf.py
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from gradio_client import Client
import generate_units_hf as hf

REPO_ROOT = os.path.dirname(SCRIPT_DIR)
ENV_CONCEPT_DIR = os.path.join(REPO_ROOT, "assets", "concept", "env")
ENV_HIGHPOLY_DIR = os.path.join(REPO_ROOT, "assets", "models", "env", "highpoly")
os.makedirs(ENV_CONCEPT_DIR, exist_ok=True)
os.makedirs(ENV_HIGHPOLY_DIR, exist_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Sector 09 hero environment prop GLBs via HF Spaces")
    parser.add_argument("--force", action="store_true", help="Overwrite existing highpoly GLBs")
    parser.add_argument("--only", type=str, default="", help="Comma-separated prop slugs to process")
    args = parser.parse_args()

    only_set = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None
    token = os.environ.get("HF_TOKEN")

    pngs = sorted(f for f in os.listdir(ENV_CONCEPT_DIR) if f.lower().endswith((".png", ".jpg", ".jpeg")))
    if not pngs:
        print(f"No concept images found in {ENV_CONCEPT_DIR}")
        return 1

    clients = {}
    space_order = [
        ("microsoft/TRELLIS.2@1024", "microsoft/TRELLIS.2", lambda c, img, out, slug: hf.try_trellis2(c, img, out, "1024", None, slug)),
        ("microsoft/TRELLIS.2@512", "microsoft/TRELLIS.2", lambda c, img, out, slug: hf.try_trellis2(c, img, out, "512", None, slug)),
        ("tencent/Hunyuan3D-2.1", "tencent/Hunyuan3D-2.1", lambda c, img, out, _slug: hf.try_hunyuan(c, img, out)),
        ("tencent/Hunyuan3D-2", "tencent/Hunyuan3D-2", lambda c, img, out, _slug: hf.try_hunyuan(c, img, out)),
    ]
    disabled_modes = set()
    succeeded = []
    failed = []

    for fname in pngs:
        slug = os.path.splitext(fname)[0]
        if only_set is not None and slug not in only_set:
            continue
        img_path = os.path.join(ENV_CONCEPT_DIR, fname)
        out_glb = os.path.join(ENV_HIGHPOLY_DIR, f"{slug}.glb")
        if not args.force and os.path.isfile(out_glb) and os.path.getsize(out_glb) > 10000:
            print(f"[SKIP] {slug}.glb already exists ({os.path.getsize(out_glb)} bytes)")
            succeeded.append(slug)
            continue

        generated = False
        for mode_key, space_id, runner in space_order:
            if mode_key in disabled_modes:
                continue
            try:
                if space_id not in clients:
                    print(f"[CONNECT] {space_id}...", flush=True)
                    clients[space_id] = Client(space_id, token=token)
                print(f"[GEN] {slug} via {mode_key}...", flush=True)
                runner(clients[space_id], img_path, out_glb, slug)
                size = os.path.getsize(out_glb)
                print(f"[OK] {slug}.glb -> {size} bytes (via {mode_key})", flush=True)
                succeeded.append(slug)
                generated = True
                break
            except Exception as exc:
                msg = str(exc)
                print(f"[WARN] {slug} on {mode_key} failed: {msg}", flush=True)
                low = msg.lower()
                if any(k in low for k in ("duration", "subscribe/pro", "maximum allowed")):
                    print(f"[QUOTA] Disabling {mode_key} (ZeroGPU duration/PRO gate).", flush=True)
                    disabled_modes.add(mode_key)
                elif any(k in low for k in ("quota", "zerogpu", "exceeded", "429", "sign in")):
                    print(f"[QUOTA] Disabling {space_id} for remaining props.", flush=True)
                    for mk, sid, _ in space_order:
                        if sid == space_id:
                            disabled_modes.add(mk)
        if not generated:
            failed.append(slug)

    print("\n=== ENV HF SUMMARY ===", flush=True)
    print(f"Succeeded ({len(succeeded)}): {succeeded}", flush=True)
    print(f"Failed ({len(failed)}): {failed}", flush=True)
    return 0 if succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())
