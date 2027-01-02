# Wave 3 biome props

These 6 GLBs were refined by the locked-camera SDF-sculpt and plate-reprojection pass. Masters live at `assets/models/<asset>.glb` and are mirrored to Unity and Unreal. The existing `scripts/build_<asset>.py` wrappers were left unchanged; the bundled builders were stubs that pointed at `/workspace` paths.

`env_preserve_axiom_spire` was later refined again in round R2 (`run_spire_r2.py`). The other five assets remain the R1 masters.

Metrics below are from each asset's bundled `metrics.json` (locked camera, honest rembg mask).

| Asset | Grade | IoU |
| --- | --- | --- |
| env_preserve_dome_and_gate | 99 | 0.9646 |
| env_preserve_axiom_spire | 99 | 0.9249 |
| env_trench_chitin_ribs | 99 | 0.9250 |
| env_mars_launch_gantry | 99 | 0.9337 |
| env_trench_spore_pillar | 99 | 0.9477 |
| env_mars_airlock_dome | 99 | 0.9795 |
