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

ALL_SLUGS = [
    "vanguard_ranger",
    "vanguard_aegis",
    "vanguard_valkyrie",
    "axiom_vector",
    "axiom_tessera",
    "axiom_weaver",
    "xenovir_nyx",
    "xenovir_vesper",
    "xenovir_maw",
]

MATTING_SPACES = [
    "briaai/BRIA-RMBG-2.0",
    "not-lain/background-removal",
    "ZhengPeng7/BiRefNet_demo",
]

CSHARP_HELPER = r'''
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

public static class UnitMattingHelper {
  public static void Probe(string path) {
    using (var src = new Bitmap(path)) {
      int w = src.Width, h = src.Height;
      string pf = src.PixelFormat.ToString();
      int c00 = src.GetPixel(0, 0).A;
      int cw0 = src.GetPixel(Math.Max(0, w - 1), 0).A;
      int c0h = src.GetPixel(0, Math.Max(0, h - 1)).A;
      int cwh = src.GetPixel(Math.Max(0, w - 1), Math.Max(0, h - 1)).A;
      int opaque = 0;
      using (var bmp = new Bitmap(w, h, PixelFormat.Format32bppArgb)) {
        using (var g = Graphics.FromImage(bmp)) {
          g.CompositingMode = CompositingMode.SourceCopy;
          g.DrawImage(src, 0, 0, w, h);
        }
        var rect = new Rectangle(0, 0, w, h);
        var data = bmp.LockBits(rect, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
        int stride = data.Stride;
        byte[] bytes = new byte[Math.Abs(stride) * h];
        Marshal.Copy(data.Scan0, bytes, 0, bytes.Length);
        bmp.UnlockBits(data);
        for (int y = 0; y < h; y++) {
          int row = y * stride;
          for (int x = 0; x < w; x++) {
            if (bytes[row + x * 4 + 3] > 16) opaque++;
          }
        }
      }
      double ratio = (double)opaque / Math.Max(1, w * h);
      Console.WriteLine(string.Format("PROBE|{0}|{1}|{2}|{3}|{4}|{5}|{6}|{7:F4}", w, h, pf, c00, cw0, c0h, cwh, ratio));
    }
  }

  public static void FloodFillNearBlack(string srcPath, string dstPath, int thresh) {
    using (var src = new Bitmap(srcPath)) {
      int w = src.Width, h = src.Height;
      using (var bmp = new Bitmap(w, h, PixelFormat.Format32bppArgb)) {
        using (var g = Graphics.FromImage(bmp)) {
          g.CompositingMode = CompositingMode.SourceCopy;
          g.DrawImage(src, 0, 0, w, h);
        }
        var rect = new Rectangle(0, 0, w, h);
        var data = bmp.LockBits(rect, ImageLockMode.ReadWrite, PixelFormat.Format32bppArgb);
        int stride = data.Stride;
        byte[] bytes = new byte[Math.Abs(stride) * h];
        Marshal.Copy(data.Scan0, bytes, 0, bytes.Length);
        bool[] vis = new bool[w * h];
        var q = new Queue<int>();
        Action<int, int> enq = (x, y) => {
          int p = y * w + x;
          if (vis[p]) return;
          int i = y * stride + x * 4;
          if (bytes[i + 3] == 0 || (bytes[i] <= thresh && bytes[i + 1] <= thresh && bytes[i + 2] <= thresh)) {
            vis[p] = true;
            bytes[i + 3] = 0;
            q.Enqueue(p);
          }
        };
        for (int x = 0; x < w; x++) { enq(x, 0); if (h > 1) enq(x, h - 1); }
        for (int y = 1; y < h - 1; y++) { enq(0, y); if (w > 1) enq(w - 1, y); }
        while (q.Count > 0) {
          int cur = q.Dequeue();
          int cx = cur % w, cy = cur / w;
          if (cx > 0) enq(cx - 1, cy);
          if (cx < w - 1) enq(cx + 1, cy);
          if (cy > 0) enq(cx, cy - 1);
          if (cy < h - 1) enq(cx, cy + 1);
        }
        Marshal.Copy(bytes, 0, data.Scan0, bytes.Length);
        bmp.UnlockBits(data);
        bmp.Save(dstPath, ImageFormat.Png);
      }
    }
  }

  public static void Finalize(string srcPath, string dstPath, int outSize, double padRatio, int keepMainOnly) {
    using (var src = new Bitmap(srcPath)) {
      int w = src.Width, h = src.Height;
      using (var bmp = new Bitmap(w, h, PixelFormat.Format32bppArgb)) {
        using (var g = Graphics.FromImage(bmp)) {
          g.CompositingMode = CompositingMode.SourceCopy;
          g.DrawImage(src, 0, 0, w, h);
        }
        var rect = new Rectangle(0, 0, w, h);
        var data = bmp.LockBits(rect, ImageLockMode.ReadWrite, PixelFormat.Format32bppArgb);
        int stride = data.Stride;
        byte[] bytes = new byte[Math.Abs(stride) * h];
        Marshal.Copy(data.Scan0, bytes, 0, bytes.Length);

        // Zero faint alpha noise and record foreground count
        int totalFg = 0;
        for (int y = 0; y < h; y++) {
          int row = y * stride;
          for (int x = 0; x < w; x++) {
            int i = row + x * 4;
            if (bytes[i + 3] < 10) {
              bytes[i] = 0; bytes[i + 1] = 0; bytes[i + 2] = 0; bytes[i + 3] = 0;
            } else {
              totalFg++;
            }
          }
        }

        // Connected-component analysis (8-connected)
        int[] compId = new int[w * h];
        var compCounts = new List<int> { 0 };
        var compBounds = new List<int[]> { new int[] { w, h, -1, -1 } };
        var q = new Queue<int>();
        int nextCid = 0;
        for (int y = 0; y < h; y++) {
          for (int x = 0; x < w; x++) {
            int p = y * w + x;
            if (compId[p] != 0) continue;
            if (bytes[y * stride + x * 4 + 3] <= 10) continue;
            nextCid++;
            int cnt = 0;
            int minx = x, miny = y, maxx = x, maxy = y;
            compId[p] = nextCid;
            q.Enqueue(p);
            while (q.Count > 0) {
              int cur = q.Dequeue();
              int cx = cur % w, cy = cur / w;
              cnt++;
              if (cx < minx) minx = cx;
              if (cx > maxx) maxx = cx;
              if (cy < miny) miny = cy;
              if (cy > maxy) maxy = cy;
              for (int dy = -1; dy <= 1; dy++) {
                int ny = cy + dy;
                if (ny < 0 || ny >= h) continue;
                for (int dx = -1; dx <= 1; dx++) {
                  if (dx == 0 && dy == 0) continue;
                  int nx = cx + dx;
                  if (nx < 0 || nx >= w) continue;
                  int np = ny * w + nx;
                  if (compId[np] != 0) continue;
                  if (bytes[ny * stride + nx * 4 + 3] <= 10) continue;
                  compId[np] = nextCid;
                  q.Enqueue(np);
                }
              }
            }
            compCounts.Add(cnt);
            compBounds.Add(new int[] { minx, miny, maxx, maxy });
          }
        }

        if (nextCid > 0) {
          int mainCid = 1;
          for (int c = 2; c <= nextCid; c++) {
            if (compCounts[c] > compCounts[mainCid]) mainCid = c;
          }
          int[] mb = compBounds[mainCid];
          double farDist = 0.06 * Math.Min(w, h);
          int speckLimit = Math.Max(12, (int)(totalFg * 0.0005));
          bool[] dropComp = new bool[nextCid + 1];
          for (int c = 1; c <= nextCid; c++) {
            if (c == mainCid) continue;
            if (keepMainOnly != 0 && compCounts[c] < totalFg * 0.03) {
              dropComp[c] = true;
              continue;
            }
            if (compCounts[c] < speckLimit) {
              int[] cb = compBounds[c];
              int dx = Math.Max(0, Math.Max(mb[0] - cb[2], cb[0] - mb[2]));
              int dy = Math.Max(0, Math.Max(mb[1] - cb[3], cb[1] - mb[3]));
              if (Math.Sqrt(dx * dx + dy * dy) > farDist) {
                dropComp[c] = true;
              }
            }
          }
          for (int y = 0; y < h; y++) {
            int row = y * stride;
            for (int x = 0; x < w; x++) {
              int cid = compId[y * w + x];
              if (cid > 0 && dropComp[cid]) {
                int i = row + x * 4;
                bytes[i] = 0; bytes[i + 1] = 0; bytes[i + 2] = 0; bytes[i + 3] = 0;
              }
            }
          }
        }

        // Compute tight bbox where A > 16
        int bx0 = w, by0 = h, bx1 = -1, by1 = -1;
        for (int y = 0; y < h; y++) {
          int row = y * stride;
          for (int x = 0; x < w; x++) {
            if (bytes[row + x * 4 + 3] > 16) {
              if (x < bx0) bx0 = x;
              if (x > bx1) bx1 = x;
              if (y < by0) by0 = y;
              if (y > by1) by1 = y;
            }
          }
        }

        Marshal.Copy(bytes, 0, data.Scan0, bytes.Length);
        bmp.UnlockBits(data);

        if (bx1 < bx0 || by1 < by0) {
          throw new Exception("No foreground pixels remaining after alpha cleanup");
        }

        int bw = bx1 - bx0 + 1;
        int bh = by1 - by0 + 1;
        double avail = outSize * (1.0 - 2.0 * padRatio);
        double scale = Math.Min(avail / bw, avail / bh);
        float dw = (float)(bw * scale);
        float dh = (float)(bh * scale);
        float dxOff = (float)((outSize - dw) * 0.5);
        float dyOff = (float)((outSize - dh) * 0.5);

        using (var dst = new Bitmap(outSize, outSize, PixelFormat.Format32bppArgb)) {
          using (var g = Graphics.FromImage(dst)) {
            g.Clear(Color.Transparent);
            g.CompositingMode = CompositingMode.SourceOver;
            g.CompositingQuality = CompositingQuality.HighQuality;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.SmoothingMode = SmoothingMode.HighQuality;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            using (var ia = new ImageAttributes()) {
              ia.SetWrapMode(WrapMode.TileFlipXY);
              var destRect = new Rectangle((int)Math.Round(dxOff), (int)Math.Round(dyOff), (int)Math.Round(dw), (int)Math.Round(dh));
              g.DrawImage(bmp, destRect, bx0, by0, bw, bh, GraphicsUnit.Pixel, ia);
            }
          }
          string tmpOut = dstPath + ".tmp.png";
          dst.Save(tmpOut, ImageFormat.Png);
          if (System.IO.File.Exists(dstPath)) System.IO.File.Delete(dstPath);
          System.IO.File.Move(tmpOut, dstPath);

          // Final metrics
          int fx0 = outSize, fy0 = outSize, fx1 = -1, fy1 = -1, fOpaque = 0;
          var dRect = new Rectangle(0, 0, outSize, outSize);
          var dData = dst.LockBits(dRect, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
          int dStride = dData.Stride;
          byte[] dBytes = new byte[Math.Abs(dStride) * outSize];
          Marshal.Copy(dData.Scan0, dBytes, 0, dBytes.Length);
          dst.UnlockBits(dData);
          for (int y = 0; y < outSize; y++) {
            int row = y * dStride;
            for (int x = 0; x < outSize; x++) {
              if (dBytes[row + x * 4 + 3] > 16) {
                fOpaque++;
                if (x < fx0) fx0 = x;
                if (x > fx1) fx1 = x;
                if (y < fy0) fy0 = y;
                if (y > fy1) fy1 = y;
              }
            }
          }
          int fc00 = dst.GetPixel(0, 0).A;
          int fcw0 = dst.GetPixel(outSize - 1, 0).A;
          int fc0h = dst.GetPixel(0, outSize - 1).A;
          int fcwh = dst.GetPixel(outSize - 1, outSize - 1).A;
          double pct = 100.0 * fOpaque / (outSize * outSize);
          Console.WriteLine(string.Format("FINAL|{0}x{1}|{2}|corners=({3},{4},{5},{6})|opaque={7:F1}%|bbox=({8},{9})-({10},{11})",
            outSize, outSize, dst.PixelFormat, fc00, fcw0, fc0h, fcwh, pct, fx0, fy0, fx1, fy1));
        }
      }
    }
  }
}
'''


