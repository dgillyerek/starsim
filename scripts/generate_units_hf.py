import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from gradio_client import Client, handle_file

try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except Exception:
    pass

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


def make_transparent_rgba(src_path, dst_path):
    """Convert edge-connected near-black background pixels to transparent ARGB PNG."""
    ps_script = (
        "param([string]$s,[string]$d)\n"
        "Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'\n"
        "using System;\n"
        "using System.Collections.Generic;\n"
        "using System.Drawing;\n"
        "using System.Drawing.Drawing2D;\n"
        "using System.Drawing.Imaging;\n"
        "using System.Runtime.InteropServices;\n"
        "public static class RgbaCutout {\n"
        "  public static void Run(string srcPath, string dstPath) {\n"
        "    using (var src = new Bitmap(srcPath)) {\n"
        "      int w = src.Width, h = src.Height;\n"
        "      using (var bmp = new Bitmap(w, h, PixelFormat.Format32bppArgb)) {\n"
        "        using (var g = Graphics.FromImage(bmp)) {\n"
        "          g.CompositingMode = CompositingMode.SourceCopy;\n"
        "          g.DrawImage(src, 0, 0, w, h);\n"
        "        }\n"
        "        var rect = new Rectangle(0, 0, w, h);\n"
        "        var data = bmp.LockBits(rect, ImageLockMode.ReadWrite, PixelFormat.Format32bppArgb);\n"
        "        int stride = data.Stride;\n"
        "        byte[] bytes = new byte[Math.Abs(stride) * h];\n"
        "        Marshal.Copy(data.Scan0, bytes, 0, bytes.Length);\n"
        "        bool[] vis = new bool[w * h];\n"
        "        var q = new Queue<int>();\n"
        "        Action<int, int> enq = (x, y) => {\n"
        "          int p = y * w + x;\n"
        "          if (vis[p]) return;\n"
        "          int i = y * stride + x * 4;\n"
        "          if (bytes[i + 3] == 0 || (bytes[i] <= 4 && bytes[i + 1] <= 4 && bytes[i + 2] <= 4)) {\n"
        "            vis[p] = true; bytes[i + 3] = 0; q.Enqueue(p);\n"
        "          }\n"
        "        };\n"
        "        for (int x = 0; x < w; x++) { enq(x, 0); if (h > 1) enq(x, h - 1); }\n"
        "        for (int y = 1; y < h - 1; y++) { enq(0, y); if (w > 1) enq(w - 1, y); }\n"
        "        while (q.Count > 0) {\n"
        "          int cur = q.Dequeue();\n"
        "          int cx = cur % w, cy = cur / w;\n"
        "          if (cx > 0) enq(cx - 1, cy);\n"
        "          if (cx < w - 1) enq(cx + 1, cy);\n"
        "          if (cy > 0) enq(cx, cy - 1);\n"
        "          if (cy < h - 1) enq(cx, cy + 1);\n"
        "        }\n"
        "        Marshal.Copy(bytes, 0, data.Scan0, bytes.Length);\n"
        "        bmp.UnlockBits(data);\n"
        "        bmp.Save(dstPath, ImageFormat.Png);\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "}\n"
        "'@\n"
        "[RgbaCutout]::Run($s, $d)\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8") as tf:
        tf.write(ps_script)
        ps_path = tf.name
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_path, src_path, dst_path],
            capture_output=True,
            text=True,
            check=True,
        )
    finally:
        if os.path.exists(ps_path):
            os.remove(ps_path)
    return dst_path


def is_transparent_rgba(img_path):
    """Return True if image is Format32bppArgb with all 4 corners alpha <= 4."""
    ps_cmd = (
        "Add-Type -AssemblyName System.Drawing; "
        f"$b = [System.Drawing.Bitmap]::FromFile('{img_path.replace(chr(39), chr(39)*2)}'); "
        "$pf = $b.PixelFormat.ToString(); "
        "$w = $b.Width; $h = $b.Height; "
        "$m = [Math]::Max([Math]::Max($b.GetPixel(0,0).A, $b.GetPixel($w-1,0).A), [Math]::Max($b.GetPixel(0,$h-1).A, $b.GetPixel($w-1,$h-1).A)); "
        "$b.Dispose(); "
        "if ($pf -like '*Argb*' -and $m -le 4) { Write-Output 'RGBA_OK' } else { Write-Output 'NOT_RGBA' }"
    )
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, check=True)
        return "RGBA_OK" in res.stdout
    except Exception:
        return False


def _trellis2_generate_glb(client, image_path, out_glb, resolution):
    res = client.predict(
        image=handle_file(image_path),
        seed=42,
        resolution=resolution,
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
        decimation_target=300000,
        texture_size=2048,
        api_name="/generate_glb",
    )
    glb_path = extract_filepath(res)
    if not glb_path:
        raise RuntimeError(f"TRELLIS.2 did not return a valid GLB file: {res}")
    shutil.copy2(glb_path, out_glb)
    return out_glb


