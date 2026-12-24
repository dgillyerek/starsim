# Building 3D Asset Generation Instructions (`Hunyuan3D-2.1` Pipeline)

This guide documents what we tested on **`vanguard_hq_ares_lander.png`** and the exact reproducible workflow that produced the crispest, highest-detail in-game building GLB.

---

## 1. Why the Original Building Looked Mushy / Torn

The first pass used single-view `TRELLIS` + collapse decimation, which breaks down on hard-surface mechanical buildings:

- **Torn / missing polygons on thin parts:** Antennas, radar dishes, gantry cranes, and hydraulic leg struts turned into paper-thin shells and developed holes when decimated.
- **Smeared normals:** Uneven triangle topology shaded smoothly across sharp armor edges, making flat panels look dented.
- **Low-res baked single-view texture:** Panel seams, hazard stripes, and leg pistons blurred together with weak metallic/roughness separation.

## 2. What We Tried (Comparison)

| Approach | Result | Verdict |
|---|---|---|
| **Edge Split (`34°`) + Anisotropy on old GLB** (`assets/blender/sharpen_building_glb.py`) | Slightly sharper shading, but could not repair torn polygons or blurry baked UVs. | Skip |
| **Procedural Blender hard-surface model** (`assets/blender/build_vanguard_hq.py`) | Clean silhouette and zero holes, even with 2K Cycles AO/edge-wear bake, but still missed bespoke concept-art panel grime, stencils, and layered micro-detail. | Good for blockouts / fallback |
| **`tencent/Hunyuan3D-2.1` via HF Token + zero-decimation Blender normalize** | **`40,000` clean polys**, full PBR maps, sharp panel seams & weathering closely matching the concept art. | **Recommended** |

---

## 3. Winning Workflow (`Hunyuan3D-2.1` → Blender 5.2 → Clients)

### Prerequisites
- Python with `gradio_client` (and optionally `huggingface_hub`).
- A Hugging Face token available via **one** of:
  - `HF_TOKEN` or `HUGGINGFACE_HUB_TOKEN` environment variable,
  - `huggingface_hub.get_token()`, or
  - `~/.cache/huggingface/token`.
- Blender **5.2 LTS** installed at `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe`.

### Step 1 — Generate Raw High-Detail GLB via `tencent/Hunyuan3D-2.1`
Script: [`scripts/generate_building_hunyuan.py`](../../../scripts/generate_building_hunyuan.py)

```powershell
python scripts/generate_building_hunyuan.py
```

Key parameters used on `tencent/Hunyuan3D-2.1` (fallback: `tencent/Hunyuan3D-2`):
- `api_name="/generation_all"`
- `steps=30`
- `guidance_scale=5.0`
- `seed=1234`
- `octree_resolution=384`
- `check_box_rembg=True`
- `num_chunks=8000`
- If the space doesn't return a `.glb` directly, it calls `/on_export_click` with:
  - `file_type="glb"`, `reduce_face=True`, `export_texture=True`, `target_face_num=60000`

Output:
- `assets/models/highpoly/vanguard_hq_ares_lander_hunyuan.glb` (~`8.26 MB`, ~`2–3 min` runtime).

> **Tip for other buildings:** Duplicate or parameterize `CONCEPT_PNG` and `OUT_GLB` in `scripts/generate_building_hunyuan.py` to process any PNG in `assets/concept/buildings/`.

### Step 2 — Normalize in Blender 5.2 (Zero Decimation)
Script: [`assets/blender/normalize_hunyuan_hq.py`](../../blender/normalize_hunyuan_hq.py)

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" `
  --background --python "assets/blender/normalize_hunyuan_hq.py"
```

What it does:
1. Imports the raw Hunyuan3D-2.1 GLB (`textured_mesh.obj` node).
2. Joins multi-part meshes if present and applies transforms.
3. Centers X/Y on `(0, 0)` and grounds the lowest footpad cleanly at **`Z = 0`**.
4. Scales horizontal extent to **`2.25`** (matches StarSim's `model.scale.setScalar(radius)` convention where HQ `radius = 3.2`).
5. **Skips collapse decimation** so thin antennas, cranes, and armor seams stay intact (`30,259` verts / `40,000` polys).
6. Exports with `export_format="GLB"`, `export_apply=True`, `export_texcoords=True`, `export_normals=True`, `export_materials="EXPORT"`, `export_yup=True`.

Output:
- `assets/models/vanguard_hq_ares_lander.glb` (~`9.30 MB`).

### Step 3 — Deploy to All Clients
```powershell
$src = "assets\models\vanguard_hq_ares_lander.glb"
Copy-Item $src "web-client\public\assets\models\vanguard_hq_ares_lander.glb" -Force
Copy-Item $src "unity-client\Assets\Models\vanguard_hq_ares_lander.glb" -Force
Copy-Item $src "unreal-client\Content\Models\vanguard_hq_ares_lander.glb" -Force
```

> **Note:** In `web-client/src/renderer.ts`, `loadBuildingModel()` already applies `getMaxAnisotropy()`, `LinearMipmapLinearFilter`, and `normalScale(1.25, 1.25)` to all loaded building textures.

### Step 4 — Optional Facing Alignment (`+X`)
Normalized StarSim buildings are expected to face **`+X`** (in `web-client/src/renderer.ts`, west team uses `rotation.y = 0` and east team uses `rotation.y = Math.PI`).
If a generated building's hangar/entrance faces the wrong way, rotate `obj.rotation_euler.z` in `normalize_hunyuan_hq.py` (before `transform_apply(rotation=True)`) by the needed offset (`math.radians(90)`, `-90`, or `180`) and re-export.
