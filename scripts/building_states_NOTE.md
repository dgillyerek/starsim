# Building states

These 10 GLBs were refined by the R2 plate-reprojection and SDF-sculpt pass on top of the existing procedural builders' output:

- `assets/models/xenovir_t12_gestation_polyp_construct_early.glb`
- `assets/models/xenovir_t12_gestation_polyp_construct_mid.glb`
- `assets/models/xenovir_t12_gestation_polyp_damaged.glb`
- `assets/models/xenovir_t12_gestation_polyp_ruin.glb`
- `assets/models/axiom_t12_chassis_compiler_construct_early.glb`
- `assets/models/axiom_t12_chassis_compiler_construct_mid.glb`
- `assets/models/axiom_t12_chassis_compiler_damaged.glb`
- `assets/models/axiom_t12_chassis_compiler_ruin.glb`
- `assets/models/vanguard_t12_drop_armory_damaged.glb`
- `assets/models/vanguard_t12_drop_armory_ruin.glb`

The procedural builders in `scripts/build_*_t12_*.py` remain the original main versions. Metrics below are from each asset's bundled R2 `metrics.json` (locked camera, honest rembg mask).

| Asset | Grade | IoU |
| --- | --- | --- |
| xenovir_t12_gestation_polyp_construct_early | 95 -> 99 | 0.8032 -> 0.8361 (+0.0329) |
| xenovir_t12_gestation_polyp_construct_mid | 95 -> 99 | 0.8240 -> 0.8439 (+0.0199) |
| xenovir_t12_gestation_polyp_damaged | 95 -> 99 | 0.8632 -> 0.8852 (+0.0220) |
| xenovir_t12_gestation_polyp_ruin | 96 -> 99 | 0.8674 -> 0.8834 (+0.0160) |
| axiom_t12_chassis_compiler_construct_early | 95 -> 99 | 0.8032 -> 0.8510 (+0.0478) |
| axiom_t12_chassis_compiler_construct_mid | 96 -> 99 | 0.8759 -> 0.8960 (+0.0201) |
| axiom_t12_chassis_compiler_damaged | 97 -> 99 | 0.8879 -> 0.8997 (+0.0118) |
| axiom_t12_chassis_compiler_ruin | 96 -> 99 | 0.8234 -> 0.8620 (+0.0386) |
| vanguard_t12_drop_armory_damaged | 96 -> 99 | 0.8882 -> 0.8974 (+0.0092) |
| vanguard_t12_drop_armory_ruin | 97 -> 99 | 0.8972 -> 0.9067 (+0.0095) |