def run_cs(command_expr):
    ps = (
        f"Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'\n{CSHARP_HELPER}\n'@\n"
        f"{command_expr}\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False, encoding="utf-8") as tf:
        tf.write(ps)
        ps_path = tf.name
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_path],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"PowerShell C# helper failed: {e.stderr or e.stdout}") from e
    finally:
        if os.path.exists(ps_path):
            os.remove(ps_path)


def ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def probe_image(path):
    out = run_cs(f"[UnitMattingHelper]::Probe({ps_quote(path)})")
    for line in out.splitlines():
        if line.startswith("PROBE|"):
            parts = line.split("|")
            w, h = int(parts[1]), int(parts[2])
            pf = parts[3]
            corners = [int(parts[4]), int(parts[5]), int(parts[6]), int(parts[7])]
            ratio = float(parts[8])
            return {
                "path": path,
                "w": w,
                "h": h,
                "pf": pf,
                "corners": corners,
                "opaque_ratio": ratio,
            }
    raise RuntimeError(f"Probe did not return metrics for {path}: {out}")


def is_valid_rgba_cutout(info):
    if "Argb" not in info["pf"]:
        return False
    if max(info["corners"]) > 4:
        return False
    if not (0.05 <= info["opaque_ratio"] <= 0.85):
        return False
    return True


