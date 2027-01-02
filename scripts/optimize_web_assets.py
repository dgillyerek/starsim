#!/usr/bin/env python3
"""Optimize web-client/public/assets GLB files in-place without touching master assets/.

Operations:
1. sector09.glb: cap embedded textures at 1024px without stripping env_* / Mat_*
   material textures (e.g. Relay Core, Hangar Bunkers, Radar Dishes, orb_plasma).
2. web-client/public/assets/models/**/*.glb: resize oversized embedded textures
   (1024px max for units/buildings, 512px max for mites/cargo/stage variants/wrecks), re-encode
   opaque PNG textures as JPEG, and repack the binary glTF 2.0 BIN chunk with 4-byte alignment.
"""

from __future__ import annotations

import io
import os
import struct
import json
from pathlib import Path
from typing import Set

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_ASSETS = REPO_ROOT / "web-client" / "public" / "assets"
SECTOR09_GLB = WEB_ASSETS / "levels" / "sector09.glb"
MODELS_DIR = WEB_ASSETS / "models"

GLB_MAGIC = 0x46546C67  # b"glTF"
CHUNK_JSON = 0x4E4F534A  # b"JSON"
CHUNK_BIN = 0x004E4942  # b"BIN\0"

SMALL_TOKENS = ("mite", "cargo", "construct_", "damaged", "ruin", "wreck")


