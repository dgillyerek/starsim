# Building states R1

These 10 GLBs were refined by the R1 plate-reprojection and SDF-sculpt pass on top of the existing procedural builders' output:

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

The procedural builders in `scripts/build_*_t12_*.py` remain the original main versions. Metrics below are from the R1 stub docstrings (locked camera, honest rembg mask).

| Asset | Grade | IoU |
| --- | --- | --- |
| xenovir_t12_gestation_polyp_construct_early | 85 -> 95 | 0.6399 -> 0.8032 (+0.1633) |
| xenovir_t12_gestation_polyp_construct_mid | 85 -> 95 | 0.6987 -> 0.8240 (+0.1253) |
| xenovir_t12_gestation_polyp_damaged | 88 -> 95 | 0.7351 -> 0.8632 (+0.1281) |
| xenovir_t12_gestation_polyp_ruin | 87 -> 96 | 0.7076 -> 0.8674 (+0.1598) |
| axiom_t12_chassis_compiler_construct_early | 91 -> 95 | 0.6368 -> 0.8032 (+0.1664) |
| axiom_t12_chassis_compiler_construct_mid | 91 -> 96 | 0.7849 -> 0.8759 (+0.0910) |
| axiom_t12_chassis_compiler_damaged | 90 -> 97 | 0.7778 -> 0.8879 (+0.1101) |
| axiom_t12_chassis_compiler_ruin | 88 -> 96 | 0.6315 -> 0.8234 (+0.1919) |
| vanguard_t12_drop_armory_damaged | 89 -> 96 | 0.8199 -> 0.8882 (+0.0683) |
| vanguard_t12_drop_armory_ruin | 88 -> 97 | 0.8133 -> 0.8972 (+0.0839) |