def collect_filepaths(val, out=None):
    if out is None:
        out = []
    if isinstance(val, str):
        if os.path.isfile(val) and val not in out:
            out.append(val)
    elif isinstance(val, dict):
        for k in ("path", "value", "url", "image"):
            v = val.get(k)
            if v:
                collect_filepaths(v, out)
    elif isinstance(val, (list, tuple)):
        for item in val:
            collect_filepaths(item, out)
    return out


def open_client(space_id, hf_token):
    if hf_token:
        try:
            return Client(space_id, token=hf_token)
        except TypeError:
            return Client(space_id, hf_token=hf_token)
    return Client(space_id)


def endpoint_priority(name):
    low = str(name).lower()
    for i, kw in enumerate(("image", "rmbg", "remove", "birefnet", "png", "predict")):
        if kw in low:
            return (0, i, low)
    return (1, 99, low)


def call_matting_space(space_id, src_path, hf_token):
    client = open_client(space_id, hf_token)
    api = client.view_api(return_format="dict")
    candidates = []
    for k, ep in (api.get("named_endpoints") or {}).items():
        candidates.append((endpoint_priority(k), True, k, ep))
    for k, ep in (api.get("unnamed_endpoints") or {}).items():
        candidates.append(((2, int(k), str(k)), False, int(k), ep))
    candidates.sort(key=lambda x: x[0])

    errors = []
    for _, is_named, ep_id, ep in candidates:
        params = ep.get("parameters") or []
        img_indices = []
        for idx, p in enumerate(params):
            comp = str(p.get("component") or "").lower()
            pyt = str(p.get("python_type") or "").lower()
            pname = str(p.get("parameter_name") or p.get("label") or "").lower()
            if "image" in comp or "filepath" in pyt or "image" in pname or pname in ("img", "input"):
                img_indices.append(idx)
        if len(img_indices) != 1:
            continue

        img_idx = img_indices[0]
        args = []
        skip = False
        for idx, p in enumerate(params):
            if idx == img_idx:
                args.append(handle_file(src_path))
            elif p.get("parameter_has_default"):
                args.append(p.get("parameter_default"))
            elif "example_input" in p and p.get("example_input") is not None:
                args.append(p.get("example_input"))
            else:
                skip = True
                break
        if skip:
            continue

        try:
            if is_named:
                res = client.predict(*args, api_name=ep_id)
            else:
                res = client.predict(*args, fn_index=ep_id)
        except Exception as e:
            errors.append(f"{ep_id}: {e}")
            continue

        files = collect_filepaths(res)
        # Check cutout candidates in reverse order (ImageSlider typically outputs (orig, cutout))
        for fpath in reversed(files):
            try:
                info = probe_image(fpath)
                if is_valid_rgba_cutout(info):
                    return fpath, f"{space_id}{ep_id if is_named else f'[fn={ep_id}]'}", info
                else:
                    errors.append(
                        f"{ep_id} rejected {os.path.basename(fpath)} "
                        f"(pf={info['pf']}, corners={info['corners']}, opaque={info['opaque_ratio']:.3f})"
                    )
            except Exception as pe:
                errors.append(f"{ep_id} probe failed: {pe}")
    raise RuntimeError(f"{space_id} produced no valid RGBA cutout: {'; '.join(errors)}")