def make_1x1_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (1, 1), (255, 255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


TINY_PNG = make_1x1_png()


def read_glb(path: Path) -> tuple[dict, bytes]:
    raw = path.read_bytes()
    if len(raw) < 20:
        raise ValueError(f"{path}: file too small for GLB")
    magic, version, length = struct.unpack_from("<III", raw, 0)
    if magic != GLB_MAGIC or version != 2:
        raise ValueError(f"{path}: not a valid GLB v2 file")

    pos = 12
    gltf_json: dict | None = None
    bin_data = b""
    while pos + 8 <= len(raw) and pos < length:
        chunk_len, chunk_type = struct.unpack_from("<II", raw, pos)
        pos += 8
        chunk_bytes = raw[pos : pos + chunk_len]
        pos += chunk_len
        if chunk_type == CHUNK_JSON:
            gltf_json = json.loads(chunk_bytes.decode("utf-8"))
        elif chunk_type == CHUNK_BIN:
            bin_data = chunk_bytes

    if gltf_json is None:
        raise ValueError(f"{path}: missing JSON chunk")
    return gltf_json, bin_data


def write_glb(gltf_json: dict, bin_data: bytes) -> bytes:
    json_bytes = json.dumps(gltf_json, separators=(",", ":")).encode("utf-8")
    json_pad = (-len(json_bytes)) % 4
    if json_pad:
        json_bytes += b" " * json_pad

    bin_pad = (-len(bin_data)) % 4
    if bin_pad:
        bin_data = bin_data + (b"\x00" * bin_pad)

    total_len = 12 + 8 + len(json_bytes) + (8 + len(bin_data) if bin_data else 0)
    out = bytearray()
    out += struct.pack("<III", GLB_MAGIC, 2, total_len)
    out += struct.pack("<II", len(json_bytes), CHUNK_JSON)
    out += json_bytes
    if bin_data:
        out += struct.pack("<II", len(bin_data), CHUNK_BIN)
        out += bin_data
    return bytes(out)


def collect_material_images(gltf: dict, prefix: str | None) -> Set[int]:
    textures = gltf.get("textures") or []
    used_tex: Set[int] = set()

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            if "index" in obj and isinstance(obj["index"], int):
                pass
            for k, v in obj.items():
                if k.endswith("Texture") and isinstance(v, dict) and isinstance(v.get("index"), int):
                    used_tex.add(v["index"])
                else:
                    walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    for mat in gltf.get("materials") or []:
        name = mat.get("name") or ""
        if prefix is not None and not name.startswith(prefix):
            continue
        walk(mat)

    used_imgs: Set[int] = set()
    for ti in used_tex:
        if 0 <= ti < len(textures):
            src = textures[ti].get("source")
            if isinstance(src, int):
                used_imgs.add(src)
    return used_imgs


def image_has_useful_alpha(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA"):
        return img.getchannel("A").getextrema()[0] < 255
    if img.mode == "P" and "transparency" in img.info:
        return img.convert("RGBA").getchannel("A").getextrema()[0] < 255
    return "transparency" in img.info


def resize_image_bytes(data: bytes, mime: str, max_dim: int) -> tuple[bytes, str, bool]:
    try:
        with Image.open(io.BytesIO(data)) as img:
            w, h = img.size
            needs_resize = max(w, h) > max_dim
            # Opaque PNG was kept as PNG whenever the source mime was not JPEG,
            # including textures already at or under the size cap.
            convert_opaque_png = mime == "image/png" and not image_has_useful_alpha(img)
            if not needs_resize and not convert_opaque_png:
                return data, mime, False
            work = img
            if needs_resize:
                scale = max_dim / float(max(w, h))
                nw = max(1, int(round(w * scale)))
                nh = max(1, int(round(h * scale)))
                work = img.resize((nw, nh), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            if mime == "image/jpeg" or convert_opaque_png:
                if work.mode not in ("RGB", "L"):
                    work = work.convert("RGB")
                work.save(buf, format="JPEG", quality=85, optimize=True)
                out_mime = "image/jpeg"
            else:
                work.save(buf, format="PNG", optimize=True)
                out_mime = "image/png"
            out = buf.getvalue()
            if len(out) < len(data):
                return out, out_mime, True
            return data, mime, False
    except Exception:
        return data, mime, False


def optimize_glb(path: Path, max_dim: int, keep_only_prefix: str | None = None) -> tuple[int, int, int, int]:
    before = path.stat().st_size
    gltf, bin_data = read_glb(path)
    buffer_views = gltf.get("bufferViews") or []
    images = gltf.get("images") or []
    if not buffer_views or not images:
        return before, before, 0, 0

    keep_imgs: Set[int] | None = None
    if keep_only_prefix is not None:
        keep_imgs = collect_material_images(gltf, keep_only_prefix)

    # Map bufferView index -> replacement bytes
    bv_replacements: dict[int, bytes] = {}
    resized_count = 0
    stripped_count = 0

    # Which bufferViews belong to images?
    img_bvs: Set[int] = set()
    for img in images:
        bv_idx = img.get("bufferView")
        if isinstance(bv_idx, int):
            img_bvs.add(bv_idx)

    # Track shared tiny PNG bufferView if we strip any image
    tiny_bv_idx: int | None = None

    for img_idx, img in enumerate(images):
        bv_idx = img.get("bufferView")
        if not isinstance(bv_idx, int) or bv_idx < 0 or bv_idx >= len(buffer_views):
            continue
        bv = buffer_views[bv_idx]
        if bv.get("buffer", 0) != 0:
            continue
        start = bv.get("byteOffset", 0)
        length = bv.get("byteLength", 0)
        raw_img = bin_data[start : start + length]
        mime = img.get("mimeType") or "image/png"

        if keep_imgs is not None and img_idx not in keep_imgs:
            if length > len(TINY_PNG):
                if tiny_bv_idx is None:
                    tiny_bv_idx = len(buffer_views)
                    buffer_views.append({"buffer": 0, "byteOffset": 0, "byteLength": len(TINY_PNG)})
                    bv_replacements[tiny_bv_idx] = TINY_PNG
                img["bufferView"] = tiny_bv_idx
                img["mimeType"] = "image/png"
                stripped_count += 1
            continue

        new_bytes, new_mime, changed = resize_image_bytes(raw_img, mime, max_dim)
        if changed:
            bv_replacements[bv_idx] = new_bytes
            img["mimeType"] = new_mime
            resized_count += 1

    if resized_count == 0 and stripped_count == 0:
        return before, before, 0, 0

    # Check which bufferViews are still referenced by anything (accessors, images, draco, etc.)
    referenced_bvs: Set[int] = set()
    for img in images:
        if isinstance(img.get("bufferView"), int):
            referenced_bvs.add(img["bufferView"])

    def collect_non_img_bvs(obj: object) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "bufferView" and isinstance(v, int):
                    referenced_bvs.add(v)
                else:
                    collect_non_img_bvs(v)
        elif isinstance(obj, list):
            for item in obj:
                collect_non_img_bvs(item)

    for k, v in gltf.items():
        if k in ("bufferViews", "buffers", "images"):
            continue
        collect_non_img_bvs(v)

    new_bin = bytearray()
    for i, bv in enumerate(buffer_views):
        if bv.get("buffer", 0) != 0:
            continue
        if i in img_bvs and i not in referenced_bvs:
            # No longer referenced by any image or accessor; collapse to 0 bytes
            bv["byteOffset"] = len(new_bin)
            bv["byteLength"] = 0
            continue
        pad = (-len(new_bin)) % 4
        if pad:
            new_bin += b"\x00" * pad
        if i in bv_replacements:
            payload = bv_replacements[i]
        else:
            start = bv.get("byteOffset", 0)
            length = bv.get("byteLength", 0)
            payload = bin_data[start : start + length]
        bv["byteOffset"] = len(new_bin)
        bv["byteLength"] = len(payload)
        new_bin += payload

    if gltf.get("buffers"):
        gltf["buffers"][0]["byteLength"] = len(new_bin)

    out_bytes = write_glb(gltf, bytes(new_bin))
    if len(out_bytes) < before:
        path.write_bytes(out_bytes)
        return before, len(out_bytes), resized_count, stripped_count
    return before, before, 0, 0


def dir_size_bytes(root: Path) -> int:
    total = 0
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            total += (Path(dirpath) / fn).stat().st_size
    return total


def main() -> None:
    if not WEB_ASSETS.exists():
        raise SystemExit(f"Missing {WEB_ASSETS}")

    total_before = dir_size_bytes(WEB_ASSETS)
    total_saved = 0

    if SECTOR09_GLB.exists():
        b, a, r, s = optimize_glb(SECTOR09_GLB, max_dim=1024)
        total_saved += b - a
        print(
            f"sector09.glb: {b/1e6:.2f} MB -> {a/1e6:.2f} MB "
            f"(resized={r}, stripped={s})"
        )

    glb_paths = sorted(MODELS_DIR.rglob("*.glb"))
    changed_models = 0
    for p in glb_paths:
        name = p.name.lower()
        max_dim = 512 if any(tok in name for tok in SMALL_TOKENS) else 1024
        b, a, r, s = optimize_glb(p, max_dim=max_dim)
        if a < b:
            changed_models += 1
            total_saved += b - a
            print(
                f"  {p.relative_to(WEB_ASSETS)}: {b/1e6:.2f} MB -> {a/1e6:.2f} MB "
                f"(max={max_dim}, resized={r})"
            )

    total_after = dir_size_bytes(WEB_ASSETS)
    print(
        f"\nOptimized {changed_models} model GLBs (+sector09). "
        f"web-client/public/assets: {total_before/1e6:.2f} MB -> {total_after/1e6:.2f} MB "
        f"(saved {total_saved/1e6:.2f} MB)"
    )


if __name__ == "__main__":
    main()
