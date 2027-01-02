# StarSim 99/100 asset pipeline (from Derek's Unit Creation skill)

Repo: github.com/dgillyerek/starsim (public). origin/main currently at de3201d and has all new concept plates. Concept plates are under assets/concept/ in the repo (clone read-only to /workspace if needed, sparse).
HF token: /workspace/starsim-99/.hf_token  (read into env var HF_TOKEN; never print it, never commit it, never put it in logs or files you share).
Prior reusable tooling on this box: /workspace/starsim-all-assets/<asset>/ (Blender builders, Three.js studio harness, metrics), /workspace/starsim-all-assets/xenovir_cantor_v2/run_hf_gen.py (TRELLIS.2 / Hunyuan3D-2.1 HF Spaces client), Blender 4.2.3 at /workspace/tools/blender-4.2.3-linux-x64/blender, /usr/bin/google-chrome. Box: 8 CPU, 15 GiB RAM, no GPU, and other jobs run in parallel, so cap Blender/Cycles at 2 threads and keep RAM modest.

## Build
- Generative base (preferred for organic/ornate): HF Spaces image-to-3D, e.g. microsoft/TRELLIS.2 resolution 1536, several seeds, texture 2048; tencent/Hunyuan3D-2.1. Keep the best match.
- Procedural Blender (preferred for clean hard-surface), or hybrid: generative base + Blender cleanup, kitbash, PBR regrade, rig.
- Standards: grounded Y-min == 0, facing +X; units keep Idle/Walk/Attack; turrets get separate yaw and pitch nodes + Idle/Attack; 2K PBR + normal + emissive + AO; valid glTF 2.0 binary <= 8 MiB, RTS-friendly tris; reproducible scripts/build_<asset_id>.py.
- Remodels keep the existing file name and every node/clip name the renderer uses (check web-client/src for references).

## Visual matching gate: genuine 99/100
- Render in an isolated Three.js + headless Chrome studio harness on a concept-matched background, matching the plate's camera angle, focal length, framing, and light direction/color.
- Strip: Concept | Render | Silhouette overlay | Difference heatmap. Metrics: IoU, foreground L1, full-frame L1 (SSIM optional). Turnaround sheets: compare every view.
- Grade honestly, never round up. Check silhouette and every protrusion, bevels/greebles/edge wear, material brightness and colors sampled from the plate, markings, emissive color/intensity/placement.
- Do not stop below 99/100. Target IoU >= 0.92 and visually indistinguishable materials/details/lighting at concept framing. After each iteration list remaining differences and fix the largest. If a path plateaus, switch tools (other seeds, other generator, kitbash, project the concept onto the mesh, procedural rebuild).
- Final independent review of the side-by-side.

## Long runs
Load the `checkpoint-long-runs` skill before starting. Work is cut off around 50 minutes per run, so checkpoint after every iteration (best GLB, scores, notes in your work folder) so a resumed run continues instead of restarting.

## Deliverable
Per asset, in /workspace/starsim-99/<asset_id>/final/: <asset_id>.glb, build_<asset_id>.py, side_by_side.png, metrics.json, and a <asset_id>_bundle.tar.gz (glb + builder). Do NOT open PRs or push to GitHub (wiring is done separately). No in-game browser screenshots.
