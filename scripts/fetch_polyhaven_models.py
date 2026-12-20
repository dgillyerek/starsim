"""Download real CC0 3D photogrammetry cliff/rock scans from Poly Haven API (glTF 1K/2K)
and normalize them to assets/models/env/ + web-client + unreal-client.
"""

import json
import os
import urllib.request

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(REPO_ROOT, "assets", "models", "env", "photogrammetry")
os.makedirs(OUT_DIR, exist_ok=True)
HEADERS = {"User-Agent": "StarSimAssetPipeline/1.0"}

MODELS = [
    ("env_cliff_wall_a", "coastal_cliff_01", "2k"),
    ("env_cliff_wall_b", "coastal_cliff_02", "2k"),
    ("env_boulder_cluster", "boulder_01", "1k"),
]


def get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def download_file(url: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.isfile(dst) and os.path.getsize(dst) > 500:
        return
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    with open(dst, "wb") as f:
        f.write(data)


def fetch_gltf_model(slug: str, ph_id: str, preferred_res: str = "2k") -> bool:
    print(f"[{slug}] Fetching Poly Haven 3D scan '{ph_id}'...", flush=True)
    try:
        files = get_json(f"https://api.polyhaven.com/files/{ph_id}")
    except Exception as exc:
        print(f"  [ERR] metadata failed for {ph_id}: {exc}", flush=True)
        return False

    gltf_root = files.get("gltf")
    if not isinstance(gltf_root, dict):
        print(f"  [ERR] no gltf entry for {ph_id}", flush=True)
        return False

    res_node = gltf_root.get(preferred_res) or gltf_root.get("1k") or gltf_root.get("4k")
    if not isinstance(res_node, dict) or "gltf" not in res_node:
        print(f"  [ERR] no gltf bundle for {ph_id}", flush=True)
        return False

    entry = res_node["gltf"]
    model_dir = os.path.join(OUT_DIR, slug)
    os.makedirs(model_dir, exist_ok=True)
    main_url = entry["url"]
    main_name = os.path.basename(main_url)
    main_dst = os.path.join(model_dir, main_name)
    print(f"  [DL] {main_name}", flush=True)
    download_file(main_url, main_dst)

    includes = entry.get("include", {})
    for rel_path, inc_meta in includes.items():
        inc_url = inc_meta["url"]
        inc_dst = os.path.join(model_dir, rel_path.replace("/", os.sep))
        print(f"  [DL] {rel_path}", flush=True)
        download_file(inc_url, inc_dst)

    with open(os.path.join(model_dir, "_meta.json"), "w", encoding="utf-8") as f:
        json.dump({"slug": slug, "ph_id": ph_id, "gltf_file": main_dst}, f, indent=2)
    print(f"  [OK] Saved {slug} -> {main_dst}", flush=True)
    return True


def main() -> int:
    ok = 0
    for slug, ph_id, res in MODELS:
        if fetch_gltf_model(slug, ph_id, res):
            ok += 1
    print(f"=== Downloaded {ok}/{len(MODELS)} Poly Haven 3D photogrammetry scans ===")
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