def try_trellis2(client, img_path, out_glb, resolution="1024", save_prep_dir=None, slug=None):
    try:
        client.predict(api_name="/start_session")
    except Exception:
        pass
    if is_transparent_rgba(img_path):
        try:
            print(f"  [RGBA] Direct transparent input -> /generate_glb ({slug or 'unit'})", flush=True)
            return _trellis2_generate_glb(client, img_path, out_glb, resolution)
        except Exception as exc:
            print(f"  [WARN] Direct RGBA /generate_glb failed ({exc}); falling back to /preprocess_image", flush=True)
    prep = client.predict(input=handle_file(img_path), api_name="/preprocess_image")
    prep_path = extract_filepath(prep)
    if not prep_path:
        raise RuntimeError(f"TRELLIS.2 /preprocess_image did not return a valid file: {prep}")
    rgba_path = os.path.join(tempfile.gettempdir(), f"trellis_rgba_{slug or 'unit'}.png")
    make_transparent_rgba(prep_path, rgba_path)
    if save_prep_dir and slug:
        os.makedirs(save_prep_dir, exist_ok=True)
        _, pext = os.path.splitext(prep_path)
        shutil.copy2(prep_path, os.path.join(save_prep_dir, f"prep_{slug}{pext or '.png'}"))
        shutil.copy2(rgba_path, os.path.join(save_prep_dir, f"prep_{slug}_rgba.png"))
    return _trellis2_generate_glb(client, rgba_path, out_glb, resolution)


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
    parser = argparse.ArgumentParser(description="Batch generate unit GLBs via Hugging Face Spaces")
    parser.add_argument("--force", action="store_true", help="Overwrite existing GLBs (except vanguard_valkyrie)")
    parser.add_argument("--only", type=str, default="", help="Comma-separated unit slugs to process")
    parser.add_argument("--save-prep", type=str, default="", help="Optional dir to save /preprocess_image cutouts")
    args = parser.parse_args()

    only_set = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None
    save_prep_dir = args.save_prep or None

    token = os.environ.get("HF_TOKEN")
    pngs = sorted(f for f in os.listdir(UNITS_DIR) if f.lower().endswith(".png"))
    if not pngs:
        print(f"No PNGs found in {UNITS_DIR}")
        return 1

    clients = {}
    space_order = [
        ("microsoft/TRELLIS.2@1024", "microsoft/TRELLIS.2", lambda c, img, out, slug: try_trellis2(c, img, out, "1024", save_prep_dir, slug)),
        ("microsoft/TRELLIS.2@512", "microsoft/TRELLIS.2", lambda c, img, out, slug: try_trellis2(c, img, out, "512", save_prep_dir, slug)),
        ("tencent/Hunyuan3D-2.1", "tencent/Hunyuan3D-2.1", lambda c, img, out, _slug: try_hunyuan(c, img, out)),
        ("tencent/Hunyuan3D-2", "tencent/Hunyuan3D-2", lambda c, img, out, _slug: try_hunyuan(c, img, out)),
    ]
    disabled_modes = set()
    succeeded = []
    failed = []

    for fname in pngs:
        slug = os.path.splitext(fname)[0]
        if only_set is not None and slug not in only_set:
            continue
        img_path = os.path.join(UNITS_DIR, fname)
        out_glb = os.path.join(HIGHPOLY_DIR, f"{slug}.glb")
        if slug == "vanguard_valkyrie" and os.path.isfile(out_glb):
            print(f"[SKIP] {slug}.glb preserved (existing highpoly asset)")
            succeeded.append(slug)
            continue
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
                    print(f"[CONNECT] {space_id}...")
                    clients[space_id] = Client(space_id, token=token)
                print(f"[GEN] {slug} via {mode_key}...")
                runner(clients[space_id], img_path, out_glb, slug)
                size = os.path.getsize(out_glb)
                print(f"[OK] {slug}.glb -> {size} bytes (via {mode_key})")
                succeeded.append(slug)
                generated = True
                break
            except Exception as exc:
                msg = str(exc)
                print(f"[WARN] {slug} on {mode_key} failed: {msg}")
                low = msg.lower()
                if any(k in low for k in ("duration", "subscribe/pro", "maximum allowed")):
                    print(f"[QUOTA] Disabling {mode_key} (ZeroGPU duration/PRO gate).")
                    disabled_modes.add(mode_key)
                elif any(k in low for k in ("quota", "zerogpu", "exceeded", "429", "sign in")):
                    print(f"[QUOTA] Disabling {space_id} for remaining units.")
                    for mk, sid, _ in space_order:
                        if sid == space_id:
                            disabled_modes.add(mk)

        if not generated:
            failed.append(slug)

    print("\n=== SUMMARY ===")
    print(f"Succeeded ({len(succeeded)}): {succeeded}")
    print(f"Remaining ({len(failed)}): {failed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