def call_trellis2_fallback(src_path, tmp_dir, slug, hf_token):
    client = open_client("microsoft/TRELLIS.2", hf_token)
    try:
        client.predict(api_name="/start_session")
    except Exception:
        pass
    prep = client.predict(input=handle_file(src_path), api_name="/preprocess_image")
    files = collect_filepaths(prep)
    if not files:
        raise RuntimeError(f"TRELLIS.2 /preprocess_image returned no files: {prep}")
    raw_prep = files[-1]
    cut_path = os.path.join(tmp_dir, f"{slug}_trellis_rgba.png")
    run_cs(f"[UnitMattingHelper]::FloodFillNearBlack({ps_quote(raw_prep)}, {ps_quote(cut_path)}, 4)")
    info = probe_image(cut_path)
    if not is_valid_rgba_cutout(info):
        raise RuntimeError(f"TRELLIS.2 fallback failed validation: {info}")
    return cut_path, "microsoft/TRELLIS.2@/preprocess_image+floodfill4", info


def process_unit(slug, src_path, dst_path, size, padding, keep_main_only, hf_token, tmp_dir):
    last_err = None
    cut_path = None
    used_backend = None
    for space_id in MATTING_SPACES:
        try:
            print(f"[TRY] {slug} -> {space_id}...", flush=True)
            cut_path, used_backend, info = call_matting_space(space_id, src_path, hf_token)
            print(
                f"  [MATTE OK] {used_backend} | {info['w']}x{info['h']} {info['pf']} "
                f"corners={info['corners']} opaque={info['opaque_ratio']*100:.1f}%",
                flush=True,
            )
            break
        except Exception as e:
            last_err = e
            print(f"  [WARN] {slug} on {space_id}: {e}", flush=True)

    if cut_path is None:
        print(f"[FALLBACK] {slug} -> microsoft/TRELLIS.2...", flush=True)
        try:
            cut_path, used_backend, info = call_trellis2_fallback(src_path, tmp_dir, slug, hf_token)
            print(
                f"  [MATTE OK] {used_backend} | {info['w']}x{info['h']} {info['pf']} "
                f"corners={info['corners']} opaque={info['opaque_ratio']*100:.1f}%",
                flush=True,
            )
        except Exception as e:
            raise RuntimeError(f"All backends failed for {slug}: primary={last_err}; fallback={e}") from e

    final_out = run_cs(
        f"[UnitMattingHelper]::Finalize({ps_quote(cut_path)}, {ps_quote(dst_path)}, {int(size)}, {float(padding)}, {1 if keep_main_only else 0})"
    )
    print(f"[SAVED] {slug}.png via {used_backend} -> {final_out}", flush=True)


def parse_args():
    p = argparse.ArgumentParser(description="Clean concept unit PNGs into standalone 32-bit RGBA transparent images.")
    p.add_argument("--only", default="", help="Comma-separated unit slugs (default: all 9)")
    p.add_argument("--override", action="append", default=[], help="Source override formatted as slug=path")
    p.add_argument("--keep-main", default="", help="Comma-separated slugs to drop non-main detached islands (<3%%)")
    p.add_argument("--size", type=int, default=1024, help="Square output dimension (default: 1024)")
    p.add_argument("--padding", type=float, default=0.07, help="Normalized transparent margin on each side (default: 0.07)")
    return p.parse_args()


def main():
    args = parse_args()
    slugs = [s.strip() for s in args.only.split(",") if s.strip()] if args.only else list(ALL_SLUGS)
    keep_main_set = {s.strip() for s in args.keep_main.split(",") if s.strip()}

    overrides = {}
    for item in args.override:
        if "=" not in item:
            raise ValueError(f"Invalid --override {item!r}; expected slug=path")
        k, v = item.split("=", 1)
        overrides[k.strip()] = os.path.abspath(v.strip())

    hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or ""
    tmp_dir = tempfile.mkdtemp(prefix="starsim_matte_")
    failed = []
    try:
        for slug in slugs:
            src_path = overrides.get(slug, os.path.join(UNITS_DIR, f"{slug}.png"))
            dst_path = os.path.join(UNITS_DIR, f"{slug}.png")
            if not os.path.isfile(src_path):
                print(f"[ERR] Missing source for {slug}: {src_path}", flush=True)
                failed.append(slug)
                continue
            try:
                process_unit(slug, src_path, dst_path, args.size, args.padding, slug in keep_main_set, hf_token, tmp_dir)
            except Exception as e:
                print(f"[FAIL] {slug}: {e}", flush=True)
                failed.append(slug)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    if failed:
        print(f"\nFAILED ({len(failed)}): {failed}", flush=True)
        sys.exit(1)
    print(f"\nALL CLEANED ({len(slugs)}): {slugs}", flush=True)


if __name__ == "__main__":
    main()
